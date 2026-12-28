"""Regression tests verifying Genie Agent releases DB transactions before external LLM/MCP awaits."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agent.orchestrator import GenieOrchestrator
from app.config import Settings
from app.conversations import repository as repo
from app.conversations.models import Conversation, ConversationMessage
from app.llm.base import LLMDone, LLMTextDelta
from app.mcp.token_bridge import AuthenticatedUserContext
from tests.conftest import make_test_cipher


def _make_settings() -> Settings:
    return Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/genie_test",
        GENIE_ENCRYPTION_KEY="cWEtb25seS1mZXJuZXQta2V5LTMyLWJ5dGVzLTIwMjY=",
        GENIE_PREFERENCE_MEMORY_ENABLED=False,
    )


def test_repo_mutators_flush_refresh_before_commit() -> None:
    """Calling refresh() before commit() prevents leaving an idle-in-transaction connection open."""
    events: list[str] = []

    class RecordingSession:
        new: set = set()
        dirty: set = set()
        deleted: set = set()

        def __init__(self) -> None:
            self._in_tx = False

        def add(self, obj) -> None:
            self._in_tx = True
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()
            events.append("add")

        def execute(self, _stmt):
            self._in_tx = True
            events.append("execute")
            return MagicMock(rowcount=0)

        def flush(self) -> None:
            self._in_tx = True
            events.append("flush")

        def refresh(self, _obj) -> None:
            assert self._in_tx, "refresh() must run inside the active transaction before commit()"
            events.append("refresh")

        def commit(self) -> None:
            self._in_tx = False
            events.append("commit")

        def in_transaction(self) -> bool:
            return self._in_tx

    sess = RecordingSession()
    conv = repo.create_conversation(sess, user_id=uuid.uuid4(), title="Test")  # type: ignore[arg-type]
    assert events == ["add", "flush", "refresh", "commit"]
    assert sess.in_transaction() is False

    events.clear()
    repo.add_message(sess, conversation_id=conv.id, role="user", content="Hi")  # type: ignore[arg-type]
    assert events == ["add", "execute", "flush", "refresh", "commit"]
    assert sess.in_transaction() is False

    events.clear()
    repo.update_conversation_state(sess, conv, state="IDLE", context_updates={"k": "v"})  # type: ignore[arg-type]
    assert events == ["flush", "refresh", "commit"]
    assert sess.in_transaction() is False


@pytest.mark.asyncio
async def test_orchestrator_releases_db_transaction_during_llm_stream() -> None:
    """No SQLAlchemy transaction may remain open while awaiting external LLM stream chunks."""
    observed_in_tx_during_llm: list[bool] = []
    saved_roles: list[str] = []

    class FakeSession:
        new: set = set()
        dirty: set = set()
        deleted: set = set()

        def __init__(self) -> None:
            self._in_tx = True  # Simulates read-only tx left open by get_user_conversation()

        def in_transaction(self) -> bool:
            return self._in_tx

        def commit(self) -> None:
            self._in_tx = False

    fake_db = FakeSession()
    conv = Conversation(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Pool test",
        status="active",
        state="IDLE",
        context_json={},
    )
    user = AuthenticatedUserContext(
        user_id=conv.user_id,
        email="u@example.com",
        name="User",
        city="Bengaluru",
        default_address="10 MG Road, Bengaluru",
        lat=None,
        lng=None,
        diet="veg",
        allergens=[],
        default_budget=400,
        preferred_language="auto",
    )

    class InspectingLLM:
        provider_name = "inspect_test"
        model_name = "inspect-v1"

        async def stream_chat(self, **_kwargs):
            observed_in_tx_during_llm.append(fake_db.in_transaction())
            yield LLMTextDelta(text="Hello!")
            yield LLMDone(finish_reason="stop")

    fake_mcp = MagicMock()
    fake_mcp.list_tools = AsyncMock(return_value=[])

    orig_add_message = repo.add_message
    orig_get_pending = repo.get_active_pending_action
    orig_list_recent = repo.list_recent_messages
    orig_update_state = repo.update_conversation_state
    try:
        def _fake_add(_sess, *, conversation_id, role, content, metadata=None):
            fake_db._in_tx = False
            saved_roles.append(role)
            return ConversationMessage(id=uuid.uuid4(), conversation_id=conversation_id, role=role, content=content)

        def _fake_read_opening_tx(*_args, **_kwargs):
            fake_db._in_tx = True
            return None

        def _fake_list_recent(*_args, **_kwargs):
            fake_db._in_tx = True
            return []

        repo.add_message = _fake_add  # type: ignore[assignment]
        repo.get_active_pending_action = _fake_read_opening_tx  # type: ignore[assignment]
        repo.list_recent_messages = _fake_list_recent  # type: ignore[assignment]
        repo.update_conversation_state = lambda *_a, **_kw: None  # type: ignore[assignment]

        orch = GenieOrchestrator(
            settings=_make_settings(),
            db=fake_db,  # type: ignore[arg-type]
            llm_provider=InspectingLLM(),  # type: ignore[arg-type]
            cipher=make_test_cipher(),
            request_id="req-pool-test",
        )
        events = [
            ev
            async for ev in orch.run_turn(
                user=user,
                conversation=conv,
                created_new=False,
                user_message="Hi",
                mcp_client=fake_mcp,
            )
        ]
    finally:
        repo.add_message = orig_add_message  # type: ignore[assignment]
        repo.get_active_pending_action = orig_get_pending  # type: ignore[assignment]
        repo.list_recent_messages = orig_list_recent  # type: ignore[assignment]
        repo.update_conversation_state = orig_update_state  # type: ignore[assignment]

    assert observed_in_tx_during_llm == [False]
    assert saved_roles == ["user", "assistant"]
    assert fake_db.in_transaction() is False
    assert any(name == "message.completed" for name, _ in events)


@pytest.mark.asyncio
async def test_orchestrator_cancel_mid_stream_leaves_no_open_tx() -> None:
    """Client disconnect/cancel mid-LLM-stream leaves no dangling DB transaction."""

    class FakeSession:
        new: set = set()
        dirty: set = set()
        deleted: set = set()

        def __init__(self) -> None:
            self._in_tx = True

        def in_transaction(self) -> bool:
            return self._in_tx

        def commit(self) -> None:
            self._in_tx = False

    fake_db = FakeSession()
    conv = Conversation(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Cancel test",
        status="active",
        state="IDLE",
        context_json={},
    )
    user = AuthenticatedUserContext(
        user_id=conv.user_id,
        email="u@example.com",
        name="User",
        city="Bengaluru",
        default_address="10 MG Road, Bengaluru",
        lat=None,
        lng=None,
        diet="veg",
        allergens=[],
        default_budget=400,
        preferred_language="auto",
    )

    class MultiChunkLLM:
        provider_name = "inspect_test"
        model_name = "inspect-v1"

        async def stream_chat(self, **_kwargs):
            yield LLMTextDelta(text="Chunk 1 ")
            yield LLMTextDelta(text="Chunk 2 ")
            yield LLMDone(finish_reason="stop")

    fake_mcp = MagicMock()
    fake_mcp.list_tools = AsyncMock(return_value=[])

    orig_add_message = repo.add_message
    orig_get_pending = repo.get_active_pending_action
    orig_list_recent = repo.list_recent_messages
    orig_update_state = repo.update_conversation_state
    try:
        repo.add_message = lambda _s, *, conversation_id, role, content, metadata=None: (  # type: ignore[assignment]
            setattr(fake_db, "_in_tx", False)
            or ConversationMessage(id=uuid.uuid4(), conversation_id=conversation_id, role=role, content=content)
        )
        repo.get_active_pending_action = lambda *_a, **_kw: setattr(fake_db, "_in_tx", True) or None  # type: ignore[assignment]
        repo.list_recent_messages = lambda *_a, **_kw: setattr(fake_db, "_in_tx", True) or []  # type: ignore[assignment]
        repo.update_conversation_state = lambda *_a, **_kw: None  # type: ignore[assignment]

        orch = GenieOrchestrator(
            settings=_make_settings(),
            db=fake_db,  # type: ignore[arg-type]
            llm_provider=MultiChunkLLM(),  # type: ignore[arg-type]
            cipher=make_test_cipher(),
            request_id="req-cancel-test",
        )
        gen = orch.run_turn(
            user=user,
            conversation=conv,
            created_new=False,
            user_message="Hi",
            mcp_client=fake_mcp,
        )
        async for ev_name, _ev_data in gen:
            if ev_name == "message.delta":
                await gen.aclose()
                break
    finally:
        repo.add_message = orig_add_message  # type: ignore[assignment]
        repo.get_active_pending_action = orig_get_pending  # type: ignore[assignment]
        repo.list_recent_messages = orig_list_recent  # type: ignore[assignment]
        repo.update_conversation_state = orig_update_state  # type: ignore[assignment]

    assert fake_db.in_transaction() is False
