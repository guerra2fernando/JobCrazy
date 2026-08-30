from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from motor.motor_asyncio import AsyncIOMotorDatabase
from passlib.context import CryptContext

from apps.api.config import get_settings
from apps.api.models.user import UserDocument, UserPublic

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AuthService:
    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self._db = db
        self._settings = get_settings()

    def hash_password(self, password: str) -> str:
        return pwd_context.hash(password)

    def verify_password(self, plain: str, hashed: str) -> bool:
        return pwd_context.verify(plain, hashed)

    def create_access_token(self, user_id: str) -> str:
        expire = _now() + timedelta(minutes=self._settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        payload = {"sub": user_id, "exp": expire, "type": "access"}
        return jwt.encode(payload, self._settings.JWT_SECRET, algorithm=self._settings.JWT_ALGORITHM)

    def decode_access_token(self, token: str) -> Optional[str]:
        try:
            payload = jwt.decode(token, self._settings.JWT_SECRET, algorithms=[self._settings.JWT_ALGORITHM])
            if payload.get("type") != "access":
                return None
            return payload.get("sub")
        except JWTError:
            return None

    async def create_refresh_token(self, user_id: str) -> str:
        token = str(uuid.uuid4())
        expire = _now() + timedelta(days=self._settings.REFRESH_TOKEN_EXPIRE_DAYS)
        doc = {
            "user_id": user_id,
            "token": token,
            "expires_at": expire,
            "revoked": False,
            "created_at": _now(),
        }
        await self._db["refresh_tokens"].insert_one(doc)
        return token

    async def rotate_refresh_token(self, old_token: str) -> Optional[tuple[str, str]]:
        record = await self._db["refresh_tokens"].find_one({"token": old_token, "revoked": False})
        if not record:
            return None
        expires_at = record["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < _now():
            return None

        user_id = record["user_id"]
        await self._db["refresh_tokens"].update_one({"_id": record["_id"]}, {"$set": {"revoked": True}})

        access = self.create_access_token(user_id)
        refresh = await self.create_refresh_token(user_id)
        return access, refresh

    async def revoke_refresh_token(self, token: str) -> None:
        await self._db["refresh_tokens"].update_one({"token": token}, {"$set": {"revoked": True}})

    async def get_user_by_email(self, email: str) -> Optional[UserDocument]:
        doc = await self._db["users"].find_one({"email": email.lower()})
        if not doc:
            return None
        doc["_id"] = str(doc["_id"])
        return UserDocument.model_validate(doc)

    async def get_user_by_id(self, user_id: str) -> Optional[UserDocument]:
        from bson import ObjectId
        if not ObjectId.is_valid(user_id):
            return None
        doc = await self._db["users"].find_one({"_id": ObjectId(user_id)})
        if not doc:
            return None
        doc["_id"] = str(doc["_id"])
        return UserDocument.model_validate(doc)

    async def register(self, email: str, password: str, full_name: str) -> UserDocument:
        existing = await self.get_user_by_email(email)
        if existing:
            raise ValueError("Email already registered")
        doc = {
            "email": email.lower(),
            "hashed_password": self.hash_password(password),
            "full_name": full_name,
            "is_active": True,
            "created_at": _now(),
            "updated_at": _now(),
        }
        result = await self._db["users"].insert_one(doc)
        doc["_id"] = str(result.inserted_id)
        return UserDocument.model_validate(doc)

    async def login(self, email: str, password: str) -> Optional[UserDocument]:
        user = await self.get_user_by_email(email)
        if not user or not self.verify_password(password, user.hashed_password):
            return None
        if not user.is_active:
            return None
        return user

    def to_public(self, user: UserDocument) -> UserPublic:
        return UserPublic(
            id=str(user.id),
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            created_at=user.created_at,
        )

    async def create_password_reset_token(self, user_id: str) -> str:
        token = str(uuid.uuid4())
        expire = _now() + timedelta(hours=1)
        doc = {
            "user_id": user_id,
            "token": token,
            "expires_at": expire,
            "used": False,
            "created_at": _now(),
        }
        await self._db["password_reset_tokens"].insert_one(doc)
        return token

    async def reset_password(self, token: str, new_password: str) -> bool:
        record = await self._db["password_reset_tokens"].find_one({"token": token, "used": False})
        if not record:
            return False
        expires_at = record["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < _now():
            return False

        hashed = self.hash_password(new_password)
        from bson import ObjectId
        await self._db["users"].update_one(
            {"_id": ObjectId(record["user_id"])},
            {"$set": {"hashed_password": hashed, "updated_at": _now()}},
        )
        await self._db["password_reset_tokens"].update_one(
            {"_id": record["_id"]}, {"$set": {"used": True}}
        )
        return True
