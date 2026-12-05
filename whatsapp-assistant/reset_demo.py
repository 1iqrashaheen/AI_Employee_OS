"""Demo reset: orders.json ko saaf halat mein wapas karta hai.
Chalane ka tareeqa:  python reset_demo.py
- Sab orders hat jate hain
- Stock asli numbers par wapas aa jata hai
- Agla naya order 1001 se shuru hoga
"""
import json

# Asli (starting) stock. Apna stock badalna ho to yahan badlein.
BASE_STOCK = {
    "Budget Laptop": 10,
    "Standard Laptop": 12,
    "Pro Laptop": 6,
    "Budget Mobile": 20,
    "Midrange Mobile": 15,
    "Flagship Mobile": 8,
    "Wired Mouse": 80,
    "Wireless Mouse": 40,
    "Gaming Mouse": 22,
    "Wired Keyboard": 18,
    "Mechanical Keyboard": 50,
    "Wireless Keyboard": 14,
    "Headphones": 25,
}
KEEP_UP_TO = 1000  # 1000 matlab koi order nahi bachta, agla order 1001

with open("orders.json", encoding="utf-8") as f:
    data = json.load(f)

for p in data["products"]:
    if p["name"] in BASE_STOCK:
        p["stock"] = BASE_STOCK[p["name"]]

before = len(data["orders"])
data["orders"] = [
    o for o in data["orders"]
    if str(o["order_id"]).isdigit() and int(o["order_id"]) <= KEEP_UP_TO
]

with open("orders.json", "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)

print(f"Reset done. Orders: {before} -> {len(data['orders'])}. Next order ID: {KEEP_UP_TO + 1}")
