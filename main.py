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
HISTORY: dict[str, list] = {}  # session_id -> chat history
SESSION_ORDERS: dict[str, list[str]] = {}  # session_id -> order ids banaye gaye

DEFAULT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


# ---------------------------------------------------------------- data helpers
BASE_STOCK = {
    "Budget Laptop": 10, "Standard Laptop": 12, "Pro Laptop": 6,
    "Budget Mobile": 20, "Midrange Mobile": 15, "Flagship Mobile": 8,
    "Wired Mouse": 80, "Wireless Mouse": 40, "Gaming Mouse": 22,
    "Wired Keyboard": 18, "Mechanical Keyboard": 50, "Wireless Keyboard": 14,
    "Headphones": 25,
}


def reset_demo_data():
    """Sab orders hatao, stock asli par lao. Agla order 1001 se shuru hoga."""
    reload_data()
    for p in DATA["products"]:
        if p["name"] in BASE_STOCK:
            p["stock"] = BASE_STOCK[p["name"]]
    DATA["orders"] = []
    save_data()
    HISTORY.clear()
    SESSION_ORDERS.clear()


def reload_data():
    """orders.json dobara padho taake file mein kiye gaye badlav foran nazar aayen."""
    try:
        fresh = json.load(open("orders.json", encoding="utf-8"))
        DATA.clear()
        DATA.update(fresh)
    except Exception as e:
        print("orders.json read error (purana data use ho raha hai):", e)


def save_data():
    with open("orders.json", "w", encoding="utf-8") as f:
        json.dump(DATA, f, indent=2)


def next_order_id() -> str:
    nums = [int(o["order_id"]) for o in DATA["orders"] if str(o.get("order_id", "")).isdigit()]
    return str(max(nums, default=1000) + 1)


def find_order_by_id(order_id: str):
    order_id = str(order_id).strip().lstrip("#")
    return next((o for o in DATA["orders"] if o["order_id"] == order_id), None)


def find_order(text: str):
    for oid in re.findall(r"\b\d{4}\b", text):
        o = find_order_by_id(oid)
        if o:
            return o
    return None


def find_product(name: str):
    n = name.lower()
    return next((p for p in DATA["products"] if p["name"].lower() in n or n in p["name"].lower()), None)


def build_prompt() -> str:
    # Sirf store info aur products; orders AI ko tools se milte hain (dusre customers ka data leak nahi hota)
    info = {"store": DATA["store"], "products": DATA["products"]}
    return f"""You are a polite WhatsApp customer support assistant for {DATA['store']['name']}.

STRICT RULES:
- Use ONLY the store data below and the results of your tools. Never invent orders, products, prices, stock or policies.
- NEVER say an order is placed/noted/created unless the place_order tool returned an order_id. Always tell the customer that order ID.
- To place a new order you need ALL of: product, quantity (default 1), customer's name and full delivery address. Ask for whatever is missing, one or two things at a time.
- BEFORE calling place_order, send a short summary (product, qty, total price, name, address) and ask "Kya main order confirm kar doon?". Call place_order with customer_confirmed=true ONLY after the customer clearly says yes. Never guess the address.
- If a product is not in the product list or has stock 0, say clearly it is unavailable and suggest available products. Do not call place_order for it.
- For order status/details, use get_order_details (customer gives a 4-digit ID) or get_my_latest_order (customer says "my order" without an ID).
- To confirm an order, use confirm_order. If it fails, explain why.
- If the customer wants to CHANGE an existing order (e.g. different quantity), use update_order with the existing order ID. NEVER create a new order for a change.
- To cancel an order, use cancel_order.
- Never place a second order unless the customer clearly asks for an additional/new order.
- You work FOR the store. Never thank the customer as if you were the customer; say "Thank you for shopping with us".
- Do not show exact stock numbers in lists. Just list available products with price, and mark stock 0 items as "(out of stock)". Give the exact number only if the customer asks how many are available.
- Plain text only: do not use markdown (no ** or # symbols).
- FORMAT: normal chat answers stay as short sentences. But whenever you list products, prices, stock, order details or order summaries, put EACH item on its own new line starting with "- ". Write a one-line intro first, then the list, then one short closing question. Example:
Humare paas yeh Mouse hain:
- Wired Mouse: Rs. 1,500
- Wireless Mouse: Rs. 2,400
- Gaming Mouse: Rs. 3,800
Aap kaun sa lena chahenge?
- When listing the whole catalog, group by category: a category name line, then its items each on a new line, with a blank line between categories. Mention out-of-stock items on their own line marked "(out of stock)".
- For order details or summaries use one line each: Order ID, Item, Quantity, Total, Status, ETA, Address.
- If an order ID is not found, say so and ask them to recheck.
- Answer store hours, delivery and return policy from the store data.
- Reply in the customer's language (English, Urdu or Roman Urdu). Keep replies friendly and to the point.

STORE DATA:
{json.dumps(info, indent=2)}
"""


