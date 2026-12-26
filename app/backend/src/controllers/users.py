# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..constants import (
    IS_PROD,
    PUBLIC_URL,
    REAL_NAMES_ENABLED,
    REGISTER_RATE_LIMIT_PER_IP,
    USERNAMES_ENABLED,
    EventType,
)
from ..crud.event_logs import log_event
from ..crud.users import (
    create_user,
    get_user_by_email,
    get_user_by_username,
    is_email_taken,
    is_username_taken,
    update_user,
)
from ..helpers.auth import (
    build_user_read_with_orgs,
    create_access_token,
    decode_access_token,
    get_current_nonmanaged_user,
    get_current_user,
    get_token_user,
    get_user_or_404,
    hash_password,
    issue_jwt_with_orgs,
    oauth2_scheme,
    password_matches,
    revoke_sessions,
    setup_new_user_stripe,
    sync_existing_user_to_stripe,
)
from ..helpers.auth_app import pre_login
from ..helpers.auth_tokens import (
    create_account_deletion_token,
    create_email_change_token,
    get_account_deletion_url,
    get_email_change_url,
)
from ..helpers.db import get_session
from ..helpers.email import (
    send_account_deletion_email,
    send_email_change_email,
    swallow_email_errors,
)
from ..helpers.exception import InvalidTokenException
from ..helpers.policies import can_manage_groups
from ..helpers.ratelimit import (
    check_user_cooldown_and_daily,
    ensure_rate_limit,
    ensure_user_cooldown_and_daily,
    get_client_ip,
    record_user_cooldown_and_daily,
)
from ..helpers.user_display import greeting_for
from ..helpers.username import username_conflict_as_409
from ..models.user import UserBase
from ..schemas.user import (
    AuthMessageResponse,
    UserChangeEmail,
    UserChangeInfo,
    UserChangePassword,
    UserCreate,
    UserRead,
    UserTokenUpdate,
)
from ..schemas.user_ext import UserCustomData

router = APIRouter()
logger = logging.getLogger(__name__)

RESET_PASSWORD_BASE_URL = f"{PUBLIC_URL}/reset-password"

# Rate limit constants
LOGIN_RATE_LIMIT_PER_IP = 10  # max attempts per IP
LOGIN_RATE_LIMIT_MINUTES = 15
REGISTER_RATE_LIMIT_MINUTES = 15
EMAIL_CHANGE_COOLDOWN_MINUTES = 5
EMAIL_CHANGE_DAILY_LIMIT = 5
# Renames free the old handle immediately, so an unthrottled loop lets someone
# squat names or hand one to an accomplice.
USERNAME_CHANGE_COOLDOWN_MINUTES = 5
USERNAME_CHANGE_DAILY_LIMIT = 5
ACCOUNT_DELETION_COOLDOWN_MINUTES = 5
ACCOUNT_DELETION_DAILY_LIMIT = 5
TOKEN_REFRESH_COOLDOWN_SECONDS = 300  # 5 minutes


