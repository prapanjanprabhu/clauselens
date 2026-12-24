from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    database_url: str = "postgresql+psycopg://clauselens:clauselens@localhost:5433/clauselens"
    frontend_origin: str = "http://localhost:3000"
    max_upload_mb: int = 20
    max_pages: int = 500
    max_documents_per_session: int = 25

    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = ""
    max_agent_rounds: int = 5

    @property
    def sqlalchemy_url(self) -> str:
        # Hosts such as Neon hand out "postgresql://"; select the psycopg 3 driver.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url[len(prefix):]
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
