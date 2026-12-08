"""Productions: Smart Kitchen Queue.
AI estimates prep time for every order, promises customers a ready time,
and re-orders the kitchen queue by urgency instead of first-come-first-served."""
import random
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

import database as db

WAITING = ["Received", "To be processed"]
ACTIVE = WAITING + ["Preparing", "Ready"]
STEPS = ["Received", "Preparing", "Ready", "Picked up"]
ICON = {"Received": "🧾", "Preparing": "👩‍🍳", "Ready": "✅", "Picked up": "🎉"}
TARGET_MIN = 10  # goal: every order ready within 10 minutes

# minutes to make one unit, matched by keyword in the item name (first match wins)
PREP_RULES = [
    ("boba", 4.0), ("smoothie", 4.0), ("affogato", 3.0), ("panini", 6.0), ("toast", 5.0),
    ("macchiato", 3.0), ("latte", 3.0), ("cappuccino", 3.0), ("cortado", 2.5), ("matcha", 3.0),
    ("chai", 3.0), ("espresso", 1.5), ("americano", 2.0), ("iced coffee", 1.0),
    ("regular coffee", 1.0), ("cold brew", 1.0), ("tea", 2.0), ("coffee", 1.5),
    ("donut", 0.5), ("cupcake", 0.5), ("brownie", 0.5), ("muffin", 0.5), ("cookie", 0.5),
    ("croissant", 1.0),
]
DEFAULT_PREP = 2.5
TEST_ITEMS = [("Latte", 4.75), ("Cappuccino", 4.25), ("Iced Coffee", 4.25), ("Boba Tea", 4.00),
              ("Americano", 3.25), ("Espresso", 3.00), ("Muffin", 4.50), ("Cookie", 2.50), ("Donut", 2.00)]


# =============== database helpers ===============
def orders_col():
    return db.get_db()["orders"]


def active_orders(now):
    since = now - timedelta(hours=12)  # ignore old test orders that were never finished
    return list(orders_col().find({"status": {"$in": ACTIVE}, "created_at": {"$gte": since}})
                .sort("created_at", 1))


def finished_orders(now, days=7):
    return list(orders_col().find({"status": "Picked up",
                                   "created_at": {"$gte": now - timedelta(days=days)}}))


def set_status(order, status, user):
    stamp = {"Preparing": "started", "Ready": "ready", "Picked up": "picked_up"}[status]
    orders_col().update_one({"_id": order["_id"]},
                            {"$set": {"status": status, f"{stamp}_at": datetime.now(),
                                      f"{stamp}_by": user["username"]}})


def get_stations():
    doc = db.get_db()["settings"].find_one({"name": "baristas_on_duty"})
    return int(doc["value"]) if doc else 2


def set_stations(n):
    db.get_db()["settings"].update_one({"name": "baristas_on_duty"},
                                       {"$set": {"value": int(n)}}, upsert=True)


# =============== AI: prep time, priority, ready-time plan ===============
def item_prep(name):
    n = name.lower()
    return next((m for k, m in PREP_RULES if k in n), DEFAULT_PREP)


def order_prep(order):
    """Longest item + half of everything else (a barista works on several items at once)."""
    units = []
    for i in order.get("items", []):
        units += [item_prep(i["item"])] * int(i.get("qty", 1))
    if not units:
        return DEFAULT_PREP
    longest = max(units)
    return round(longest + 0.5 * (sum(units) - longest), 1)


def minutes_since(t, now):
    return max(0.0, (now - t).total_seconds() / 60)


def priority(order, now):
    """Priority score (higher = make sooner) and the reasons behind it."""
    prep = order_prep(order)
    waited = minutes_since(order["created_at"], now)
    score, reasons = waited, [f"waiting {waited:.0f} min"]
    need_by = order.get("need_by")
    if need_by:
        slack = (need_by - now).total_seconds() / 60 - prep
        if slack <= 0:
            score += 40
            reasons.insert(0, f"🔥 needed by {fmt_time(need_by)}, behind schedule")
        elif slack <= 10:
            score += 25
            reasons.insert(0, f"⏰ needed by {fmt_time(need_by)}")
        else:
            score += 5
            reasons.append(f"needed by {fmt_time(need_by)}")
    if waited > prep + TARGET_MIN:
        score += 15
        reasons.insert(0, "⚠️ running late")
    if prep <= 1.5:
        score += 3
        reasons.append("quick item")
    return round(score, 1), reasons


def plan(orders, stations, now):
    """Simulate the baristas to estimate when each active order will be ready.
    Returns the waiting queue in AI order and {order_id: minutes until ready}."""
    preparing = [o for o in orders if o["status"] == "Preparing"]
    waiting = sorted([o for o in orders if o["status"] in WAITING],
                     key=lambda o: -priority(o, now)[0])
    eta, free = {}, []
    for o in preparing:
        left = max(0.5, order_prep(o) - minutes_since(o.get("started_at", o["created_at"]), now))
        eta[o["_id"]] = left
        free.append(left)
    free += [0.0] * max(0, stations - len(free))
    free.sort()
    for o in waiting:
        start = free.pop(0)
        done = start + order_prep(o)
        eta[o["_id"]] = done
        free.append(done)
        free.sort()
    for o in orders:
        if o["status"] == "Ready":
            eta[o["_id"]] = 0
    return waiting, eta


