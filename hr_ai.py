"""HR Mgmt: AI Shift Scheduler & Burnout Guard."""
import math
from collections import defaultdict

import altair as alt
import pandas as pd
import streamlit as st

import careers_ai
import database as db
from demo_data import demo_orders

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOURS = {0: (7, 19), 1: (7, 19), 2: (7, 17), 3: (7, 19), 4: (7, 22), 5: (10, 22), 6: (10, 22)}
# typical coffee-shop traffic by hour, blended with real order data
BASE_CURVE = {7: 1.3, 8: 1.8, 9: 1.5, 10: 1.0, 11: 1.0, 12: 1.4, 13: 1.2, 14: 0.8, 15: 0.9,
              16: 0.8, 17: 0.7, 18: 0.6, 19: 0.6, 20: 0.5, 21: 0.4}
MAX_DAY_HOURS, MIN_SHIFT = 8, 3

SAMPLE_TEAM = [
    {"name": "Ali", "position": "Shift Lead", "wage": 19.0, "max_hours": 40, "days": [0, 1, 2, 3, 4], "start": 7, "end": 19},
    {"name": "Sara", "position": "Shift Lead", "wage": 19.0, "max_hours": 35, "days": [2, 3, 4, 5, 6], "start": 10, "end": 22},
    {"name": "Bilal", "position": "Barista", "wage": 16.0, "max_hours": 30, "days": [0, 1, 2, 3, 4, 5, 6], "start": 7, "end": 15},
    {"name": "Hina", "position": "Barista", "wage": 16.0, "max_hours": 25, "days": [0, 1, 3, 5, 6], "start": 12, "end": 22},
    {"name": "Jake", "position": "Barista", "wage": 15.5, "max_hours": 30, "days": [0, 1, 2, 3, 4, 5], "start": 7, "end": 22},
    {"name": "Maria", "position": "Barista", "wage": 15.5, "max_hours": 20, "days": [4, 5, 6], "start": 10, "end": 22},
    {"name": "Usman", "position": "Kitchen", "wage": 16.5, "max_hours": 35, "days": [0, 1, 2, 3, 4, 5], "start": 7, "end": 16},
    {"name": "Ayesha", "position": "Barista", "wage": 15.5, "max_hours": 25, "days": [0, 2, 4, 6], "start": 7, "end": 22},
    {"name": "Leo", "position": "Kitchen", "wage": 16.0, "max_hours": 30, "days": [1, 3, 4, 5, 6], "start": 10, "end": 22},
]


# =============== demand forecast ===============
def staffing_needs(orders, daily_orders, capacity, min_staff):
    """Return {(day, hour): staff needed} and {(day, hour): forecast orders}."""
    df = pd.DataFrame(orders) if orders else pd.DataFrame(columns=["created_at"])
    ts = pd.to_datetime(df["created_at"]) if len(df) else pd.Series(dtype="datetime64[ns]")
    by_hour = ts.dt.hour.value_counts(normalize=True).to_dict() if len(ts) else {}
    by_day = ts.dt.dayofweek.value_counts(normalize=True).to_dict() if len(ts) else {}
    base_total = sum(BASE_CURVE.values())
    need, forecast = {}, {}
    for d, (op, cl) in HOURS.items():
        day_factor = by_day.get(d, 1 / 7) * 7 if by_day else 1.0
        hours = range(op, cl)
        weights = {h: 0.5 * BASE_CURVE.get(h, 0.5) / base_total + 0.5 * by_hour.get(h, 0) for h in hours}
        total_w = sum(weights.values())
        for h in hours:
            f = daily_orders * day_factor * weights[h] / total_w
            forecast[(d, h)] = f
            need[(d, h)] = max(min_staff, math.ceil(f / capacity))
    return need, forecast


