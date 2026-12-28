"""Authentication, profile management, MCP bearer tokens, and eval-token service."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    generate_mcp_token,
    generate_opaque_secret,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.models.user import McpToken, RevokedToken, User, UserProfile
from app.schemas.auth import (
    EvalTokenRequest,
    InternalResolveTokenResponse,
    LoginRequest,
    McpTokenCreateRequest,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.utils.eta import DATASET_CITY_CENTROIDS
from app.utils.text import sanitize_untrusted_text


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Dummy Argon2id hash verified on unknown email to minimize login timing side-channel.
_DUMMY_PASSWORD_HASH = hash_password(generate_opaque_secret(nbytes=24))


def _city_coords_or_none(city: str | None) -> tuple[float | None, float | None]:
    """Never fabricate arbitrary coordinates—only leave None when not provided."""
    return None, None


def get_user_with_profile(session: Session, user_id: uuid.UUID) -> User:
    """Load user + profile strictly by user_id."""
    stmt = select(User).options(joinedload(User.profile)).where(User.id == user_id)
    user = session.execute(stmt).scalar_one_or_none()
    if user is None or user.profile is None:
        raise AppError("User account not found.", code="USER_NOT_FOUND", status_code=404)
    return user


def register_user(
    session: Session, payload: RegisterRequest, settings: Settings
) -> tuple[User, str, datetime]:
    """Create a user account and profile atomically and return a JWT access token."""
    existing = session.execute(
        select(User.id).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            "An account with this email address already exists.",
            code="EMAIL_ALREADY_EXISTS",
            status_code=409,
        )

    user = User(
        name=sanitize_untrusted_text(payload.name),
        email=payload.email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    profile = UserProfile(
        user=user,
        phone=sanitize_untrusted_text(payload.phone) if payload.phone else None,
        default_address=sanitize_untrusted_text(payload.delivery_address)
        if payload.delivery_address
        else None,
        city=sanitize_untrusted_text(payload.city) if payload.city else None,
        lat=payload.lat,
        lng=payload.lng,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
        preferred_language=payload.preferred_language,
    )
    session.add_all([user, profile])
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError(
            "An account with this email address already exists.",
            code="EMAIL_ALREADY_EXISTS",
            status_code=409,
        ) from exc

    session.refresh(user)
    session.refresh(profile)

    token, _jti, expires_at = create_access_token(
        user_id=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expires_minutes=settings.jwt_access_token_expire_minutes,
    )
    return user, token, expires_at


def authenticate_user(
    session: Session, payload: LoginRequest, settings: Settings
) -> tuple[User, str, datetime]:
    """Authenticate email/password via Argon2id and return a signed JWT."""
    stmt = select(User).options(joinedload(User.profile)).where(User.email == payload.email)
    user = session.execute(stmt).scalar_one_or_none()
    if user is None:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise AppError(
            "Invalid email or password.",
            code="INVALID_CREDENTIALS",
            status_code=401,
        )
    if not verify_password(payload.password, user.password_hash):
        raise AppError(
            "Invalid email or password.",
            code="INVALID_CREDENTIALS",
            status_code=401,
        )
    if not user.is_active:
        raise AppError(
            "This account is inactive.",
            code="ACCOUNT_INACTIVE",
            status_code=403,
        )

    token, _jti, expires_at = create_access_token(
        user_id=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expires_minutes=settings.jwt_access_token_expire_minutes,
    )
    return user, token, expires_at


_GOOGLE_VALID_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


def authenticate_with_google(
    session: Session, credential: str, settings: Settings
) -> tuple[User, str, datetime]:
    """Verify a Google Identity Services ID token and return a session JWT.

    Creates a new user + conservative default profile (`veg`, no allergens unset)
    with a cryptographically random Argon2id password hash if the verified Google
    email is not yet registered. Existing users retain their password hash and profile.
    """
    client_id = settings.google_client_id.strip()
    if not client_id:
        raise AppError(
            "Google Sign-In is not configured on this server.",
            code="GOOGLE_AUTH_NOT_CONFIGURED",
            status_code=503,
        )

    from google.auth import exceptions as google_auth_exceptions
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        id_info = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            client_id,
        )
    except ValueError as exc:
        raise AppError(
            "Invalid or expired Google credential.",
            code="INVALID_GOOGLE_TOKEN",
            status_code=401,
        ) from exc
    except google_auth_exceptions.TransportError as exc:
        raise AppError(
            "Unable to verify Google credential right now. Please try again.",
            code="GOOGLE_AUTH_UNAVAILABLE",
            status_code=503,
        ) from exc

    issuer = str(id_info.get("iss") or "").strip()
    if issuer not in _GOOGLE_VALID_ISSUERS:
        raise AppError(
            "Invalid Google token issuer.",
            code="INVALID_GOOGLE_TOKEN",
            status_code=401,
        )

    if id_info.get("email_verified") is not True:
        raise AppError(
            "Your Google account email address must be verified.",
            code="GOOGLE_EMAIL_NOT_VERIFIED",
            status_code=401,
        )

    email = str(id_info.get("email") or "").strip().lower()
    if not email:
        raise AppError(
            "Google credential did not include an email address.",
            code="INVALID_GOOGLE_TOKEN",
            status_code=401,
        )

    stmt = select(User).options(joinedload(User.profile)).where(User.email == email)
    user = session.execute(stmt).scalar_one_or_none()

    if user is None:
        raw_name = str(id_info.get("name") or email.split("@", 1)[0]).strip()
        safe_name = sanitize_untrusted_text(raw_name)[:120] or "Twiggy User"
        user = User(
            name=safe_name,
            email=email,
            # Unusable random Argon2id hash: Google-only accounts cannot be accessed via password login.
            password_hash=hash_password(generate_opaque_secret(nbytes=32)),
            is_active=True,
        )
        profile = UserProfile(
            user=user,
            diet="veg",
            allergens=[],
            preferred_language="auto",
        )
        session.add_all([user, profile])
        try:
            session.commit()
            session.refresh(user)
            session.refresh(profile)
        except IntegrityError:
            session.rollback()
            user = session.execute(stmt).scalar_one_or_none()
            if user is None or user.profile is None:
                raise AppError(
                    "Unable to complete Google sign-in right now.",
                    code="GOOGLE_AUTH_CONFLICT",
                    status_code=409,
                )

    if not user.is_active:
        raise AppError(
            "This account is inactive.",
            code="ACCOUNT_INACTIVE",
            status_code=403,
        )

    token, _jti, expires_at = create_access_token(
        user_id=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expires_minutes=settings.jwt_access_token_expire_minutes,
    )
    return user, token, expires_at


def revoke_jwt_token(
    session: Session, *, user_id: uuid.UUID, jti: str, expires_at: datetime
) -> datetime:
    """Persist JWT jti in revoked_tokens so subsequent requests are rejected."""
    existing = session.get(RevokedToken, jti)
    if existing is not None:
        return existing.revoked_at

    revoked_at = _utc_now()
    session.add(
        RevokedToken(
            jti=jti,
            user_id=user_id,
            expires_at=expires_at,
            revoked_at=revoked_at,
        )
    )
    session.commit()
    return revoked_at


def is_jwt_revoked(session: Session, jti: str) -> bool:
    """Return True if the supplied JWT jti has been revoked."""
    return session.get(RevokedToken, jti) is not None


def update_user_profile(
    session: Session, user: User, payload: ProfileUpdateRequest
) -> UserProfile:
    """Update only the authenticated user's own account name and profile fields."""
    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        user.name = sanitize_untrusted_text(updates["name"])
    if "phone" in updates:
        profile.phone = sanitize_untrusted_text(updates["phone"]) if updates["phone"] else None
    if "default_address" in updates:
        profile.default_address = (
            sanitize_untrusted_text(updates["default_address"])
            if updates["default_address"]
            else None
        )
    if "city" in updates:
        profile.city = sanitize_untrusted_text(updates["city"]) if updates["city"] else None
    if "lat" in updates:
        profile.lat = updates["lat"]
    if "lng" in updates:
        profile.lng = updates["lng"]
    if "diet" in updates and updates["diet"] is not None:
        profile.diet = updates["diet"]
    if "allergens" in updates and updates["allergens"] is not None:
        profile.allergens = updates["allergens"]
    if "default_budget" in updates:
        profile.default_budget = updates["default_budget"]
    if "preferred_language" in updates and updates["preferred_language"] is not None:
        profile.preferred_language = updates["preferred_language"]

    session.commit()
    session.refresh(user)
    session.refresh(profile)
    return profile