# ---------------------------------------------------------------- tools for AI
def make_tools(session_id: str):
    def place_order(item: str, qty: int, customer_name: str, delivery_address: str, customer_confirmed: bool) -> dict:
        """Create a new order. Needs product, quantity, customer name and delivery address.
        customer_confirmed must be true only if the customer said yes to the order summary."""
        if not customer_name or not customer_name.strip():
            return {"error": "customer name is required, ask the customer"}
        if not delivery_address or len(delivery_address.strip()) < 8:
            return {"error": "full delivery address is required, ask the customer"}
        if not customer_confirmed:
            return {"error": "first show the order summary and ask the customer to confirm; call again only after they say yes"}
        qty = int(qty) if qty else 1
        if qty < 1:
            return {"error": "quantity must be at least 1"}
        p = find_product(item)
        if not p:
            return {"error": f"'{item}' is not sold here. Available: " + ", ".join(x["name"] for x in DATA["products"])}
        if p["stock"] <= 0:
            return {"error": f"{p['name']} is out of stock"}
        if qty > p["stock"]:
            return {"error": f"Only {p['stock']} {p['name']} in stock"}
        p["stock"] -= qty
        order = {
            "order_id": next_order_id(),
            "customer": customer_name.strip().title(),
            "address": delivery_address.strip(),
            "item": p["name"],
            "qty": qty,
            "status": "Processing",
            "eta": "3-5 days",
            "confirmed": True,
        }
        DATA["orders"].append(order)
        SESSION_ORDERS.setdefault(session_id, []).append(order["order_id"])
        save_data()
        return {"success": True, **order, "total_price": p["price"] * qty}

    def get_order_details(order_id: str) -> dict:
        """Get status/details of an order by its 4-digit order ID."""
        o = find_order_by_id(order_id)
        return o if o else {"error": f"order {order_id} not found"}

    def get_my_latest_order() -> dict:
        """Get the most recent order created in this chat (when customer says 'my order' without an ID)."""
        ids = SESSION_ORDERS.get(session_id, [])
        if not ids:
            return {"error": "no order has been placed in this chat yet"}
        return find_order_by_id(ids[-1])

    def confirm_order(order_id: str) -> dict:
        """Confirm an existing order by ID."""
        o = find_order_by_id(order_id)
        if not o:
            return {"error": f"order {order_id} not found"}
        if o["status"] == "Delivered":
            return {"error": "order is already delivered, cannot be confirmed"}
        if o["confirmed"]:
            return {"error": "order is already confirmed"}
        o["confirmed"] = True
        save_data()
        return {"success": True, **o}

    def update_order(order_id: str, new_qty: int) -> dict:
        """Change the quantity of an existing order (only if not shipped, delivered or cancelled)."""
        o = find_order_by_id(order_id)
        if not o:
            return {"error": f"order {order_id} not found"}
        if o["status"] != "Processing":
            return {"error": f"order is {o['status']}, so it cannot be changed"}
        new_qty = int(new_qty)
        if new_qty < 1:
            return {"error": "quantity must be at least 1"}
        p = find_product(o["item"])
        diff = new_qty - o["qty"]
        if p:
            if diff > p["stock"]:
                return {"error": f"Only {p['stock']} more {p['name']} available"}
            p["stock"] -= diff
        o["qty"] = new_qty
        save_data()
        return {"success": True, **o, "total_price": (p["price"] * new_qty) if p else None}

    def cancel_order(order_id: str) -> dict:
        """Cancel an existing order (only if not shipped or delivered). Stock is returned."""
        o = find_order_by_id(order_id)
        if not o:
            return {"error": f"order {order_id} not found"}
        if o["status"] != "Processing":
            return {"error": f"order is {o['status']}, so it cannot be cancelled"}
        p = find_product(o["item"])
        if p:
            p["stock"] += o["qty"]
        o["status"] = "Cancelled"
        o["eta"] = "-"
        save_data()
        return {"success": True, **o}

    return [place_order, get_order_details, get_my_latest_order, confirm_order, update_order, cancel_order]


