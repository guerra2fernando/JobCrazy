import logging
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from typing import Optional
from apps.api.config import get_settings
from apps.api.db.collections import ensure_indexes

logger = logging.getLogger(__name__)

class MongoDBManager:
    client: Optional[AsyncIOMotorClient] = None
    db: Optional[AsyncIOMotorDatabase] = None

db_manager = MongoDBManager()

async def connect_to_mongo():
    settings = get_settings()
    logger.info(f"Connecting to MongoDB Atlas at {settings.MONGODB_URI.split('@')[-1] if '@' in settings.MONGODB_URI else 'localhost'}")
    db_manager.client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=5000,
        uuidRepresentation="standard"
    )
    db_manager.db = db_manager.client[settings.MONGODB_DB_NAME]
    logger.info("Connected to MongoDB successfully.")
    await ensure_indexes(db_manager.db)
    logger.info("MongoDB indexes and validators ready.")

async def close_mongo_connection():
    if db_manager.client:
        logger.info("Closing MongoDB connection...")
        db_manager.client.close()
        logger.info("MongoDB connection closed.")

def get_database() -> AsyncIOMotorDatabase:
    if db_manager.db is None:
        raise RuntimeError("Database connection not initialized.")
    return db_manager.db
