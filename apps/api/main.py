import logging
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from apps.api.config import get_settings
from apps.api.db.mongodb import connect_to_mongo, close_mongo_connection, get_database
from apps.api.routes.auth import router as auth_router
from apps.api.routes.profile import router as profile_router
from apps.api.routes.jobs import router as jobs_router
from apps.api.routes.scoring import router as scoring_router
from apps.api.routes.applications import router as applications_router
from apps.api.routes.review import router as review_router
from apps.api.routes.settings import router as settings_router
from apps.api.services.scheduler import init_scheduler, shutdown_scheduler
from apps.api.middleware.rate_limit import RateLimitMiddleware

logging.basicConfig(
    level=logging.INFO,
    format='{"time":"%(asctime)s","level":"%(levelname)s","name":"%(name)s","message":"%(message)s"}',
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Initializing CareerAgent API backend...")
    await connect_to_mongo()
    db = get_database()
    await init_scheduler(db)
    yield
    # Shutdown
    logger.info("Shutting down CareerAgent API backend...")
    await shutdown_scheduler()
    await close_mongo_connection()

settings = get_settings()

app = FastAPI(
    title="CareerAgent API",
    description="Autonomous Career Operating System Backend",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(RateLimitMiddleware, max_requests=120, window_seconds=60)

# Register route modules
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(jobs_router)
app.include_router(scoring_router)
app.include_router(applications_router)
app.include_router(review_router)
app.include_router(settings_router)



@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "service": "CareerAgent API",
        "environment": settings.ENVIRONMENT,
        "region": settings.AWS_REGION
    }

@app.get("/health/db", tags=["System"])
async def db_health_check():
    try:
        db = get_database()
        # Ping mongo
        await db.command("ping")
        return {"status": "connected", "database": settings.MONGODB_DB_NAME}
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unreachable: {str(e)}"
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("apps.api.main:app", host="0.0.0.0", port=8000, reload=True)
