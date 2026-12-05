# AI WhatsApp Assistant (Simulated Demo)

Customer support assistant for a sample store. Answers order questions and confirmations
using sample data (`orders.json`). Uses Claude API if a key is set, otherwise a rule-based fallback.

## Run
```
pip install -r requirements.txt
# optional, for real AI replies:
#   Windows (PowerShell): $env:ANTHROPIC_API_KEY="your-key"
#   Mac/Linux:            export ANTHROPIC_API_KEY="your-key"
uvicorn main:app --reload
```
Open http://127.0.0.1:8000

## Files
- `main.py` - FastAPI backend + AI logic
- `orders.json` - sample store data
- `static/index.html` - simulated WhatsApp chat UI

## Real WhatsApp (optional, future work)
Meta WhatsApp Cloud API: add a `/webhook` endpoint that passes incoming text to `ai_reply()` and sends the reply via the Graph API.
