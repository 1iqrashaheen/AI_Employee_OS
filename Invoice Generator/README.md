# AI Employee OS — Invoice Generator Module

An Invoice Generator module built with **FastAPI**, **Streamlit**, **SQLite** (PostgreSQL-ready normalized schema), and the **UCI Online Retail II** dataset (`Dataset/online_retail_II.xlsx`).

## Folder Structure

```text
2nd project/
├── Dataset/
│   └── online_retail_II.xlsx       # UCI Online Retail II source dataset
├── backend/
│   ├── app/
│   │   ├── api/routes/             # Modular FastAPI endpoints
│   │   ├── core/config.py          # App & company branding configuration
│   │   ├── db/                     # Normalized SQLite schema & connection layer
│   │   ├── schemas/                # Pydantic request/response models
│   │   └── services/               # Calculations, dataset import, PDF, QR, reminders
│   ├── data/                       # SQLite DB & exported PDFs
│   ├── tests/                      # Comprehensive unit & lifecycle tests
│   └── requirements.txt
├── frontend_streamlit/
│   └── app.py                      # Full interactive Streamlit dashboard UI
├── docs/
│   └── INTEGRATION_CONTRACT.md     # CRM, Reporting & Workflow Automation contract
└── scripts/
    ├── seed_dataset.py             # CLI script to import UCI dataset into SQLite
    └── run_streamlit.ps1           # PowerShell launcher for Streamlit UI
```

## Quick Start (Streamlit UI)

1. Seed the database from `Dataset/online_retail_II.xlsx` (also auto-runs on startup):
   ```powershell
   python scripts/seed_dataset.py
   ```
2. Launch the **Streamlit Dashboard**:
   ```powershell
   streamlit run frontend_streamlit/app.py
   ```
3. Optional — Run the **FastAPI REST API** (for team CRM/Reporting integration & Swagger UI at `/docs`):
   ```powershell
   uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
   ```
