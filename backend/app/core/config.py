from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
import os

class Settings(BaseSettings):
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    STORAGE_DIR: str = "storage"
    TIMEZONE: str = "Asia/Ho_Chi_Minh"
    LOG_LEVEL: str = "INFO"
    MCP_BINARY_PATH: str = "bin/youtube-uploader-mcp-windows-amd64.exe"
    GOOGLE_CLIENT_SECRET_PATH: str = "secrets/client_secret.json"
    YOUTUBE_API_MODE: str = "direct"

    # Phase 3: Drive, ASR & AI Metadata (optional — manual fallback works without keys)
    ASR_PROVIDER: str = "none"  # none, fireworks, deepgram
    ASR_API_KEY: str = ""
    LLM_PROVIDER: str = "none"  # none, openai, fireworks, gemini
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    MAX_DRIVE_DOWNLOAD_MB: int = 2048
    MAX_ASR_MINUTES_PER_VIDEO: int = 60
    
    # Origins allowed for CORS
    # Lưu ý: frontend gọi API qua proxy /api của Vite nên CORS chỉ là lớp dự phòng.
    CORS_ORIGINS: list[str] = [
        "http://localhost:5280",
        "http://127.0.0.1:5280",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def base_dir(self) -> Path:
        return Path(__file__).resolve().parent.parent.parent.parent

    @property
    def storage_path(self) -> Path:
        return self.base_dir / self.STORAGE_DIR

    @property
    def staging_path(self) -> Path:
        return self.storage_path / "staging"

    @property
    def thumbnails_path(self) -> Path:
        return self.storage_path / "thumbnails"

    @property
    def transcripts_path(self) -> Path:
        return self.storage_path / "transcripts"

    @property
    def logs_path(self) -> Path:
        return self.storage_path / "logs"

    @property
    def mcp_workspace_path(self) -> Path:
        return self.storage_path / "mcp"

    @property
    def database_path(self) -> Path:
        return self.storage_path / "database.sqlite3"

    @property
    def database_url(self) -> str:
        db_file = str(self.database_path.as_posix())
        return f"sqlite+aiosqlite:///{db_file}"

    def ensure_directories(self) -> None:
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.staging_path.mkdir(parents=True, exist_ok=True)
        self.thumbnails_path.mkdir(parents=True, exist_ok=True)
        self.transcripts_path.mkdir(parents=True, exist_ok=True)
        self.logs_path.mkdir(parents=True, exist_ok=True)
        self.mcp_workspace_path.mkdir(parents=True, exist_ok=True)
        (self.base_dir / "secrets").mkdir(parents=True, exist_ok=True)



settings = Settings()