# =============== formatting ===============
def fmt_time(t):
    return t.strftime("%I:%M%p").lstrip("0").lower()


def order_no(order):
    return "#" + str(order["_id"])[-4:].upper()


def describe(order):
    parts = []
    for i in order.get("items", []):
        extra = [str(i[k]) for k in ("size", "flavor", "options") if i.get(k) and i.get(k) != "-"]
        parts.append(f"{i.get('qty', 1)}× {i['item']}" + (f" ({', '.join(extra)})" if extra else ""))
    return ", ".join(parts)


# =============== test data for demos ===============
def add_test_orders(n=8):
    rng = random.Random()
    now = datetime.now()
    names = ["test_aisha", "test_ben", "test_carlos", "test_dana", "test_eli", "test_fatima",
             "test_grace", "test_omar"]
    for k in range(n):
        picks = rng.sample(TEST_ITEMS, rng.choice([1, 1, 2, 3]))
        items = [{"item": name, "qty": 1, "price": p, "total": p} for name, p in picks]
        sub = round(sum(i["price"] for i in items), 2)
        tax = round(sub * 0.06, 2)
        created = now - timedelta(minutes=rng.randint(0, 14))
        doc = {"username": names[k % len(names)], "items": items,
               "pickup": rng.choice(["In store", "Drive-through", "Curbside"]),
               "subtotal": sub, "tax": tax, "total": round(sub + tax, 2),
               "status": "Received", "created_at": created}
        if k in (2, 5):  # two customers have a class to get to
            doc["need_by"] = now + timedelta(minutes=rng.randint(4, 9))
        orders_col().insert_one(doc)


def clear_test_orders():
    orders_col().delete_many({"username": {"$regex": "^test_"}})


# =============== customer view ===============
def customer_view(user):
    st.markdown("### 📦 Track my order")
    now = datetime.now()
    active = active_orders(now)
    waiting, eta = plan(active, get_stations(), now)
    mine = [o for o in active if o["username"] == user["username"]]
    if not mine:
        st.info("You have no orders in progress. Place one from Home → Purchase, then track it here.")
        return
    if st.button("🔄 Refresh"):
        st.rerun()

    for o in mine:
        status = "Received" if o["status"] in WAITING else o["status"]
        step = STEPS.index(status)
        with st.container(border=True):
            st.markdown(f"**Order {order_no(o)}** · {describe(o)} · {o.get('pickup', '')}")
            st.progress((step + 1) / len(STEPS), text=f"{ICON[status]} {status}")
            if status == "Ready":
                st.success("Your order is ready! Pick it up at the counter. ☕")
                continue
            mins = eta.get(o["_id"], order_prep(o))
            st.write(f"Estimated ready at **{fmt_time(now + timedelta(minutes=mins))}** "
                     f"(about {max(1, round(mins))} min)")
            if status != "Received":
                continue

            ahead = [w["_id"] for w in waiting].index(o["_id"])
            st.caption(f"{ahead} order(s) ahead of you. Our AI moves urgent orders up, so tell us "
                       f"if you're in a hurry.")
            c1, c2, c3 = st.columns([2, 1, 1])
            current = o.get("need_by")
            need = c1.time_input("Need it by (e.g. before class)?", value=current.time() if current else None,
                                 step=300, key=f"need_{o['_id']}")
            if c2.button("Save time", key=f"save_{o['_id']}") and need:
                need_by = datetime.combine(now.date(), need)
                if need_by <= now:
                    st.error("Please pick a time later today.")
                else:
                    orders_col().update_one({"_id": o["_id"]}, {"$set": {"need_by": need_by}})
                    st.rerun()
            if c3.button("Cancel order", key=f"cancel_{o['_id']}"):
                # only allowed if the kitchen hasn't started it yet
                res = orders_col().delete_one({"_id": o["_id"], "status": {"$in": WAITING}})
                if res.deleted_count:
                    st.toast("Order cancelled. You can place a new one from Home → Purchase.")
                    st.rerun()
                else:
                    st.error("Sorry, the kitchen already started this order.")


