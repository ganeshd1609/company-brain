
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    APP_ENV: Literal["development", "staging"] = "development"
    WORKFLOWS_ENABLED: bool = True
    HR_POLICY_FILE: str = ""
    HR_POLICY_SHA256: str = ""
    ALLOW_EXTERNAL_EMBEDDINGS: bool = False
    APP_NAME: str = "Company Brain"
    APP_VERSION: str = "0.1.0"

    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "company_brain"
    POSTGRES_USER: str = "company_brain"
    POSTGRES_PASSWORD: str = "company_brain_dev"

    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "company_brain_dev"

    GEMINI_API_KEY: str = ""
    REVIEW_DB: Path = PROJECT_ROOT / ".company-brain" / "reviews.sqlite3"

    model_config = SettingsConfigDict(
        hide_input_in_errors=True,
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
    )

    @model_validator(mode="after")
    def staging_credentials(self):
        if self.APP_ENV == "staging" and any(
            not value.strip() or value == "company_brain_dev"
            for value in (self.POSTGRES_PASSWORD, self.NEO4J_PASSWORD)
        ):
            raise ValueError("Staging requires dedicated database credentials.")
        return self

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+psycopg://"
            f"{quote(self.POSTGRES_USER, safe='')}:{quote(self.POSTGRES_PASSWORD, safe='')}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}"
            f"/{self.POSTGRES_DB}"
        )


settings = Settings()
