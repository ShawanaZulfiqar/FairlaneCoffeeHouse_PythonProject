"""Marketing: Loyalty & Win-back AI."""
import math
import secrets as pysecrets
from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

import database as db
from demo_data import demo_orders

TIERS = [("Bronze", 0), ("Silver", 50), ("Gold", 150), ("Platinum", 300)]  # points needed
SEGMENT_COLORS = {"Champion": "#2e7d32", "Loyal": "#66bb6a", "New": "#42a5f5",
                  "Occasional": "#bdbdbd", "At Risk": "#fb8c00", "Lost": "#e53935"}


# =============== AI model: customer profiles + churn risk ===============
def build_profiles(orders):
    """One row per customer: recency, frequency, spend, usual visit gap, churn risk, segment."""
    if not orders:
        return pd.DataFrame()
    now = datetime.now()
    rows = []
    df = pd.DataFrame(orders)
    for username, g in df.groupby("username"):
        dates = sorted(pd.to_datetime(g["created_at"]))
        recency = (now - dates[-1]).days
        freq = len(dates)
        spend = float(g["total"].sum())
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        usual_gap = max(1.0, sum(gaps) / len(gaps)) if gaps else 7.0
        # churn risk: how far past their OWN normal visit rhythm they are
        overdue = max(0, recency - usual_gap)
        risk = round(100 * (1 - math.exp(-overdue / (usual_gap * 1.5))))
        items = [i["item"] for its in g["items"] for i in its]
        favorite = max(set(items), key=items.count) if items else "Caffè Latte"

        if freq == 1 and recency <= 14:
            seg = "New"
        elif recency > 45:
            seg = "Lost"
        elif risk >= 50 and freq >= 3:
            seg = "At Risk"
        elif recency <= 10 and freq >= 8:
            seg = "Champion"
        elif recency <= 14 and freq >= 4:
            seg = "Loyal"
        else:
            seg = "Occasional"

        rows.append({"customer": username, "segment": seg, "churn_risk": risk,
                     "days_since_visit": recency, "visits": freq, "total_spend": round(spend, 2),
                     "usual_gap_days": round(usual_gap, 1), "favorite": favorite,
                     "value_at_risk": round(spend / max(1, (now - dates[0]).days) * 30 * risk / 100, 2),
                     "next_visit": (dates[-1] + timedelta(days=usual_gap)).date()})
    return pd.DataFrame(rows).sort_values("value_at_risk", ascending=False)


# =============== AI offer writer ===============
def write_offer(row):
    name = row["customer"].replace("demo_", "").title()
    fav, seg = row["favorite"], row["segment"]
    discount = {"Lost": 50, "At Risk": 30, "Occasional": 20, "New": 15}.get(seg, 0)
    try:
        key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        key = None
    if key:
        try:
            from openai import OpenAI
            offer_text = f"{discount}% off their favorite" if discount else "double loyalty points this week"
            prompt = (f"Write a warm 2-sentence personalized offer from Fairlane Coffee House to "
                      f"{name}. Segment: {seg}. Favorite drink: {fav}. Visits: {row['visits']}. "
                      f"Days since last visit: {row['days_since_visit']}. Offer: {offer_text}.")
            resp = OpenAI(api_key=key).chat.completions.create(
                model="gpt-4o-mini", temperature=0.8,
                messages=[{"role": "user", "content": prompt}])
            return resp.choices[0].message.content.strip(), discount
        except Exception:
            pass
    templates = {
        "Lost": f"We miss you, {name}! ☕ It's been a while, so your next {fav} is 50% off. Come say hi this week!",
        "At Risk": f"Hey {name}, your {fav} misses you! Enjoy 30% off on your next visit, on us.",
        "Occasional": f"{name}, treat yourself: 20% off a {fav} next time you stop by Fairlane.",
        "New": f"Welcome to Fairlane, {name}! Come back for a second visit and get 15% off a {fav}.",
    }
    msg = templates.get(seg, f"Thank you for being a {seg} member, {name}! Enjoy double points on "
                             f"every {fav} this week. 💛")
    return msg, discount


def tier_for(points):
    current = [t for t in TIERS if points >= t[1]][-1]
    nxt = next((t for t in TIERS if t[1] > points), None)
    return current, nxt


def new_code():
    return f"FAIR-{pysecrets.token_hex(3).upper()}"