# =============== staff view ===============
def staff_view(user):
    now = datetime.now()
    c1, c2, c3, c4 = st.columns(4)
    current = get_stations()
    stations = c1.number_input("Baristas on duty", 1, 6, current)
    if stations != current:
        set_stations(stations)
    if c2.button("🔄 Refresh", width="stretch"):
        st.rerun()
    if c3.button("➕ Simulate a rush", width="stretch", help="Adds 8 test orders"):
        add_test_orders()
        st.rerun()
    if c4.button("🧹 Clear test orders", width="stretch"):
        clear_test_orders()
        st.rerun()

    active = active_orders(now)
    waiting, eta = plan(active, stations, now)
    preparing = [o for o in active if o["status"] == "Preparing"]
    ready = [o for o in active if o["status"] == "Ready"]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("In queue", len(waiting))
    k2.metric("Preparing", len(preparing))
    k3.metric("Ready for pickup", len(ready))
    k4.metric("Queue clears in", f"{max(eta.values(), default=0):.0f} min")

    t1, t2, t3 = st.tabs(["Kitchen", "Service", "Performance"])

    # ---------------- Kitchen ----------------
    with t1:
        st.markdown("**👩‍🍳 Now preparing**")
        if not preparing:
            st.caption("Nothing in progress.")
        for o in preparing:
            with st.container(border=True):
                a, b = st.columns([4, 1])
                started = o.get("started_at", o["created_at"])
                a.markdown(f"**{order_no(o)}** · {o['username']} · {describe(o)}")
                a.caption(f"Started {minutes_since(started, now):.0f} min ago by {o.get('started_by', '-')} · "
                          f"about {eta[o['_id']]:.0f} min left")
                if b.button("✅ Ready", key=f"ready_{o['_id']}", width="stretch"):
                    set_status(o, "Ready", user)
                    st.rerun()

        st.markdown("**🧾 Queue** (AI priority order, not first-come-first-served)")
        if not waiting:
            st.caption("Queue is empty. Try **Simulate a rush**.")
        for pos, o in enumerate(waiting, 1):
            score, reasons = priority(o, now)
            urgent = reasons[0].startswith(("🔥", "⏰", "⚠️"))
            with st.container(border=True):
                a, b = st.columns([4, 1])
                a.markdown(f"{'🔴' if urgent else '⚪'} **{pos}. {order_no(o)}** · {o['username']} · "
                           f"{describe(o)}")
                a.caption(f"Prep ~{order_prep(o):.1f} min · ready ~{fmt_time(now + timedelta(minutes=eta[o['_id']]))}"
                          f" · {'; '.join(reasons)}")
                if b.button("▶ Start", key=f"start_{o['_id']}", width="stretch"):
                    set_status(o, "Preparing", user)
                    st.rerun()

        st.caption("Questions answered: customers can cancel and re-order until the kitchen starts · "
                   "every customer sees an expected ready time · urgent and late orders move up automatically.")

    # ---------------- Service ----------------
    with t2:
        st.markdown("**✅ Ready for pickup**")
        if not ready:
            st.caption("No orders waiting at the counter.")
        for o in ready:
            waiting_at_counter = minutes_since(o.get("ready_at", now), now)
            with st.container(border=True):
                a, b = st.columns([4, 1])
                a.markdown(f"**{order_no(o)}** · {o['username']} · {describe(o)} · {o.get('pickup', '')}")
                msg = f"Ready {waiting_at_counter:.0f} min ago"
                if waiting_at_counter >= 5:
                    msg += " · ⚠️ getting cold, call the customer"
                a.caption(msg)
                if b.button("🎉 Picked up", key=f"pick_{o['_id']}", width="stretch"):
                    set_status(o, "Picked up", user)
                    st.rerun()

    # ---------------- Performance ----------------
    with t3:
        done = [o for o in finished_orders(now) if o.get("started_at") and o.get("ready_at")]
        if not done:
            st.info("No completed orders in the last 7 days yet. Start, finish, and hand out a few "
                    "orders to see performance stats.")
        else:
            rows = []
            for o in done:
                rows.append({
                    "order": order_no(o),
                    "total_wait": minutes_since(o["created_at"], o["ready_at"]),
                    "queue_wait": minutes_since(o["created_at"], o["started_at"]),
                    "actual_prep": minutes_since(o["started_at"], o["ready_at"]),
                    "estimated_prep": order_prep(o),
                    "made_by": o.get("ready_by", o.get("started_by", "-")),
                })
            df = pd.DataFrame(rows)
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Orders completed", len(df))
            k2.metric("Avg wait (order → ready)", f"{df.total_wait.mean():.1f} min")
            k3.metric(f"Ready within {TARGET_MIN} min", f"{(df.total_wait <= TARGET_MIN).mean():.0%}")
            k4.metric("AI estimate error", f"±{(df.actual_prep - df.estimated_prep).abs().mean():.1f} min",
                      help="Average difference between estimated and actual prep time")

            st.markdown("**Staff performance**")
            staff = df.groupby("made_by").agg(orders=("order", "count"),
                                              avg_prep_min=("actual_prep", "mean"),
                                              avg_wait_min=("total_wait", "mean")).round(1)
            st.dataframe(staff, width="stretch")
            st.caption("Connects each order to the employee who made it, so managers can spot who needs "
                       "help during rushes and who deserves recognition.")


# =============== entry point ===============
def render(user, is_staff):
    st.subheader("🍳 Smart Kitchen Queue")
    st.write("Most coffee shops make orders first-come-first-served and can't tell customers when their "
             "drink will be ready. Fairlane's AI **estimates prep time for every order**, gives each "
             "customer a **promised ready time**, and **re-orders the kitchen queue** so urgent or late "
             "orders go first. Staff move orders from Kitchen → Service, and every step is timed to "
             "measure performance.")
    if is_staff:
        staff_view(user)
    else:
        customer_view(user)