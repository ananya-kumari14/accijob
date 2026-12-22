from fastapi import HTTPException, status

from app.core.config import Settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import UserRole
from app.repositories.users import DuplicateEmailError, UserRepository
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest, user_doc_to_public

GENERIC_AUTH_ERROR = "Invalid email or password."


class AuthService:
    """Authentication domain service handling signup and login."""

    def __init__(self, user_repo: UserRepository, settings: Settings) -> None:
        self._user_repo = user_repo
        self._settings = settings

    async def signup(self, payload: SignupRequest) -> AuthResponse:
        # Always force public registrations to the `fan` role.
        password_hash = await hash_password(payload.password)
        try:
            user_doc = await self._user_repo.create_user(
                name=payload.name,
                email=payload.email,
                password_hash=password_hash,
                role=UserRole.FAN,
            )
        except DuplicateEmailError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            ) from exc

        token = create_access_token(str(user_doc["_id"]), self._settings)
        return AuthResponse(token=token, user=user_doc_to_public(user_doc))

    async def login(self, payload: LoginRequest) -> AuthResponse:
        user_doc = await self._user_repo.find_by_email(payload.email)
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=GENERIC_AUTH_ERROR,
            )

        is_valid = await verify_password(payload.password, user_doc["passwordHash"])
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=GENERIC_AUTH_ERROR,
            )

        token = create_access_token(str(user_doc["_id"]), self._settings)
        return AuthResponse(token=token, user=user_doc_to_public(user_doc))