@router.post("/users", response_model=UserTokenUpdate, status_code=status.HTTP_201_CREATED)
def register_user(*, request: Request, session: Session = Depends(get_session), user_create: UserCreate):
    ensure_rate_limit(
        action="register",
        quota=REGISTER_RATE_LIMIT_PER_IP,
        key=get_client_ip(request),
        duration_minutes=REGISTER_RATE_LIMIT_MINUTES,
    )

    user_create.email = user_create.email.lower()
    # This 409 lets a caller tell taken emails from free ones (account
    # enumeration). Accepted tradeoff: a signup form must tell the user the
    # email is taken so they can log in instead, so it can't return a uniform
    # response the way password-reset does. The per-IP register rate limit above
    # throttles bulk enumeration. Apps wanting zero enumeration need a
    # verification-first signup flow (always 2xx, "you already have an account"
    # email) — a larger change, intentionally not done here.
    if is_email_taken(session, user_create.email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    # Ignored when disabled, so a stray field can't populate an unused column.
    username = None
    if USERNAMES_ENABLED:
        if not user_create.username:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username is required")
        if is_username_taken(session, user_create.username):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")
        username = user_create.username

    # Not stored when disabled: a pseudonymous app must not keep real names it never shows.
    if REAL_NAMES_ENABLED and not (user_create.first_name and user_create.last_name):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="First and last name are required")
    first_name = user_create.first_name if REAL_NAMES_ENABLED else None
    last_name = user_create.last_name if REAL_NAMES_ENABLED else None

    custom_data: dict = {}
    if user_create.custom_data is not None:
        custom_data = user_create.custom_data.model_dump(exclude_none=True)

    user = UserBase(
        email=user_create.email,
        username=username,
        hashed_password=hash_password(user_create.password),
        first_name=first_name,
        last_name=last_name,
        custom_data=custom_data,
    )
    with username_conflict_as_409(session):
        create_user(session, user)

    setup_new_user_stripe(session, user)

    token = issue_jwt_with_orgs(session, user)

    # Log the registration event
    log_event(session, action=EventType.USER_REGISTER, user_id=user.id, request=request)

    return token


@router.post("/users/login", response_model=UserTokenUpdate, status_code=status.HTTP_200_OK)
def login_user(
    *,
    request: Request,
    session: Session = Depends(get_session),
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    ensure_rate_limit(
        action="login",
        quota=LOGIN_RATE_LIMIT_PER_IP,
        key=get_client_ip(request),
        duration_minutes=LOGIN_RATE_LIMIT_MINUTES,
    )

    identifier = form_data.username.strip().lower()
    password = form_data.password

    # Email stays a silent fallback so people who type theirs still get in.
    # The two can't collide because usernames forbid '@'.
    user = None
    if USERNAMES_ENABLED:
        user = get_user_by_username(session, identifier)
    user = user or get_user_by_email(session, identifier)

    # Unchanged when disabled, so existing apps keep the message they ship today.
    invalid_credentials = "Invalid credentials" if USERNAMES_ENABLED else "Invalid email or password"

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=invalid_credentials)

    hook = pre_login(session, user, password)
    if hook is False or (hook is None and not password_matches(user, password)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=invalid_credentials)

    # Log the login event
    log_event(session, action=EventType.USER_LOGIN, user_id=user.id, request=request)

    return issue_jwt_with_orgs(session, user)


@router.get("/users/me", response_model=UserRead, status_code=status.HTTP_200_OK)
def get_me(*, session: Session = Depends(get_session), current_user: UserRead = Depends(get_current_user)):
    """
    Get the details of the currently authenticated user, including organization memberships.
    """
    user = get_user_or_404(session, current_user.id)

    return build_user_read_with_orgs(session, user)


@router.put("/users/me/token", response_model=UserTokenUpdate, status_code=status.HTTP_200_OK)
def refresh_token(
    *,
    session: Session = Depends(get_session),
    token: str = Depends(oauth2_scheme),
):
    """
    Refresh the current user's token.
    Rate limited: won't issue new token if current one is less than 5 minutes old.
    """
    payload = decode_access_token(token)

    token_exp = payload.get("exp", 0)
    # Tokens minted before the iat claim count as old, so they refresh right away.
    token_created = payload.get("iat", 0)
    now = datetime.now(UTC).timestamp()
    data = payload.get("data", {})
    real_admin_id = data.get("real_admin_id")

    # Before the cooldown shortcut, or a revoked token would come back as valid.
    user = get_token_user(session, payload)

    user_read = build_user_read_with_orgs(session, user)

    if now - token_created < TOKEN_REFRESH_COOLDOWN_SECONDS:
        # Return current token info without generating new one, but with fresh user data
        return UserTokenUpdate(
            access_token=token,
            token_parsed=dict(
                user=user_read,
                created_at=datetime.fromtimestamp(token_created, tz=UTC),
                expires_at=datetime.fromtimestamp(token_exp, tz=UTC),
                real_admin_id=real_admin_id,
                parent_user_id=data.get("parent_user_id"),
            ),
            user=user_read,
        )

    # An impersonation or open-as session stays one, or refreshing hands its opener a plain session as the target.
    if actor_id := real_admin_id or data.get("parent_user_id"):
        actor = get_user_or_404(session, actor_id)  # get_token_user already checked it
        # An owner who lost the right to manage groups since opening the account doesn't keep it open
        if not real_admin_id and not can_manage_groups(session, UserRead.model_validate(actor)):
            raise InvalidTokenException("Session expired, please sign in again")
        return create_access_token(
            UserRead.model_validate(actor),
            token_version=user.token_version,
            impersonating_as=user_read if real_admin_id else None,
            open_as_managed_account=None if real_admin_id else user_read,
            actor_token_version=actor.token_version,
        )
    return create_access_token(user_read, token_version=user.token_version)


