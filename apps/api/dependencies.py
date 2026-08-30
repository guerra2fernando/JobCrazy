from __future__ import annotations

from typing import Optional

from fastapi import Cookie, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.db.mongodb import get_database
from apps.api.models.user import UserDocument
from apps.api.services.auth_service import AuthService


async def get_current_user(
    access_token: Optional[str] = Cookie(None),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserDocument:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not access_token:
        raise credentials_exception

    service = AuthService(db)
    user_id = service.decode_access_token(access_token)
    if not user_id:
        raise credentials_exception

    user = await service.get_user_by_id(user_id)
    if not user or not user.is_active:
        raise credentials_exception

    return user