# =============== schedule optimizer ===============
def build_schedule(employees, need):
    """Greedy hour-by-hour scheduler: covers demand, respects availability and max hours,
    avoids split shifts, keeps shifts >= 3 hours, spreads hours fairly, puts a Shift Lead on every hour."""
    used = defaultdict(int)                 # weekly hours per employee
    today = defaultdict(int)                # hours per (employee, day)
    on = defaultdict(list)                  # (day, hour) -> names
    emp = {e["name"]: e for e in employees}

    for d, (op, cl) in HOURS.items():
        for h in range(op, cl):
            def can_work(n):
                e = emp[n]
                worked_before = today[(n, d)] > 0
                continuing = n in on.get((d, h - 1), [])
                return (d in e["days"] and e["start"] <= h < e["end"] and used[n] < e["max_hours"]
                        and today[(n, d)] < MAX_DAY_HOURS and (continuing or not worked_before))

            avail = [n for n in emp if can_work(n)]
            # people who started < 3 hours ago must stay (minimum shift length)
            locked = [n for n in avail if n in on.get((d, h - 1), []) and today[(n, d)] < MIN_SHIFT]
            others = sorted([n for n in avail if n not in locked],
                            key=lambda n: (n not in on.get((d, h - 1), []),        # continue shifts first
                                           used[n] / emp[n]["max_hours"],          # then fairness
                                           emp[n]["wage"]))                        # then cost
            # new shifts need room for 3+ hours (or 2+ hours if the person can stay until closing)
            def room(n):
                left = min(emp[n]["end"], cl) - h
                return (n in on.get((d, h - 1), []) or left >= MIN_SHIFT
                        or (emp[n]["end"] >= cl and left >= 2))
            others = [n for n in others if room(n)]
            team = locked + others[:max(0, need[(d, h)] - len(locked))]
            # make sure a Shift Lead is on the floor if one is available
            if not any(emp[n]["position"] == "Shift Lead" for n in team):
                leads = [n for n in others if emp[n]["position"] == "Shift Lead" and n not in team]
                if leads:
                    team = team[:-1] + [leads[0]] if len(team) >= need[(d, h)] and len(team) > len(locked) else team + [leads[0]]
            for n in team:
                used[n] += 1
                today[(n, d)] += 1
            on[(d, h)] = team

    shifts = []
    for n in emp:
        for d in HOURS:
            hrs = [h for (dd, h), names in on.items() if dd == d and n in names]
            if hrs:
                shifts.append({"name": n, "position": emp[n]["position"], "day": d,
                               "start": min(hrs), "end": max(hrs) + 1, "hours": len(hrs),
                               "cost": len(hrs) * emp[n]["wage"]})
    return pd.DataFrame(shifts), on


def burnout_flags(shifts, employees):
    flags = []
    if shifts.empty:
        return flags
    for e in employees:
        s = shifts[shifts.name == e["name"]].sort_values("day")
        if s.empty:
            continue
        hrs = s.hours.sum()
        if hrs >= 0.9 * e["max_hours"]:
            flags.append((e["name"], f"Near max hours ({hrs}/{e['max_hours']} h)"))
        if len(s) >= 6:
            flags.append((e["name"], f"Working {len(s)} days this week"))
        by_day = {r.day: r for r in s.itertuples()}
        for d in range(6):
            if d in by_day and d + 1 in by_day and by_day[d].end >= 21 and by_day[d + 1].start <= 8:
                flags.append((e["name"], f"Clopen: closes {DAYS[d]} {fmt(by_day[d].end)}, "
                                         f"opens {DAYS[d + 1]} {fmt(by_day[d + 1].start)}"))
    return flags


def fmt(h):
    return f"{(h - 1) % 12 + 1}{'am' if h < 12 else 'pm'}"


