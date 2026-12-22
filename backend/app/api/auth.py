from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_user_repo
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.repositories.users import UserRepository
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest, UserPublic
from app.services.auth import AuthService

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _client_key(request: Request, scope: str, email: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{scope}:{host}:{email}"


def _enforce_rate_limit(request: Request, scope: str, email: str) -> None:
    limiter: SlidingWindowRateLimiter | None = getattr(request.app.state, "auth_rate_limiter", None)
    if limiter is None:
        return
    allowed, retry_after = limiter.allow(_client_key(request, scope, email))
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )


def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(user_repo=user_repo, settings=settings)


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    request: Request,
    payload: SignupRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    _enforce_rate_limit(request, "signup", payload.email)
    return await auth_service.signup(payload)


@router.post("/login", response_model=AuthResponse)
async def login(
    request: Request,
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    _enforce_rate_limit(request, "login", payload.email)
    return await auth_service.login(payload)


@router.get("/me", response_model=UserPublic)
async def get_me(
    current_user: Annotated[UserPublic, Depends(get_current_user)],
) -> UserPublic:
    return current_user