def issue_mcp_token(
    session: Session,
    user: User,
    payload: McpTokenCreateRequest,
    settings: Settings,
) -> tuple[str, McpToken]:
    """Generate and persist a hashed MCP bearer token; returns raw secret ONCE."""
    raw_token, token_prefix, token_hash = generate_mcp_token()
    if payload.expires_in_minutes is not None:
        expires_at = _utc_now() + timedelta(minutes=payload.expires_in_minutes)
    else:
        expires_days = payload.expires_in_days or settings.mcp_token_default_expire_days
        expires_at = _utc_now() + timedelta(days=expires_days)
    scopes = list(dict.fromkeys(payload.scopes)) or ["mcp:read", "mcp:order"]

    record = McpToken(
        user_id=user.id,
        label=sanitize_untrusted_text(payload.label),
        token_prefix=token_prefix,
        token_hash=token_hash,
        scopes=scopes,
        expires_at=expires_at,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return raw_token, record


def list_mcp_tokens(session: Session, user_id: uuid.UUID) -> list[McpToken]:
    """List non-secret MCP token metadata belonging strictly to user_id."""
    stmt = (
        select(McpToken)
        .where(McpToken.user_id == user_id)
        .order_by(McpToken.created_at.desc())
    )
    return list(session.execute(stmt).scalars().all())


def revoke_mcp_token(session: Session, user_id: uuid.UUID, token_id: uuid.UUID) -> McpToken:
    """Revoke a user-owned MCP bearer token."""
    stmt = select(McpToken).where(McpToken.id == token_id, McpToken.user_id == user_id)
    record = session.execute(stmt).scalar_one_or_none()
    if record is None:
        raise AppError("MCP token not found.", code="TOKEN_NOT_FOUND", status_code=404)
    if record.revoked_at is None:
        record.revoked_at = _utc_now()
        session.commit()
        session.refresh(record)
    return record


def resolve_mcp_token(session: Session, raw_token: str) -> tuple[User, McpToken]:
    """Validate an opaque MCP bearer token by SHA-256 hash and return (user, token)."""
    if not raw_token or not raw_token.startswith("tg_mcp_"):
        raise AppError("Invalid bearer token.", code="INVALID_TOKEN", status_code=401)

    token_hash = sha256_hex(raw_token)
    stmt = (
        select(McpToken)
        .options(joinedload(McpToken.user).joinedload(User.profile))
        .where(McpToken.token_hash == token_hash)
    )
    record = session.execute(stmt).scalar_one_or_none()
    if record is None:
        raise AppError("Invalid bearer token.", code="INVALID_TOKEN", status_code=401)
    if record.revoked_at is not None:
        raise AppError("Bearer token has been revoked.", code="TOKEN_REVOKED", status_code=401)
    if record.expires_at <= _utc_now():
        raise AppError("Bearer token has expired.", code="TOKEN_EXPIRED", status_code=401)
    if not record.user.is_active or record.user.profile is None:
        raise AppError("Associated account is inactive.", code="ACCOUNT_INACTIVE", status_code=403)

    record.last_used_at = _utc_now()
    session.commit()
    return record.user, record


def build_internal_resolve_response(
    user: User, token_record: McpToken
) -> InternalResolveTokenResponse:
    """Serialize resolved user and profile for the internal MCP endpoint (no hashes)."""
    profile = user.profile
    if profile is None:
        raise AppError("User profile not found.", code="PROFILE_NOT_FOUND", status_code=404)
    return InternalResolveTokenResponse(
        user_id=user.id,
        email=user.email,
        name=user.name,
        scopes=list(token_record.scopes),
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        city=profile.city,
        default_budget=profile.default_budget,
        default_address=profile.default_address,
        preferred_language=profile.preferred_language,
        lat=profile.lat,
        lng=profile.lng,
    )


def create_eval_user_and_token(
    session: Session, payload: EvalTokenRequest, settings: Settings
) -> str:
    """Create a fresh isolated evaluation user/profile and return one raw MCP token."""
    unique_id = uuid.uuid4().hex
    email = f"eval-{unique_id}@eval.example.com"
    random_password = generate_opaque_secret(nbytes=24)

    user = User(
        name=f"Eval User {unique_id[:8]}",
        email=email,
        password_hash=hash_password(random_password),
        is_active=True,
    )
    lat, lng = _city_coords_or_none(payload.city)
    city_clean = sanitize_untrusted_text(payload.city)
    # Note: do not fabricate coordinates for unknown cities; ETA service uses city centroid fallback if known.
    profile = UserProfile(
        user=user,
        city=city_clean,
        default_address=f"{city_clean} (evaluation address)",
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.budget,
    )
    raw_token, token_prefix, token_hash = generate_mcp_token()
    token_record = McpToken(
        user=user,
        label=f"eval-{unique_id[:8]}",
        token_prefix=token_prefix,
        token_hash=token_hash,
        scopes=["mcp:read", "mcp:order"],
        expires_at=_utc_now() + timedelta(hours=settings.eval_token_expire_hours),
    )
    session.add_all([user, profile, token_record])
    session.commit()
    return raw_token


def is_known_dataset_city(city: str | None) -> bool:
    """Helper indicating whether a city has a verified centroid in the v1 dataset."""
    return bool(city and city.strip().lower() in DATASET_CITY_CENTROIDS)
