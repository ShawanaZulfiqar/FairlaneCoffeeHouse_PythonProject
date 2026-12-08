"""Menu (with estimated ingredient costs) and simulated order history shared by the AI features."""
import random
from datetime import datetime, timedelta

import streamlit as st

# name: (category, price, estimated cost per unit)
MENU = {
    "Espresso": ("Coffee", 2.75, 0.55),
    "Americano": ("Coffee", 3.25, 0.60),
    "Caffè Latte": ("Coffee", 4.25, 1.20),
    "Cappuccino": ("Coffee", 4.25, 1.10),
    "Caramel Macchiato": ("Coffee", 4.95, 1.55),
    "Cold Brew": ("Cold Drinks", 4.45, 0.75),
    "Iced Matcha Latte": ("Cold Drinks", 4.95, 1.80),
    "Chai Tea Latte": ("Tea", 4.45, 1.25),
    "Butter Croissant": ("Bakery", 3.25, 1.40),
    "Blueberry Muffin": ("Bakery", 3.45, 1.10),
    "Avocado Toast": ("Food", 6.95, 3.60),
}

DRINK_WEIGHTS = {"Caffè Latte": 10, "Cold Brew": 9, "Cappuccino": 6, "Americano": 7,
                 "Caramel Macchiato": 3, "Chai Tea Latte": 4, "Iced Matcha Latte": 2, "Espresso": 1}
# which food customers tend to pair with each drink (drives "frequently bought together")
PAIRINGS = {"Caffè Latte": "Butter Croissant", "Cappuccino": "Blueberry Muffin",
            "Cold Brew": "Avocado Toast", "Chai Tea Latte": "Blueberry Muffin",
            "Americano": "Butter Croissant"}
FOODS = ["Butter Croissant", "Blueberry Muffin", "Avocado Toast"]

NAMES = ["aisha", "ben", "carlos", "dana", "eli", "fatima", "grace", "hassan", "ivy", "jamal",
         "kim", "leo", "maya", "noah", "omar", "priya", "quinn", "rosa", "sam", "tariq",
         "uma", "victor", "wen", "xavier", "yara", "zane", "amir", "bella", "chen", "diego",
         "emma", "farah", "gabe", "hana", "isaac", "jade", "kofi", "lina", "mo", "nadia"]


@st.cache_data
def demo_orders(seed=7, n_customers=200):
    """~120 days of simulated orders for 200 customers, each with their own visit rhythm."""
    rng = random.Random(seed)
    now = datetime.now()
    drinks, weights = list(DRINK_WEIGHTS), list(DRINK_WEIGHTS.values())
    orders = []
    for n in range(n_customers):
        name = NAMES[n % len(NAMES)] + (str(n // len(NAMES)) if n >= len(NAMES) else "")
        gap = rng.choice([2, 3, 5, 7, 7, 10, 14])
        stopped = rng.choice([0, 0, 0, 2, 5, 15, 30, 60])  # days since they stopped coming
        fav = rng.choices(drinks, weights)[0]
        day = now - timedelta(days=rng.randint(60, 120))
        while day < now - timedelta(days=stopped):
            drink = fav if rng.random() < 0.7 else rng.choices(drinks, weights)[0]
            items = [{"item": drink, "qty": 1, "price": MENU[drink][1]}]
            if rng.random() < 0.45:  # adds food
                food = PAIRINGS.get(drink) if rng.random() < 0.65 else rng.choice(FOODS)
                food = food or rng.choice(FOODS)
                items.append({"item": food, "qty": 1, "price": MENU[food][1]})
            total = round(sum(i["price"] * i["qty"] for i in items) * 1.06, 2)
            ts = day.replace(hour=rng.choice([7, 8, 8, 9, 10, 12, 13, 15, 17]), minute=rng.randint(0, 59))
            orders.append({"username": f"demo_{name}", "created_at": ts, "total": total, "items": items})
            day += timedelta(days=max(1, rng.gauss(gap, gap / 3)))
    return orders