from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    """Application settings loaded from environment or defaults."""

    app_name: str = "AI Employee OS - Invoice Generator"
    app_version: str = "1.0.0"
    environment: str = "development"

    database_path: str = str(BACKEND_ROOT / "data" / "ai_employee_invoices.db")
    pdf_output_dir: str = str(BACKEND_ROOT / "data" / "invoices_pdf")
    dataset_path: str = str(PROJECT_ROOT / "Dataset" / "online_retail_II.xlsx")

    frontend_base_url: str = "http://localhost:3000"
    backend_cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    company_name: str = "AI Employee OS Corp."
    company_email: str = "billing@aiemployeeos.com"
    company_phone: str = "+1 (555) 234-5678"
    company_address: str = "450 Innovation Drive, Suite 400, San Francisco, CA 94105"
    default_currency: str = "USD"
    default_tax_percent: float = 0.0

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    def resolve_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        if not p.is_absolute():
            return (BACKEND_ROOT / p).resolve()
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