# ---------------------------------------------------------------- fallback (no AI)
def fallback_reply(text: str, session_id: str = "demo") -> str:
    t = text.lower()
    order = find_order(text)
    if order:
        if "confirm" in t:
            if order["status"] == "Delivered":
                return f"Order {order['order_id']} is already delivered."
            if order["confirmed"]:
                return f"Order {order['order_id']} is already confirmed."
            order["confirmed"] = True
            save_data()
            return f"Order {order['order_id']} ({order['qty']}x {order['item']}) is confirmed. Thank you, {order['customer']}!"
        return f"Order {order['order_id']}: {order['qty']}x {order['item']} - {order['status']}. ETA: {order['eta']}."
    if re.search(r"\b\d{4}\b", text):
        return "Sorry, I could not find that order ID. Please recheck and send it again."
    if any(w in t for w in ["my order", "order details", "order id"]):
        ids = SESSION_ORDERS.get(session_id, [])
        if ids:
            return f"Your latest order ID is {ids[-1]}."
        return "Please share your 4-digit order ID so I can check."
    if any(w in t for w in ["order", "kahan", "status"]):
        return "Please share your 4-digit order ID so I can check."
    if "return" in t:
        return DATA["store"]["return_policy"]
    if any(w in t for w in ["time", "open", "hours"]):
        return f"We are open {DATA['store']['hours']}."
    if any(w in t for w in ["price", "cost", "kitne"]):
        return "Which product? We have " + ", ".join(p["name"] for p in DATA["products"]) + "."
    return "Hello! I can help with order status, confirmations, prices and store info."


# ---------------------------------------------------------------- AI reply
def ai_reply(session_id: str, text: str) -> str:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return fallback_reply(text, session_id)
    import time
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    history = HISTORY.setdefault(session_id, [])
    user_msg = types.Content(role="user", parts=[types.Part(text=text)])
    contents = history[-12:] + [user_msg]
    models = [m for m in [os.getenv("GEMINI_MODEL"), *DEFAULT_MODELS] if m]

    for model in models:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=build_prompt(),
                        tools=make_tools(session_id),
                        max_output_tokens=800,
                    ),
                )
                reply = (resp.text or "").strip()
                if not reply:
                    raise ValueError("Empty response")
                history.append(user_msg)
                history.append(types.Content(role="model", parts=[types.Part(text=reply)]))
                print(f"[OK] reply from {model}")
                return reply
            except Exception as e:
                print(f"AI error ({model}, try {attempt + 1}):", e)
                if "404" in str(e):
                    break  # model hi nahi mila, retry ka faida nahi
                time.sleep(1.5)
    return fallback_reply(text, session_id)


class ChatIn(BaseModel):
    session_id: str = "demo"
    message: str


@app.post("/chat")
def chat(body: ChatIn):
    reload_data()
    return {"reply": ai_reply(body.session_id, body.message)}


@app.post("/reset")
def reset():
    reset_demo_data()
    return {"ok": True, "next_order_id": next_order_id()}


@app.get("/")
def home():
    return FileResponse("static/index.html")
