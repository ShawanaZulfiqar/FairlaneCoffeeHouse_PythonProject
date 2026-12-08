"""Data Analytics: Menu Intelligence AI (menu engineering + market basket analysis)."""
import json
from datetime import datetime, timedelta
from itertools import combinations

import altair as alt
import pandas as pd
import streamlit as st

import database as db
from demo_data import MENU, demo_orders

CLASS_COLORS = {"Star": "#2e7d32", "Plowhorse": "#1f77b4", "Puzzle": "#fb8c00", "Dog": "#e53935"}
ACTIONS = {
    "Star": "Keep it. Feature it at the top of the menu and never let it run out.",
    "Plowhorse": "Popular but low profit. Raise the price $0.25 or lower the ingredient cost.",
    "Puzzle": "Profitable but under-ordered. Promote it: staff suggestions, bundles, better photo.",
    "Dog": "Low sales and low profit. Rework the recipe or remove it from the menu.",
}


def line_items(orders):
    """Flatten orders into one row per item, with cost and margin."""
    rows = []
    for n, o in enumerate(orders):
        for i in o["items"]:
            _, base_price, cost = MENU.get(i["item"], ("Other", i.get("price", 0), i.get("price", 0) * 0.35))
            price = i.get("price", base_price)
            rows.append({"order": n, "created_at": pd.to_datetime(o["created_at"]), "item": i["item"],
                         "qty": i["qty"], "revenue": price * i["qty"],
                         "margin": (price - cost) * i["qty"]})
    return pd.DataFrame(rows)


def menu_engineering(li, days):
    m = li.groupby("item").agg(units=("qty", "sum"), revenue=("revenue", "sum"),
                               margin=("margin", "sum")).reset_index()
    m["unit_margin"] = m.margin / m.units
    m["share"] = m.units / m.units.sum()
    pop_cut = 0.7 / len(m)                       # classic menu-engineering 70% rule
    margin_cut = m.margin.sum() / m.units.sum()  # weighted average unit margin
    high_pop, high_mar = m.share >= pop_cut, m.unit_margin >= margin_cut
    m["class"] = "Dog"
    m.loc[high_pop & high_mar, "class"] = "Star"
    m.loc[high_pop & ~high_mar, "class"] = "Plowhorse"
    m.loc[~high_pop & high_mar, "class"] = "Puzzle"
    m["monthly_units"] = m.units / days * 30
    m["est_monthly_gain"] = 0.0
    m.loc[m["class"] == "Plowhorse", "est_monthly_gain"] = m.monthly_units * 0.25 * 0.95  # assume 5% fewer sales
    m.loc[m["class"] == "Puzzle", "est_monthly_gain"] = m.monthly_units * 0.20 * m.unit_margin  # +20% units
    m["action"] = m["class"].map(ACTIONS)
    return m.sort_values("units", ascending=False), pop_cut * m.units.sum(), margin_cut


def basket_pairs(li, min_count=5):
    baskets = li.groupby("order")["item"].apply(lambda s: sorted(set(s)))
    n_orders = len(baskets)
    item_freq = li.groupby("item")["order"].nunique()
    pair_count = {}
    for items in baskets:
        for a, b in combinations(items, 2):
            pair_count[(a, b)] = pair_count.get((a, b), 0) + 1
    rows = []
    for (a, b), c in pair_count.items():
        if c < min_count:
            continue
        lift = (c / n_orders) / ((item_freq[a] / n_orders) * (item_freq[b] / n_orders))
        conf = c / item_freq[a]
        bundle = (MENU.get(a, (0, 0, 0))[1] + MENU.get(b, (0, 0, 0))[1]) * 0.9
        rows.append({"pair": f"{a} + {b}", "orders_together": c,
                     "pct_of_orders": round(100 * c / n_orders, 1),
                     "confidence": round(100 * conf), "lift": round(lift, 2),
                     "bundle_price": round(bundle, 2)})
    return pd.DataFrame(rows).sort_values("lift", ascending=False) if rows else pd.DataFrame()


