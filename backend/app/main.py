import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.session import init_db
from app.api.router import api_router
from app.services.youtube.mcp_client import mcp_client
from app.workers.queue_worker import worker

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("dang_video_tu_dong")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing DangVideoTuDong Backend...")
    # Initialize DB tables
    await init_db()
    logger.info("Database initialized successfully.")
    
    # Auto-start MCP Client if binary and client secret are available
    if mcp_client.is_binary_available and mcp_client.is_client_secret_available:
        logger.info("MCP Binary & client_secret detected. Initializing...")
        await mcp_client.start()
    else:
        logger.info("Hệ thống đã sẵn sàng. Chờ cấu hình client_secret.json để kết nối kênh.")
        
    # Start background queue worker
    await worker.start()
    logger.info("Queue Worker started successfully.")

    yield
    
    logger.info("Shutting down DangVideoTuDong Backend...")
    await worker.stop()
    await mcp_client.stop()

app = FastAPI(
    title="DangVideoTuDong API",
    description="Hệ thống đăng video YouTube tự động đa kênh local trên Windows",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
