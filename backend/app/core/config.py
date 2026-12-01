from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "TrustWise API"
    APP_VERSION: str = "0.1.0"
    DATABASE_URL: str = "sqlite+aiosqlite:///./trustwise.db"
    MESH_SHARED_SECRET: str = "tw_dev_mesh_secret_change_in_prod"
    TRANSFER_TOKEN_TTL_SECONDS: int = 300
    PEER_ONLINE_TIMEOUT_SECONDS: int = 90
    SUPERWISER_API_URL: str = "http://127.0.0.1:8001"
    SUPERWISER_API_KEY: str = "sw_live_master_superwiser_key"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