def daypart(ts):
    return "Morning (7-11)" if ts.hour < 11 else "Midday (11-2)" if ts.hour < 14 else "Afternoon/Evening"


def write_insights(menu, pairs, li):
    stars = menu[menu["class"] == "Star"].item.tolist()
    plow = menu[menu["class"] == "Plowhorse"]
    puzzles = menu[menu["class"] == "Puzzle"]
    dogs = menu[menu["class"] == "Dog"].item.tolist()
    gain = menu.est_monthly_gain.sum()
    facts = {"stars": stars, "plowhorses": plow.item.tolist(), "puzzles": puzzles.item.tolist(),
             "dogs": dogs, "estimated_monthly_gain": round(gain),
             "top_pair": pairs.iloc[0].to_dict() if not pairs.empty else None}
    try:
        key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        key = None
    if key:
        try:
            from openai import OpenAI
            resp = OpenAI(api_key=key).chat.completions.create(
                model="gpt-4o-mini", temperature=0.5,
                messages=[{"role": "user", "content":
                           "You are a coffee shop business analyst. Write 4 short, specific action bullets "
                           "for the manager of Fairlane Coffee House from these results:\n" +
                           json.dumps(facts, default=str)}])
            return resp.choices[0].message.content
        except Exception:
            pass
    bullets = []
    if stars:
        bullets.append(f"⭐ **{', '.join(stars)}** drive the business. Keep them at the top of the menu "
                       f"and make sure they never run out.")
    if not plow.empty:
        bullets.append(f"💵 Raising **{', '.join(plow.item)}** by $0.25 could add about "
                       f"**${plow.est_monthly_gain.sum():,.0f}/month** with little impact on demand.")
    if not puzzles.empty:
        bullets.append(f"📣 **{', '.join(puzzles.item)}** earn high margins but sell slowly. Have baristas "
                       f"recommend them and feature them in the app (about **${puzzles.est_monthly_gain.sum():,.0f}"
                       f"/month** if sales rise 20%).")
    if dogs:
        bullets.append(f"🔧 Rework or remove **{', '.join(dogs)}** to free up prep time and reduce waste.")
    if not pairs.empty:
        top = pairs.iloc[0]
        bullets.append(f"🥐 **{top['pair']}** are bought together {top['lift']}× more than chance. Launch it "
                       f"as a combo at **${top['bundle_price']:.2f}** (10% off).")
    return "\n".join(f"- {b}" for b in bullets)


