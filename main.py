import json
import os
import re

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="AI WhatsApp Assistant (Demo)")
app.mount("/static", StaticFiles(directory="static"), name="static")

DATA = json.load(open("orders.json", encoding="utf-8"))
HISTORY: dict[str, list[dict]] = {}  # session_id -> messages

PENDING_ORDERS: dict[str, dict] = {}  # session_id -> {"item": str, "qty": int}
SESSION_ORDERS: dict[str, list[str]] = {}  # session_id -> list of created order_ids


def extract_name(text: str) -> str | None:
    cleaned = text.strip()
    # Agar user ne sirf 1 ya 2 words ka naam bheja ho (e.g. "Ayesha" ya "Ali Raza")
    if re.fullmatch(r"[A-Za-z]{2,20}(?:\s+[A-Za-z]{2,20})?", cleaned):
        stop_words = {
            "order", "confirm", "status", "price", "prices", "mobile", "mobiles",
            "laptop", "laptops", "mouse", "mice", "keyboard", "keyboards",
            "headphones", "delivery", "return", "time", "timing", "hours", "open",
            "hello", "hi", "hey", "thanks", "thank", "shukriya", "ok", "okay", "yes", "no"
        }
        if cleaned.lower() not in stop_words:
            return cleaned.title()

    # Agar sentence mein naam likha ho (e.g. "mera naam Ayesha hai", "I am Usman", "name is Hamza")
    m = re.search(
        r"\b(?:my name is|i am|im|name is|mera naam|naam hai|main)\s+([A-Za-z]{2,20})(?:\s+hai|\s+hoon|\b)",
        cleaned,
        re.I,
    )
    if m:
        return m.group(1).title()
    return None

def save_data():
    with open("orders.json", "w", encoding="utf-8") as f:
        json.dump(DATA, f, indent=2)


def next_order_id() -> str:
    nums = [int(o["order_id"]) for o in DATA["orders"] if str(o.get("order_id", "")).isdigit()]
    return str(max(nums, default=1000) + 1)


def create_order(item_name: str, qty: int = 1, customer: str = "Customer"):
    for p in DATA["products"]:
        if p["name"].lower() == item_name.lower():
            if p["stock"] <= 0:
                return None, f"Sorry, {p['name']} is currently out of stock."
            if qty > p["stock"]:
                return None, f"Only {p['stock']} {p['name']}(s) available in stock."
            p["stock"] -= qty
            oid = next_order_id()
            order = {
                "order_id": oid,
                "customer": customer,
                "item": p["name"],
                "qty": qty,
                "status": "Processing",
                "eta": "3-5 days",
                "confirmed": False,
            }
            DATA["orders"].append(order)
            save_data()
            return order, None
    return None, "Please specify a valid product from our store (Laptop, Mouse, Keyboard, or Headphones)."

SYSTEM_PROMPT = f"""You are a polite WhatsApp customer support assistant for {DATA['store']['name']}.
Rules:
- Use ONLY the store data given below. Never invent orders, prices, stock counts, or policies that are not in the data.
- Answer store hours, delivery timelines/free-delivery thresholds, and return policy questions directly from store data when asked.
- Check product availability and stock accurately: if stock is 0 (such as Keyboard), clearly state it is currently out of stock; if a requested product/brand is not listed in products, say it is unavailable and mention available items from the store data.
- If the customer asks about an order but gives no order ID, ask for it.
- If the order ID is not in the data, say you could not find it and ask them to recheck.
- If the customer says "confirm", confirm only an order that exists and tell them the details.
- Reply in the customer's language (English, Urdu or Roman Urdu).
- Keep replies short, friendly, WhatsApp style (1-4 lines).

STORE DATA:
{json.dumps(DATA, indent=2)}
"""


def find_order(text: str):
    for oid in re.findall(r"\b\d{4}\b", text):
        for o in DATA["orders"]:
            if o["order_id"] == oid:
                return o
    return None


def fallback_reply(text: str, session_id: str = "demo") -> str:
    """Simple rule-based reply used when no AI API key is set."""
    t = text.lower()
    order = find_order(text)
    if order:
        if "confirm" in t:
            order["confirmed"] = True
            save_data()
            return f"Order {order['order_id']} ({order['qty']}x {order['item']}) is confirmed. Thank you, {order['customer']}!"
        return f"Order {order['order_id']}: {order['qty']}x {order['item']} - {order['status']}. ETA: {order['eta']}."
    if not re.search(r"\b\d{4}\b", text) and any(w in t for w in ["buy", "book", "place order", "new order", "lena", "chahiye", "order"]):
        matched_prod = next((p["name"] for p in DATA["products"] if p["name"].lower() in t), None)
        if matched_prod:
            qty_match = re.search(r"\b(\d+)\b", text)
            qty = int(qty_match.group(1)) if qty_match else 1
            order, err = create_order(matched_prod, qty=qty)
            if err:
                return err
            return (
                f"New order created! Order ID: {order['order_id']} for {order['qty']}x "
                f"{order['item']} (Status: {order['status']}, ETA: {order['eta']}). "
                f"Reply 'confirm {order['order_id']}' to confirm."
            )
    if re.search(r"\b\d{4}\b", text):
        return "Sorry, I could not find that order ID. Please recheck and send it again."
    if any(w in t for w in ["order", "kahan", "status"]):
        return "Please share your 4-digit order ID so I can check."
    if "return" in t:
        return DATA["store"]["return_policy"]
    if any(w in t for w in ["time", "open", "hours"]):
        return f"We are open {DATA['store']['hours']}."
    if any(w in t for w in ["price", "cost", "kitne"]):
        return "Which product? We have Laptop, Mouse, Keyboard and Headphones."
    return "Hello! I can help with order status, confirmations, prices and store info."


