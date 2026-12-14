"""Login, logout, current session and password change (LLD P0-07 section 6)."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from smarthome.api.identity import PrincipalDep
from smarthome.api.security import COOKIE_NAME, client_ip, error
from smarthome.auth.demo_login import (
    DEMO_GROUP_COOKIE,
    DEMO_GROUP_MAX_AGE_S,
    DemoRole,
    demo_account,
    demo_group_from,
    demo_login_active,
    demo_roles_available,
    is_demo_identity,
    new_demo_group,
    scope_violation,
)
from smarthome.auth.passwords import WeakPasswordError
from smarthome.auth.service import (
    AuthService,
    InvalidCredentialsError,
    LoginResult,
    Principal,
    TooManyAttemptsError,
)
from smarthome.auth.store import HomeRole
from smarthome.core.retired_homes import RETIRED_HOME_ID
from smarthome.demo_home import HOME_ID

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Bounded so a huge body cannot be used to burn CPU in the hasher; policy limits come later.
Secret = Annotated[str, Field(min_length=1, max_length=1024)]


class LoginBody(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Secret


class PasswordBody(BaseModel):
    current_password: Secret
    new_password: Secret


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str


class HomeOut(BaseModel):
    id: str
    name: str
    role: str


class SessionOut(BaseModel):
    user: UserOut
    homes: list[HomeOut]
    csrf_token: str


class DemoLoginBody(BaseModel):
    role: Literal["owner", "member", "guest"]


class DemoOptionsOut(BaseModel):
    roles: list[DemoRole]


def _service(request: Request) -> AuthService:
    service: AuthService | None = request.app.state.auth
    if service is None:
        raise error(
            status.HTTP_501_NOT_IMPLEMENTED,
            "AUTH_NOT_CONFIGURED",
            "Đăng nhập cần PostgreSQL (SMARTHOME_DATABASE_URL).",
        )
    return service


def _session_out(principal: Principal, homes: list[HomeRole], csrf: str) -> SessionOut:
    return SessionOut(
        user=UserOut(
            id=principal.user_id, email=principal.email, display_name=principal.display_name
        ),
        homes=[
            HomeOut(id=h.home_id, name=h.name, role=h.role.value)
            for h in homes
            if h.home_id != RETIRED_HOME_ID
        ],
        csrf_token=csrf,
    )


def _too_many(exc: TooManyAttemptsError) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        detail={"code": "TOO_MANY_ATTEMPTS", "message": "Quá nhiều lần thử. Hãy thử lại sau."},
        headers={"Retry-After": str(exc.retry_after_s)},
    )


def _invalid() -> HTTPException:
    return error(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Email hoặc mật khẩu sai.")


@router.post("/login", response_model=SessionOut)
async def login(body: LoginBody, request: Request, response: Response) -> SessionOut:
    service = _service(request)
    settings = request.app.state.settings
    try:
        result: LoginResult = await service.login(
            body.email,
            body.password,
            client_ip(request),
            current_token=request.cookies.get(COOKIE_NAME),
        )
    except InvalidCredentialsError:
        raise _invalid() from None
    except TooManyAttemptsError as exc:
        raise _too_many(exc) from None
    max_age = int((result.expires_at - service.now()).total_seconds())
    response.set_cookie(
        COOKIE_NAME,
        result.token,
        max_age=max_age,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return _session_out(result.principal, result.homes, result.csrf_token)


@router.get("/demo-options", response_model=DemoOptionsOut)
async def demo_options(request: Request) -> DemoOptionsOut:
    """Which demo roles can sign in. Public and secret-free: only role names are returned."""
    return DemoOptionsOut(roles=demo_roles_available(request.app.state.settings))


@router.post("/demo-login", response_model=SessionOut)
async def demo_login(body: DemoLoginBody, request: Request, response: Response) -> SessionOut:
    """Sign in as a synthetic demo account. Same login path, throttling and audit as e-mail
    sign-in; the password comes from a runtime secret and never leaves the server. A caller
    that already has a session must send the CSRF token (checked by the middleware), and the
    previous session is revoked, with its WebSocket authorizations."""
    settings = request.app.state.settings
    if not demo_login_active(settings):
        # Hidden, not forbidden: a disabled demo does not advertise itself.
        raise error(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Không tìm thấy.")
    account = demo_account(settings, body.role)
    if account is None:
        raise error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DEMO_ROLE_UNAVAILABLE",
            "Vai trò demo này chưa sẵn sàng.",
        )
    service = _service(request)
    ip = client_ip(request)
    retry_after = request.app.state.demo_limiter.retry_after_s(ip)
    if retry_after is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "DEMO_RATE_LIMITED",
                "message": "Quá nhiều lần đăng nhập demo. Hãy thử lại sau.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    # Identity, membership and home are checked before the password is verified ...
    user = await service.store.get_user(account.user_id)
    if user is None:
        raise error(
            status.HTTP_503_SERVICE_UNAVAILABLE, "DEMO_UNAVAILABLE", "Tài khoản demo chưa được tạo."
        )
    homes = await service.store.homes_for_user(account.user_id)
    if scope_violation(account, user.id, user.email, homes) is not None:
        raise error(status.HTTP_403_FORBIDDEN, "DEMO_ACCOUNT_SCOPE", "Tài khoản demo không hợp lệ.")
    if not request.app.state.control.home_is_simulator_only(HOME_ID):
        # Quick login is only ever for the simulated demo home, whatever its name says.
        raise error(
            status.HTTP_403_FORBIDDEN,
            "DEMO_HOME_NOT_SIMULATED",
            "Nhà này không phải nhà mô phỏng.",
        )

    current = request.cookies.get(COOKIE_NAME)
    previous = await service.authenticate(current) if current else None
    try:
        result = await service.login(account.email, account.password, ip, current_token=current)
    except InvalidCredentialsError:
        # The configured demo password no longer matches the stored hash (re-seed needed).
        raise error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DEMO_UNAVAILABLE",
            "Tài khoản demo chưa sẵn sàng. Hãy báo quản trị viên.",
        ) from None
    except TooManyAttemptsError as exc:
        raise _too_many(exc) from None
    if previous is not None and previous.session_id is not None:
        # The login revoked the previous session in the database; close its sockets now.
        request.app.state.ws_auth.session_revoked(previous.session_id)
    # ... and again on the session just created: a change in between must not yield a session.
    if scope_violation(account, result.principal.user_id, result.principal.email, result.homes):
        await service.logout(result.principal)
        raise error(status.HTTP_403_FORBIDDEN, "DEMO_ACCOUNT_SCOPE", "Tài khoản demo không hợp lệ.")
    response.set_cookie(
        COOKIE_NAME,
        result.token,
        max_age=int((result.expires_at - service.now()).total_seconds()),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    # The visitor's group survives sign-out and role switching: it decides which demo requests this
    # browser may see and approve. A browser that already has one keeps it.
    response.set_cookie(
        DEMO_GROUP_COOKIE,
        demo_group_from(request.cookies.get(DEMO_GROUP_COOKIE)) or new_demo_group(),
        max_age=DEMO_GROUP_MAX_AGE_S,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return _session_out(result.principal, result.homes, result.csrf_token)


@router.get("/session", response_model=SessionOut)
async def session(request: Request, principal: PrincipalDep) -> SessionOut:
    if principal.session_id is None or principal.csrf_token is None:
        raise error(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Cần đăng nhập.")
    homes = await _service(request).store.homes_for_user(principal.user_id)
    return _session_out(principal, homes, principal.csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> Response:
    principal: Principal | None = getattr(request.state, "principal", None)
    if principal is not None and principal.session_id is not None:
        await _service(request).logout(principal)
        # Committed: close WebSocket authorizations of this session (S2-03).
        request.app.state.ws_auth.session_revoked(principal.session_id)
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    out.delete_cookie(
        COOKIE_NAME,
        path="/",
        secure=request.app.state.settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return out


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: PasswordBody, request: Request, principal: PrincipalDep) -> None:
    if principal.session_id is None:
        raise error(status.HTTP_403_FORBIDDEN, "NO_SESSION", "Cần phiên đăng nhập thật.")
    if is_demo_identity(principal.email, principal.dev):
        # Demo passwords are shared by every visitor; only the operator may change them.
        raise error(
            status.HTTP_403_FORBIDDEN,
            "DEMO_SESSION_LIMITED",
            "Phiên dùng thử không được đổi mật khẩu.",
        )
    try:
        await _service(request).change_password(
            principal, body.current_password, body.new_password, client_ip(request)
        )
    except InvalidCredentialsError:
        raise _invalid() from None
    except TooManyAttemptsError as exc:
        raise _too_many(exc) from None
    except WeakPasswordError as exc:
        raise error(422, "WEAK_PASSWORD", exc.reason) from None
    # Committed: the other sessions were revoked, so are their WebSocket authorizations.
    request.app.state.ws_auth.user_sessions_revoked(
        principal.user_id, keep_session_id=principal.session_id
    )