def render(user, is_staff):
    st.subheader("📊 Menu Intelligence AI")
    st.write("Which menu items actually make Fairlane money? The AI combines **sales volume** with "
             "**profit per item** to sort the menu into Stars, Plowhorses, Puzzles and Dogs, finds items "
             "customers **buy together**, and turns the results into concrete actions with dollar estimates.")

    if not is_staff:
        st.error("You are not authorized to view business analytics! (Staff and Faculty only)")
        return

    c1, c2 = st.columns(2)
    days = c1.selectbox("Time period", [30, 60, 90], index=2, format_func=lambda d: f"Last {d} days")
    use_demo = c2.toggle("Include demo orders (simulated history)", value=True, key="da_demo")

    orders = db.get_all_orders() + (demo_orders() if use_demo else [])
    since = datetime.now() - timedelta(days=days)
    orders = [o for o in orders if pd.to_datetime(o["created_at"]) >= since]
    if not orders:
        st.info("No orders in this period.")
        return
    li = line_items(orders)
    menu, pop_line, margin_line = menu_engineering(li, days)
    pairs = basket_pairs(li)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Orders", f"{li.order.nunique():,}")
    k2.metric("Revenue", f"${li.revenue.sum():,.0f}")
    k3.metric("Gross margin", f"{li.margin.sum() / li.revenue.sum():.0%}")
    k4.metric("Items per order", f"{li.qty.sum() / li.order.nunique():.2f}")

    t1, t2, t3, t4 = st.tabs(["Menu Engineering", "Bought Together", "Daypart", "AI Insights"])

    with t1:
        st.markdown("**Popularity vs. profit per item**")
        base = alt.Chart(menu)
        points = base.mark_circle(size=220).encode(
            x=alt.X("units:Q", title="Units sold"),
            y=alt.Y("unit_margin:Q", title="Profit per item ($)"),
            color=alt.Color("class:N", title=None, scale=alt.Scale(domain=list(CLASS_COLORS),
                                                                    range=list(CLASS_COLORS.values()))),
            tooltip=["item", "class", "units", alt.Tooltip("unit_margin:Q", format="$.2f"),
                     alt.Tooltip("margin:Q", title="total profit", format="$,.0f")])
        labels = base.mark_text(dy=-14, fontSize=11).encode(x="units:Q", y="unit_margin:Q", text="item:N")
        vline = alt.Chart(pd.DataFrame({"x": [pop_line]})).mark_rule(strokeDash=[4, 4]).encode(x="x:Q")
        hline = alt.Chart(pd.DataFrame({"y": [margin_line]})).mark_rule(strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart((points + labels + vline + hline).properties(height=380), width="stretch")
        st.caption("Dashed lines are the cut-offs: 70% of an equal sales share (popularity) and the average "
                   "profit per item (margin). Top-right = Stars, bottom-right = Plowhorses, "
                   "top-left = Puzzles, bottom-left = Dogs.")
        st.dataframe(menu[["item", "class", "units", "unit_margin", "margin", "est_monthly_gain", "action"]],
                     hide_index=True, width="stretch",
                     column_config={"unit_margin": st.column_config.NumberColumn("profit/item", format="$%.2f"),
                                    "margin": st.column_config.NumberColumn("total profit", format="$%.0f"),
                                    "est_monthly_gain": st.column_config.NumberColumn("est. gain/month",
                                                                                      format="$%.0f")})

    with t2:
        st.markdown("**Frequently bought together** (market basket analysis)")
        if pairs.empty:
            st.info("Not enough multi-item orders yet.")
        else:
            st.altair_chart(alt.Chart(pairs.head(8)).mark_bar(color="#6f4e37").encode(
                x=alt.X("lift:Q", title="Lift (× more likely than chance)"),
                y=alt.Y("pair:N", sort="-x", title=None),
                tooltip=["pair", "orders_together", "pct_of_orders", "confidence", "lift"],
            ).properties(height=280), width="stretch")
            st.dataframe(pairs, hide_index=True, width="stretch",
                         column_config={"confidence": st.column_config.NumberColumn(
                             "confidence", help="% of orders with the first item that also had the second",
                             format="%d%%"),
                             "bundle_price": st.column_config.NumberColumn("combo price (10% off)",
                                                                           format="$%.2f")})
            st.caption("Lift above 1 means customers buy the pair more often than random chance, which "
                       "makes it a good combo deal.")

    with t3:
        st.markdown("**What sells when**")
        li["daypart"] = li.created_at.apply(daypart)
        dp = li.groupby(["daypart", "item"]).qty.sum().reset_index()
        st.altair_chart(alt.Chart(dp).mark_bar().encode(
            x=alt.X("qty:Q", title="Units sold"),
            y=alt.Y("item:N", sort="-x", title=None),
            color=alt.Color("daypart:N", title=None),
            tooltip=["daypart", "item", "qty"],
        ).properties(height=340), width="stretch")
        top = dp.loc[dp.groupby("daypart").qty.idxmax()]
        st.write(" · ".join(f"**{r.daypart}:** {r.item}" for r in top.itertuples()))
        st.caption("Use this to decide what to prep before each rush.")

    with t4:
        st.markdown("**AI-generated action plan**")
        st.markdown(write_insights(menu, pairs, li))
        st.metric("Estimated extra profit per month", f"${menu.est_monthly_gain.sum():,.0f}")