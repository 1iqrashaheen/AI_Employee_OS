Write-Host "Seeding database if needed..." -ForegroundColor Cyan
python scripts/seed_dataset.py
Write-Host "Launching AI Employee OS - Invoice Generator (Streamlit)..." -ForegroundColor Green
streamlit run frontend_streamlit/app.py