# =============== UI ===============
def render(user, is_staff):
    st.subheader("💛 Loyalty & Win-back AI")
    st.write("Most coffee shops only notice a regular is gone after they've lost them. Fairlane's AI "
             "learns each customer's **own visit rhythm**: a daily visitor missing for 5 days is a "
             "warning sign, while a weekly visitor isn't. It predicts who is about to churn, estimates "
             "the revenue at risk, and writes a **personalized comeback offer** built around each "
             "customer's favorite drink.")

    tabs = st.tabs(["My Rewards", "Win-back Dashboard"] if is_staff else ["My Rewards"])

    # ---------------- Customer view ----------------
    with tabs[0]:
        my_orders = db.get_orders(user["username"])
        points = int(sum(o["total"] for o in my_orders))  # 1 point per $1
        (tier, _), nxt = tier_for(points)

        c1, c2, c3 = st.columns(3)
        c1.metric("Points", points)
        c2.metric("Tier", tier)
        c3.metric("Visits", len(my_orders))
        if nxt:
            st.progress(points / nxt[1], text=f"{nxt[1] - points} points to {nxt[0]}")
        else:
            st.progress(1.0, text="Top tier reached!")

        if my_orders:
            me = build_profiles(my_orders).iloc[0]
            st.write(f"Your favorite: **{me['favorite']}** · You usually visit every "
                     f"**{me['usual_gap_days']:.0f} days**")
            if me["next_visit"] >= datetime.now().date():
                st.write(f"We'll have your {me['favorite']} ready around **{me['next_visit']:%b %d}** ☕")
            else:
                st.write(f"We miss you! It's been **{me['days_since_visit']} days** since your last "
                         f"{me['favorite']}. ☕")
        else:
            st.info("Place your first order on the Home page to start earning points.")

        st.markdown("**🎁 Your offers**")
        offers = db.get_offers_for(user["username"])
        if not offers:
            st.caption("No offers right now. Keep visiting, our AI sends surprises!")
        for off in offers:
            with st.container(border=True):
                st.write(off["message"])
                a, b = st.columns([3, 1])
                a.code(off["code"])
                if b.button("Redeem", key=off["code"]):
                    db.redeem_offer(off["code"])
                    st.success("Redeemed! Show this code at the counter.")
                    st.rerun()

    if not is_staff:
        return

    # ---------------- Staff dashboard ----------------
    with tabs[1]:
        use_demo = st.toggle("Include demo customers (simulated history)", value=True, key="mkt_demo")
        orders = db.get_all_orders() + (demo_orders() if use_demo else [])
        prof = build_profiles(orders)
        if prof.empty:
            st.info("No orders yet.")
            return

        at_risk = prof[prof.segment.isin(["At Risk", "Lost"])]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Customers", len(prof))
        k2.metric("At risk or lost", len(at_risk))
        k3.metric("Monthly revenue at risk", f"${prof.value_at_risk.sum():,.0f}")
        k4.metric("Offers redeemed", sum(o["redeemed"] for o in db.get_all_offers()))

        scale = alt.Scale(domain=list(SEGMENT_COLORS), range=list(SEGMENT_COLORS.values()))
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Customer segments**")
            seg = prof.segment.value_counts().reset_index()
            st.altair_chart(alt.Chart(seg).mark_bar().encode(
                x=alt.X("count:Q", title="Customers"),
                y=alt.Y("segment:N", sort="-x", title=None),
                color=alt.Color("segment:N", legend=None, scale=scale),
            ).properties(height=260), width="stretch")
        with c2:
            st.markdown("**Days since last visit vs. usual visit gap**")
            st.altair_chart(alt.Chart(prof).mark_circle(size=90).encode(
                x=alt.X("usual_gap_days:Q", title="Usual gap (days)"),
                y=alt.Y("days_since_visit:Q", title="Days since last visit"),
                color=alt.Color("segment:N", scale=scale),
                tooltip=["customer", "segment", "churn_risk", "favorite", "visits"],
            ).properties(height=260), width="stretch")
        st.caption("Dots far above their usual gap are overdue. That's what the churn risk score measures.")

        st.markdown("**Customers to win back** (sorted by monthly revenue at risk)")
        st.dataframe(at_risk[["customer", "segment", "churn_risk", "days_since_visit", "usual_gap_days",
                              "visits", "total_spend", "favorite", "value_at_risk"]],
                     hide_index=True, width="stretch",
                     column_config={"churn_risk": st.column_config.ProgressColumn(
                         "Churn risk", min_value=0, max_value=100, format="%d%%")})

        st.markdown("**✉️ Generate personalized comeback offers**")
        if at_risk.empty:
            st.info("No at-risk customers right now. 🎉")
            return
        n = (st.slider("How many top at-risk customers?", 1, len(at_risk), min(5, len(at_risk)))
             if len(at_risk) > 1 else 1)
        if st.button("Generate & send offers", type="primary"):
            for _, row in at_risk.head(n).iterrows():
                msg, discount = write_offer(row)
                code = new_code()
                db.insert_offer(row["customer"], row["segment"], msg, code, discount)
                with st.container(border=True):
                    st.markdown(f"**{row['customer']}** · {row['segment']} · risk {row['churn_risk']}%")
                    st.write(msg)
                    st.caption(f"Code: {code}")
            st.success(f"Sent {n} offers. Real customers will see them under My Rewards.")

        with st.expander("Reward loyal customers too"):
            loyal = prof[prof.segment.isin(["Champion", "Loyal"])]
            st.write(f"{len(loyal)} Champions/Loyal customers.")
            if st.button("Send thank-you double-points offers", disabled=loyal.empty):
                for _, row in loyal.iterrows():
                    msg, discount = write_offer(row)
                    db.insert_offer(row["customer"], row["segment"], msg, new_code(), discount)
                st.success(f"Sent {len(loyal)} thank-you offers.")