# =============== UI ===============
def render(user, is_staff):
    st.subheader("🗓️ AI Shift Scheduler & Burnout Guard")
    st.write("Scheduling baristas by hand takes managers hours every week and still leaves the morning "
             "rush short-staffed. Fairlane's AI **forecasts customer traffic for every hour**, works out "
             "how many people are needed, and **builds the weekly schedule automatically** around each "
             "employee's availability. It also watches for **burnout risks** like back-to-back "
             "close-then-open shifts.")

    if not is_staff:
        careers_ai.apply_view(user)
        return

    t1, t2, t3, t4 = st.tabs(["Team", "Build Schedule", "Published Schedule", "Applications"])

    # ---------------- Applications ----------------
    with t4:
        careers_ai.review_view(user)

    # ---------------- Team ----------------
    with t1:
        team = db.get_employees()
        if team:
            df = pd.DataFrame(team)
            df["available"] = df.apply(lambda r: ", ".join(DAYS[d][:3] for d in r["days"]) +
                                       f" · {fmt(r['start'])}-{fmt(r['end'])}", axis=1)
            st.dataframe(df[["name", "position", "wage", "max_hours", "available"]],
                         hide_index=True, width="stretch",
                         column_config={"wage": st.column_config.NumberColumn("wage/hr", format="$%.2f")})
        else:
            st.info("No employees yet. Load the sample team or add your own.")
            if st.button("Load sample team (9 employees)", type="primary"):
                for e in SAMPLE_TEAM:
                    db.insert_employee(e)
                st.rerun()

        with st.expander("➕ Add an employee"):
            with st.form("add_emp", clear_on_submit=True):
                c1, c2 = st.columns(2)
                name = c1.text_input("Name")
                position = c2.selectbox("Position", ["Barista", "Shift Lead", "Kitchen"])
                wage = c1.number_input("Hourly wage ($)", 10.0, 40.0, 16.0, 0.5)
                max_hours = c2.number_input("Max hours per week", 5, 40, 30)
                days = st.multiselect("Available days", DAYS, default=DAYS[:5])
                start, end = st.slider("Available hours", 7, 22, (7, 15))
                if st.form_submit_button("Add employee"):
                    if not name.strip() or not days:
                        st.error("Enter a name and at least one day.")
                    else:
                        db.insert_employee({"name": name.strip(), "position": position, "wage": wage,
                                            "max_hours": int(max_hours), "days": [DAYS.index(d) for d in days],
                                            "start": start, "end": end})
                        st.rerun()
        if team:
            with st.expander("➖ Remove an employee"):
                who = st.selectbox("Employee", [e["name"] for e in team])
                if st.button("Remove"):
                    db.delete_employee(who)
                    st.rerun()

    # ---------------- Build schedule ----------------
    with t2:
        team = db.get_employees()
        if not team:
            st.info("Add employees in the Team tab first.")
        else:
            c1, c2, c3 = st.columns(3)
            daily = c1.number_input("Expected orders per day", 50, 1000, 300, 25)
            capacity = c2.slider("Orders one employee handles / hour", 8, 30, 15)
            min_staff = c3.number_input("Minimum staff on floor", 1, 4, 2)
            use_demo = st.toggle("Use demo order history for traffic pattern", value=True, key="hr_demo")

            orders = db.get_all_orders() + (demo_orders() if use_demo else [])
            need, forecast = staffing_needs(orders, daily, capacity, min_staff)
            shifts, on = build_schedule(team, need)

            short = [(d, h) for (d, h), n in need.items() if len(on[(d, h)]) < n]
            no_lead = [(d, h) for (d, h) in need
                       if not any(e["position"] == "Shift Lead" for e in team if e["name"] in on[(d, h)])]
            labor_cost = shifts.cost.sum() if not shifts.empty else 0
            avg_ticket = (pd.DataFrame(orders).total.mean() if orders else 6.0)
            weekly_rev = sum(forecast.values()) * avg_ticket

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Labor hours", int(shifts.hours.sum()) if not shifts.empty else 0)
            k2.metric("Labor cost / week", f"${labor_cost:,.0f}")
            k3.metric("Labor % of revenue", f"{labor_cost / weekly_rev:.0%}" if weekly_rev else "-",
                      help="Coffee shops usually aim for 25-35%")
            k4.metric("Hours fully staffed", f"{1 - len(short) / len(need):.0%}")

            st.markdown("**Weekly schedule**")
            if not shifts.empty:
                shifts["shift"] = shifts.apply(lambda r: f"{fmt(r.start)}-{fmt(r.end)}", axis=1)
                grid = shifts.pivot(index="name", columns="day", values="shift").reindex(columns=range(7))
                grid.columns = [d[:3] for d in DAYS]
                grid["Hours"] = shifts.groupby("name").hours.sum()
                st.dataframe(grid.fillna("—"), width="stretch")

            day = st.selectbox("Coverage for", DAYS, key="cov_day")
            d = DAYS.index(day)
            cov = pd.DataFrame([{"hour": fmt(h), "order": h, "Needed": need[(d, h)], "Scheduled": len(on[(d, h)])}
                                for h in range(*HOURS[d])]).melt(["hour", "order"], var_name="type", value_name="staff")
            st.altair_chart(alt.Chart(cov).mark_line(point=True).encode(
                x=alt.X("hour:N", sort=alt.SortField("order"), title=None),
                y=alt.Y("staff:Q", title="Staff"),
                color=alt.Color("type:N", title=None, scale=alt.Scale(range=["#e53935", "#2e7d32"])),
                strokeDash=alt.StrokeDash("type:N", legend=None),
            ).properties(height=240), width="stretch")

            st.markdown("**🔥 Burnout Guard**")
            flags = burnout_flags(shifts, team)
            for n, msg in flags:
                st.warning(f"**{n}**: {msg}")
            if not flags:
                st.success("No burnout risks found in this schedule.")
            if short:
                worst = ", ".join(f"{DAYS[d][:3]} {fmt(h)}" for d, h in short[:6])
                st.error(f"Understaffed in {len(short)} hours (e.g. {worst}). Hire or extend availability.")
            if no_lead:
                st.info(f"No Shift Lead on duty for {len(no_lead)} hours.")

            if st.button("Publish schedule", type="primary"):
                db.save_schedule({"published_by": user["username"], "labor_cost": round(float(labor_cost), 2),
                                  "shifts": shifts.drop(columns=["shift"]).to_dict("records")})
                st.success("Schedule published! It now shows in the Published Schedule tab.")

    # ---------------- Published ----------------
    with t3:
        sched = db.get_latest_schedule()
        if not sched:
            st.info("No schedule published yet.")
        else:
            st.caption(f"Published by {sched['published_by']} on {sched['published_at']:%b %d, %I:%M%p} · "
                       f"labor cost ${sched['labor_cost']:,.0f}")
            s = pd.DataFrame(sched["shifts"])
            s["Day"] = s.day.map(lambda d: DAYS[d])
            s["Shift"] = s.apply(lambda r: f"{fmt(r.start)}-{fmt(r.end)}", axis=1)
            who = st.selectbox("Show shifts for", ["Everyone"] + sorted(s.name.unique()))
            if who != "Everyone":
                s = s[s.name == who]
            st.dataframe(s.sort_values(["day", "start"])[["Day", "name", "position", "Shift", "hours"]],
                         hide_index=True, width="stretch")