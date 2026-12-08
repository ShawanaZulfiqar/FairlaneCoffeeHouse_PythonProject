import streamlit as st

import analytics_ai
import hr_ai
import marketing_ai
import production_ai

st.set_page_config(page_title="Advanced AI Features", page_icon="🚀", layout="wide")

STAFF_ROLES = {"Faculty", "Staff"}
user = st.session_state.get("user")
is_staff = bool(user) and user.get("role") in STAFF_ROLES

# ---------------- login box ----------------
with st.container(border=True):
    if user:
        st.success(f"Logged in as {user['username']} ({user['role']})")
    else:
        st.write("Login to Activate Your Account")
        with st.expander(":green[Not A Registered User? You need to register to use the feature]"):
            st.page_link("pages/Signup.py", label="Go to the Sign Up page")

# ---------------- feature buttons ----------------
TABS = ["Marketing", "Data Analytics", "HR Mgmt", "Productions", "Innovative Business Models"]
if "adv_tab" not in st.session_state:
    st.session_state.adv_tab = "Marketing"

with st.container(border=True):
    st.header("Advanced Features")
    cols = st.columns(len(TABS))
    for col, name in zip(cols, TABS):
        btn_type = "primary" if st.session_state.adv_tab == name else "secondary"
        if col.button(name, key=f"adv_{name}", type=btn_type):
            st.session_state.adv_tab = name
            st.rerun()
    tab = st.session_state.adv_tab

    if not user:
        st.warning("You need a valid account to use the service")
    elif tab == "Marketing":
        marketing_ai.render(user, is_staff)
    elif tab == "Data Analytics":
        analytics_ai.render(user, is_staff)
    elif tab == "HR Mgmt":
        hr_ai.render(user, is_staff)
    elif tab == "Productions":
        production_ai.render(user, is_staff)
    else:
        st.write("Artificial intelligence (AI) has proven its effectiveness in enhancing diverse business "
                 "operations. How can we leverage AI to create a more efficient business model? Taking "
                 "the Fairlane Coffee House as a case study, let's explore how AI can revolutionize the "
                 "traditional cafeteria business.")
        st.write("Think **creatively** and **proactively**, aiming to innovate beyond the standard "
                 "Starbucks model.")
        st.subheader("💡 Fairlane's AI-driven business model")
        st.write("A traditional coffee shop reacts: it notices problems after customers leave, menus "
                 "lose money, or the line gets too long. Fairlane **predicts and acts first**, with "
                 "AI connecting every part of the business through one shared database.")
        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                st.markdown("**💛 Marketing: keep customers**")
                st.write("Learns each customer's visit rhythm, flags who is about to stop coming, and "
                         "sends a personalized comeback offer before they're lost.")
            with st.container(border=True):
                st.markdown("**🗓️ HR: right people, right time**")
                st.write("Forecasts hourly traffic, builds the staff schedule automatically, prevents "
                         "burnout, and screens job applicants' resumes.")
        with c2:
            with st.container(border=True):
                st.markdown("**📊 Data Analytics: profitable menu**")
                st.write("Finds which items make money, which to promote or reprice, and which combos "
                         "customers already buy together.")
            with st.container(border=True):
                st.markdown("**🍳 Productions: no guessing at the counter**")
                st.write("Gives every customer a promised ready time and reorders the kitchen queue so "
                         "urgent orders go first.")
        st.subheader("🔁 How it all connects")
        st.markdown(
            "1. A customer **orders in the app** → the kitchen queue **promises a ready time**.\n"
            "2. That order feeds **menu analytics** (what sells, what pairs) and the **traffic forecast** "
            "that schedules staff.\n"
            "3. The order history teaches the **loyalty AI** each customer's habits, so Fairlane can win "
            "them back if they drift away.\n"
            "4. Every staff action is timed, linking **customer experience to employee performance**."
        )
        st.success("**Beyond Starbucks:** every decision (prices, staffing, promotions, order sequence) "
                   "is made from data and updated automatically, so a small coffee house can run with "
                   "the intelligence of a large chain.")