from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.config import get_settings
from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.user import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserDocument,
    UserPublic,
)
from apps.api.services.auth_service import AuthService
from apps.api.services.email_service import EmailService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Auth"])

_settings = get_settings()
COOKIE_OPTS: dict = dict(
    httponly=True,
    samesite="lax",
    secure=_settings.ENVIRONMENT == "production",
)


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    response.set_cookie("access_token", access_token, max_age=15 * 60, **COOKIE_OPTS)
    response.set_cookie("refresh_token", refresh_token, max_age=7 * 24 * 3600, **COOKIE_OPTS)


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    service = AuthService(db)
    try:
        user = await service.register(body.email, body.password, body.full_name)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    access = service.create_access_token(str(user.id))
    refresh = await service.create_refresh_token(str(user.id))
    _set_auth_cookies(response, access, refresh)

    try:
        email_svc = EmailService()
        await email_svc.send_welcome(user.email, user.full_name)
    except Exception:
        pass

    return service.to_public(user)


@router.post("/login", response_model=UserPublic)
async def login(
    body: LoginRequest,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    service = AuthService(db)
    user = await service.login(body.email, body.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access = service.create_access_token(str(user.id))
    refresh = await service.create_refresh_token(str(user.id))
    _set_auth_cookies(response, access, refresh)
    return service.to_public(user)


@router.post("/logout")
async def logout(
    response: Response,
    refresh_token: Optional[str] = Cookie(None),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict:
    if refresh_token:
        service = AuthService(db)
        await service.revoke_refresh_token(refresh_token)
    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.post("/refresh", response_model=UserPublic)
async def refresh_tokens(
    response: Response,
    refresh_token: Optional[str] = Cookie(None),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token")

    service = AuthService(db)
    result = await service.rotate_refresh_token(refresh_token)
    if not result:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    new_access, new_refresh = result
    _set_auth_cookies(response, new_access, new_refresh)

    user_id = service.decode_access_token(new_access)
    user = await service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return service.to_public(user)


@router.get("/me", response_model=UserPublic)
async def get_me(current_user: UserDocument = Depends(get_current_user)) -> UserPublic:
    return UserPublic(
        id=str(current_user.id),
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
    )


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict:
    service = AuthService(db)
    user = await service.get_user_by_email(body.email)
    if user:
        token = await service.create_password_reset_token(str(user.id))
        try:
            email_svc = EmailService()
            await email_svc.send_password_reset(user.email, token)
        except Exception as e:
            logger.error(f"Reset email failed: {e}")
    return {"status": "ok", "message": "If that email exists, a reset link was sent"}


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict:
    service = AuthService(db)
    success = await service.reset_password(body.token, body.new_password)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )
    return {"status": "ok", "message": "Password updated successfully"}