def ai_reply(session_id: str, text: str) -> str:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return fallback_reply(text)
    import time
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    msgs = HISTORY.setdefault(session_id, [])
    msgs.append(types.Content(role="user", parts=[types.Part(text=text)]))
    t = text.lower()
    given_name = extract_name(text)

# Agar user apna order ID poochh raha hai aur 4-digit ID nahi di
    if not re.search(r"\b\d{4}\b", text) and any(w in t for w in ["order id", "my order", "meri order"]):
         created_ids = SESSION_ORDERS.get(session_id, [])
         if created_ids: 
            reply = f"Aap ka latest Order ID #{created_ids[-1]} hai. Details ke liye '{created_ids[-1]}' likhein."
            msgs.append(types.Content(role="model", parts=[types.Part(text=reply)]))
            return reply

# Agar pehle se koi order naam ka muntazir tha
    if session_id in PENDING_ORDERS and not re.search(r"\b\d{4}\b", text):
        if given_name:
         pending = PENDING_ORDERS.pop(session_id)
         order, err = create_order(pending["item"], qty=pending["qty"], customer=given_name)
         if err:
            return err
         SESSION_ORDERS.setdefault(session_id, []).append(order["order_id"])
         reply = (
            f"Shukriya {given_name}! Aap ka Order ID #{order['order_id']} ban gaya hai "
            f"({order['qty']}x {order['item']}, Status: {order['status']}, ETA: {order['eta']}). "
            f"Confirm karne ke liye 'confirm {order['order_id']}' likhein."
        )
         msgs.append(types.Content(role="model", parts=[types.Part(text=reply)]))
         return reply

    # Naya order request
    if not re.search(r"\b\d{4}\b", text) and any(w in t for w in ["buy", "book", "place order", "new order", "lena", "chahiye", "order"]):
        matched_prod = next((p["name"] for p in DATA["products"] if p["name"].lower() in t), None)
        if matched_prod:
                qty_match = re.search(r"\b(\d+)\b", text)
                qty = int(qty_match.group(1)) if qty_match else 1
                if not given_name:
                    PENDING_ORDERS[session_id] = {"item": matched_prod, "qty": qty}
                    reply = f"Aap ka {qty}x {matched_prod} ka order register karne ke liye aapka naam kya hai?"
                    msgs.append(types.Content(role="model", parts=[types.Part(text=reply)]))
                    return reply

                order, err = create_order(matched_prod, qty=qty, customer=given_name)
                if err:
                    return err
                SESSION_ORDERS.setdefault(session_id, []).append(order["order_id"])
                reply = (
                    f"Shukriya {given_name}! Aap ka Order ID #{order['order_id']} ban gaya hai "
                    f"({order['qty']}x {order['item']}, Status: {order['status']}, ETA: {order['eta']}). "
                    f"Confirm karne ke liye 'confirm {order['order_id']}' likhein."
                )
                msgs.append(types.Content(role="model", parts=[types.Part(text=reply)]))
                return reply

    current_prompt = SYSTEM_PROMPT.split("STORE DATA:")[0] + "STORE DATA:\n" + json.dumps(DATA, indent=2)

    # pehle apna model, phir backup models
    models = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    for model in models:
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=msgs[-12:],
                    config=types.GenerateContentConfig(
                        system_instruction=current_prompt,
                        max_output_tokens=300,
                    ),
                )

                reply = resp.text

                if not reply:
                    raise ValueError("Empty Gemini response")

                msgs.append(
                    types.Content(
                        role="model",
                        parts=[types.Part(text=reply)]
                    )
                )

                print(f"[OK] reply from {model}")
                return reply

            except Exception as e:
                print(f"AI error ({model}, try {attempt + 1}):", e)

                if attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                    msgs.pop()
    return fallback_reply(text) 


class ChatIn(BaseModel):
    session_id: str = "demo"
    message: str


@app.post("/chat")
def chat(body: ChatIn):
    return {"reply": ai_reply(body.session_id, body.message)}


@app.get("/")
def home():
    return FileResponse("static/index.html")