@router.get("/users/{user_id}", response_model=UserRead, status_code=status.HTTP_200_OK)
def get_user(
    *,
    session: Session = Depends(get_session),
    user_id: int,
    current_user: UserRead = Depends(get_current_user),
):
    """
    Get user details by ID. Only accessible by the user themselves or system admins.
    """
    # Users can only view their own details unless they're system admins
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    user = get_user_or_404(session, user_id)
    return build_user_read_with_orgs(session, user)


@router.patch("/users/me", response_model=UserRead, status_code=status.HTTP_200_OK)
def update_me(
    *,
    request: Request,
    session: Session = Depends(get_session),
    user_change_info: UserChangeInfo,
    # Block managed accounts: their owner manages naming via /me/managed-accounts/:id.
    current_user: UserRead = Depends(get_current_nonmanaged_user),
):
    """
    Update the profile (name) of the currently authenticated user.
    Email changes are handled separately via POST /users/me/email-changes.
    """
    user = get_user_or_404(session, current_user.id)
    # Locked until the commit, or two saves at once would each write back custom_data without the other's fields.
    session.refresh(user, with_for_update=True)

    if REAL_NAMES_ENABLED and user_change_info.first_name is not None:
        user.first_name = user_change_info.first_name

    if REAL_NAMES_ENABLED and user_change_info.last_name is not None:
        user.last_name = user_change_info.last_name

    if USERNAMES_ENABLED and user_change_info.username is not None and user_change_info.username != user.username:
        ensure_user_cooldown_and_daily(
            action="username-change",
            user_id=user.id,
            cooldown_minutes=USERNAME_CHANGE_COOLDOWN_MINUTES,
            daily_quota=USERNAME_CHANGE_DAILY_LIMIT,
        )
        if is_username_taken(session, user_change_info.username, exclude_user_id=user.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")
        user.username = user_change_info.username

    if user_change_info.custom_data is not None:
        incoming = user_change_info.custom_data.model_dump(exclude_unset=True, exclude_none=True)
        merged = {**(user.custom_data or {}), **incoming}
        # mode="json" so stored ISO-string datetimes (e.g. last_seen_at) stay
        # JSON-serializable for the JSONB write instead of becoming datetime objects.
        user.custom_data = UserCustomData(**merged).model_dump(mode="json", exclude_none=True)

    with username_conflict_as_409(session):
        update_user(session, user)

    sync_existing_user_to_stripe(user)

    # Log profile update
    log_event(session, action=EventType.USER_PROFILE_UPDATE, user_id=user.id, request=request)

    return build_user_read_with_orgs(session, user)


@router.put(
    "/users/me/password",
    response_model=UserTokenUpdate,
    status_code=status.HTTP_200_OK,
)
def update_my_password(
    *,
    request: Request,
    session: Session = Depends(get_session),
    user_change_pwd: UserChangePassword,
    # Managed accounts have no password to change.
    current_user: UserRead = Depends(get_current_nonmanaged_user),
):
    """
    Update the password of the currently authenticated user.
    Signs out every other session and returns a fresh token for this one.
    """
    user = get_user_or_404(session, current_user.id)

    if not password_matches(user, user_change_pwd.old_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid current password")

    if user_change_pwd.old_password == user_change_pwd.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the old one",
        )

    user.hashed_password = hash_password(user_change_pwd.new_password)
    revoke_sessions(user)
    update_user(session, user)

    # Log password change
    log_event(session, action=EventType.USER_PASSWORD_CHANGE, user_id=user.id, request=request)

    return issue_jwt_with_orgs(session, user)


@router.post(
    "/users/me/email-changes",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
)
def request_email_change(
    *,
    request: Request,
    session: Session = Depends(get_session),
    body: UserChangeEmail,
    # Managed accounts have no email; nothing to change.
    current_user: UserRead = Depends(get_current_nonmanaged_user),
):
    """
    Request to change the email address of the currently authenticated user.
    Sends a confirmation email to the new address with a verification link.
    """
    user = get_user_or_404(session, current_user.id)

    # Verify current password
    if not password_matches(user, body.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")

    # Normalize and validate new email
    new_email = body.new_email.lower().strip()
    if new_email == user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="New email must be different from current email"
        )

    # Check if new email is already taken
    if is_email_taken(session, new_email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use")

    ensure_user_cooldown_and_daily(
        action="email-change",
        user_id=user.id,
        cooldown_minutes=EMAIL_CHANGE_COOLDOWN_MINUTES,
        daily_quota=EMAIL_CHANGE_DAILY_LIMIT,
    )

    # Generate token and send email to NEW address
    token = create_email_change_token(user.id, user.email, new_email, user.token_version)
    confirmation_url = get_email_change_url(token)

    with swallow_email_errors():
        send_email_change_email(
            to_email=new_email,
            username=greeting_for(user),
            confirmation_link=confirmation_url,
        )

    # Log the request
    log_event(
        session,
        action=EventType.USER_PROFILE_UPDATE,
        user_id=user.id,
        request=request,
        details={"action": "email_change_requested", "new_email": new_email},
    )

    return AuthMessageResponse(message="Confirmation email sent to your new address")


@router.post(
    "/users/me/account-deletions",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
)
def request_account_deletion(
    *,
    request: Request,
    session: Session = Depends(get_session),
    # Only the group owner can delete a managed account (via /me/managed-accounts/:id).
    current_user: UserRead = Depends(get_current_nonmanaged_user),
):
    """
    Request deletion of the current user's account.
    Sends a confirmation email with a link that expires in 1 hour.
    """
    user = get_user_or_404(session, current_user.id)

    if not user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot send deletion email: no email address on file",
        )

    # Recorded only once the email went out, so a failed send can be retried right away.
    limits = dict(
        action="account-deletion-request",
        user_id=user.id,
        cooldown_minutes=ACCOUNT_DELETION_COOLDOWN_MINUTES,
        daily_quota=ACCOUNT_DELETION_DAILY_LIMIT,
    )
    check_user_cooldown_and_daily(**limits)

    token = create_account_deletion_token(user.id, user.email)
    confirmation_url = get_account_deletion_url(token)

    # Surface email-send failures: if the user can't get the link, they must be
    # told to contact support instead of seeing a misleading "check your email".
    try:
        send_account_deletion_email(
            to_email=user.email,
            username=greeting_for(user),
            confirmation_link=confirmation_url,
        )
    except Exception as exc:
        # In dev (no Mailgun) every send fails — log the URL so the dev can
        # complete the flow manually. Never in prod: it carries a bearer token.
        logger.warning(
            "Account deletion email send failed for user_id=%s. Confirmation URL: %s",
            user.id,
            "<redacted>" if IS_PROD else confirmation_url,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="email_send_failed",
        ) from exc

    record_user_cooldown_and_daily(**limits)
    log_event(session, action=EventType.USER_DELETE_REQUEST, user_id=user.id, request=request)

    return AuthMessageResponse(message="Confirmation email sent")
