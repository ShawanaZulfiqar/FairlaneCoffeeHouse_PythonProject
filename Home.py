from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

import database as db

st.set_page_config(page_title="Fairlane Coffee House", page_icon="☕", layout="wide")
st.set_page_config(page_title="Fairlane Coffee House", page_icon="assets/logo_icon.png", layout="wide")
TZ = ZoneInfo("America/Detroit")

# ---------------- business data ----------------
HOURS = {
    0: ("Monday", time(7, 0), time(19, 0)),
    1: ("Tuesday", time(7, 0), time(19, 0)),
    2: ("Wednesday", time(7, 0), time(17, 0)),
    3: ("Thursday", time(7, 0), time(19, 0)),
    4: ("Friday", time(7, 0), time(22, 0)),
    5: ("Saturday", time(10, 0), time(22, 0)),
    6: ("Sunday", time(10, 0), time(22, 0)),
}

MENU = [  # name, category, price (small), description
    ("Espresso", "Coffee", 2.75, "Double shot of our house blend"),
    ("Americano", "Coffee", 3.25, "Espresso topped with hot water"),
    ("Caffè Latte", "Coffee", 4.25, "Espresso with steamed milk"),
    ("Cappuccino", "Coffee", 4.25, "Espresso, steamed milk, and foam"),
    ("Caramel Macchiato", "Coffee", 4.95, "Vanilla, milk, espresso, caramel"),
    ("Cold Brew", "Cold Drinks", 4.45, "Slow-steeped 18 hours"),
    ("Iced Matcha Latte", "Cold Drinks", 4.95, "Matcha over milk and ice"),
    ("Chai Tea Latte", "Tea", 4.45, "Spiced black tea with steamed milk"),
    ("Butter Croissant", "Bakery", 3.25, "Baked fresh every morning"),
    ("Blueberry Muffin", "Bakery", 3.45, "Made with Michigan blueberries"),
    ("Avocado Toast", "Food", 6.95, "Sourdough, avocado, chili flakes"),
]
SIZES = {"Small (12 oz)": 0.00, "Medium (16 oz)": 0.60, "Large (20 oz)": 1.10}
MILKS = {"Whole": 0.0, "Oat": 0.70, "Almond": 0.70}
DRINKS = {"Coffee", "Cold Drinks", "Tea"}
TAX_RATE = 0.06


def fmt(t):
    return t.strftime("%I:%M%p").lower()


user = st.session_state.get("user")

# ---------------- header ----------------
st.title("Business Operations")
st.write("What major business operations should Fairlane Coffee House have? It's crucial that "
         "the development of the app aligns closely with these operational needs.")
st.write("Here presents a sample app")

# ---------------- account box ----------------
with st.container(border=True):
    c1, c2 = st.columns(2)
    with c1:
        st.write("You need a valid account to access the course features.")
        has_account = st.checkbox("Yes, I have a valid account")
    with c2:
        st.write("To best use our service, we suggest you to register at the **Your Profile** page.")
        st.page_link("pages/Signup.py", label="Go to the **Your Profile** page")
    if has_account and not user:
        st.warning("Please log in on the Signup page first.")
    elif user:
        st.success(f"Welcome back, {user['first_name']}!")

# ---------------- tab buttons ----------------
TABS = ["About Us", "Business Hours", "Menu", "Purchase", "Contact Us"]
if "tab" not in st.session_state:
    st.session_state.tab = "Business Hours"

