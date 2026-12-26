"""Configuration and strict database-isolation safeguards for evaluations."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_DIR = REPO_ROOT / "data" / "raw" / "twiggy_genie_v1"
DEFAULT_RESULTS_DIR = REPO_ROOT / "evaluations" / "results"


@dataclass(frozen=True)
class EvalConfig:
    dataset_dir: Path
    results_dir: Path
    commerce_api_url: str
    mcp_server_url: str
    genie_agent_url: str
    web_url: str
    eval_db_url: str
    internal_service_secret: str
    llm_input_price_per_1m: float | None
    llm_output_price_per_1m: float | None
    llm_cached_input_price_per_1m: float | None
    request_timeout_seconds: float
    llm_api_key_configured: bool
    currency: str = "USD"
    eval_code_version: str = "1.0.0"
    dataset_version: str = "twiggy_genie_v1"
    random_seed: int = 42


def _parse_opt_float(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def assert_isolated_eval_db_url(db_url: str) -> str:
    """Fail closed if the target DB URL does not explicitly name an isolated eval/test DB."""
    low = db_url.lower()
    if "twiggy_genie_eval" not in low and "_eval" not in low and "_test" not in low and "_qa" not in low:
        raise RuntimeError(
            "Refusing to run evaluation against non-isolated database URL! "
            "Target database must contain 'twiggy_genie_eval', '_eval', '_test', or '_qa'."
        )
    if db_url.rstrip("/").endswith("/twiggy_genie"):
        raise RuntimeError("Refusing to run evaluation against the development database 'twiggy_genie'!")
    return db_url


def load_eval_config() -> EvalConfig:
    db_url = os.getenv(
        "EVAL_DATABASE_URL",
        "postgresql+psycopg://twiggy_eval:eval_only_local_pass_2026@127.0.0.1:5433/twiggy_genie_eval",
    )
    assert_isolated_eval_db_url(db_url)

    key = (os.getenv("GENIE_LLM_API_KEY") or os.getenv("LLM_API_KEY") or "").strip()
    llm_configured = bool(key) and "replace_with" not in key.lower() and "placeholder" not in key.lower()

    return EvalConfig(
        dataset_dir=Path(os.getenv("EVAL_DATASET_DIR", str(DEFAULT_DATASET_DIR))),
        results_dir=Path(os.getenv("EVAL_RESULTS_DIR", str(DEFAULT_RESULTS_DIR))),
        commerce_api_url=os.getenv("EVAL_COMMERCE_API_URL", "http://127.0.0.1:8100").rstrip("/"),
        mcp_server_url=os.getenv("EVAL_MCP_SERVER_URL", "http://127.0.0.1:8101/mcp").rstrip("/"),
        genie_agent_url=os.getenv("EVAL_GENIE_AGENT_URL", "http://127.0.0.1:8102").rstrip("/"),
        web_url=os.getenv("EVAL_WEB_URL", "http://127.0.0.1:5174").rstrip("/"),
        eval_db_url=db_url,
        internal_service_secret=os.getenv(
            "EVAL_INTERNAL_SERVICE_SECRET",
            "eval_only_internal_service_secret_2026_isolated",
        ),
        llm_input_price_per_1m=_parse_opt_float("GENIE_LLM_INPUT_PRICE_PER_1M"),
        llm_output_price_per_1m=_parse_opt_float("GENIE_LLM_OUTPUT_PRICE_PER_1M"),
        llm_cached_input_price_per_1m=_parse_opt_float("GENIE_LLM_CACHED_INPUT_PRICE_PER_1M"),
        request_timeout_seconds=float(os.getenv("EVAL_REQUEST_TIMEOUT_SECONDS", "60")),
        llm_api_key_configured=llm_configured,
    )
