from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "HackIA Backend"
    app_version: str = "0.1.0"
    app_description: str = "API do backend HackIA construída com FastAPI."
    api_prefix: str = "/api/v1"
    debug: bool = False

    # Origens liberadas no CORS, separadas por vírgula. "*" libera qualquer origem.
    cors_origins: str = "*"

    # Supabase > Connect > Direct > Session pooler. Sem ela, as rotas da ANP respondem 503.
    database_url: str | None = None
    db_pool_min: int = 1
    db_pool_max: int = 5

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