with st.container(border=True):
    cols = st.columns(len(TABS))
    for col, name in zip(cols, TABS):
        btn_type = "primary" if st.session_state.tab == name else "secondary"
        if col.button(name, type=btn_type, width="stretch"):
            st.session_state.tab = name
            st.rerun()

    tab = st.session_state.tab
    now = datetime.now(TZ)

    # ---- About Us ----
    if tab == "About Us":
        st.subheader("About Fairlane Coffee House")
        st.write("An app-first coffee house near the University of Michigan-Dearborn campus.")
        st.markdown(
            "- **Personalized:** the app recommends drinks based on your preferences\n"
            "- **Adaptive:** the menu evolves with customer feedback\n"
            "- **Community:** online reviews plus in-person campus events\n"
            "- **Sustainable:** order-ahead cuts waste; bring your own cup and save $0.25"
        )

    # ---- Business Hours ----
    elif tab == "Business Hours":
        day, open_t, close_t = HOURS[now.weekday()]
        is_open = open_t <= now.time() < close_t
        status = ":blue[**Open**]" if is_open else ":red[**Closed**]"
        st.write(f"Today is {now.strftime('%B %d, %Y')}, {day}. "
                 f"Our business hours are: {fmt(open_t)} - {fmt(close_t)}")
        st.write(f"The time is: {now.strftime('%I:%M%p')}. We are {status}")
        st.write("Our business hours are listed below:")
        with st.container(border=True):
            for d, o, c in HOURS.values():
                st.markdown(f"- {d}: {fmt(o)} - {fmt(c)}")

    # ---- Menu ----
    elif tab == "Menu":
        st.subheader("Our Menu")
        df = pd.DataFrame(MENU, columns=["Item", "Category", "Price", "Description"])
        cat = st.radio("Category", ["All"] + sorted(df.Category.unique()), horizontal=True)
        if cat != "All":
            df = df[df.Category == cat]
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"Price": st.column_config.NumberColumn(format="$%.2f")})
        st.caption("Medium +$0.60 · Large +$1.10 · Oat/Almond milk +$0.70")

    # ---- Purchase ----
    elif tab == "Purchase":
        if not user:
            st.warning("You need a valid account to place an order. Log in on the Signup page.")
        else:
            st.subheader("Place an Order")
            if "cart" not in st.session_state:
                st.session_state.cart = []
            items = {m[0]: m for m in MENU}

            with st.form("add_item", clear_on_submit=True):
                name = st.selectbox("Item", list(items))
                a, b, c = st.columns(3)
                size = a.selectbox("Size (drinks only)", list(SIZES))
                milk = b.selectbox("Milk (drinks only)", list(MILKS))
                qty = c.number_input("Quantity", 1, 20, 1)
                if st.form_submit_button("Add to cart"):
                    _, category, base, _ = items[name]
                    is_drink = category in DRINKS
                    unit = base + (SIZES[size] + MILKS[milk] if is_drink else 0)
                    st.session_state.cart.append({
                        "item": name,
                        "options": f"{size}, {milk}" if is_drink else "-",
                        "qty": int(qty),
                        "price": round(unit, 2),
                        "total": round(unit * qty, 2),
                    })
                    st.rerun()

            cart = st.session_state.cart
            if cart:
                st.dataframe(pd.DataFrame(cart), hide_index=True, width="stretch")
                subtotal = round(sum(i["total"] for i in cart), 2)
                tax = round(subtotal * TAX_RATE, 2)
                total = round(subtotal + tax, 2)
                st.write(f"Subtotal **${subtotal:.2f}** · Tax **${tax:.2f}** · Total **${total:.2f}**")
                pickup = st.radio("Pickup", ["In store", "Drive-through", "Curbside"], horizontal=True)
                b1, b2 = st.columns(2)
                if b1.button("Place order", type="primary", width="stretch"):
                    db.insert_order(user["username"], cart, pickup, subtotal, tax, total)
                    st.session_state.cart = []
                    st.toast("Order placed! ☕")
                    st.rerun()
                if b2.button("Clear cart", width="stretch"):
                    st.session_state.cart = []
                    st.rerun()
            else:
                st.caption("Your cart is empty.")

            past = db.get_orders(user["username"])
            if past:
                with st.expander(f"Your order history ({len(past)})"):
                    for o in past:
                        names = ", ".join(f"{i['qty']}× {i['item']}" for i in o["items"])
                        st.write(f"**{o['created_at']:%b %d, %I:%M%p}** — {names} — ${o['total']:.2f}")

    # ---- Contact Us ----
    elif tab == "Contact Us":
        st.subheader("Contact Us")
        st.write("📍 Dearborn, MI · ✉️ hello@fairlanecoffee.example · ☎️ (313) 555-0142")
        if not user:
            st.warning("You need a valid account to send a message.")
        else:
            with st.form("contact", clear_on_submit=True):
                topic = st.selectbox("Topic", ["General feedback", "Menu suggestion", "Order issue"])
                rating = st.slider("How was your experience?", 1, 5, 5)
                message = st.text_area("Message")
                if st.form_submit_button("Send"):
                    if message.strip():
                        db.insert_comment(user["username"], topic, rating, message.strip())
                        st.success("Thanks! Your message was received.")
                    else:
                        st.error("Please write a message.")
