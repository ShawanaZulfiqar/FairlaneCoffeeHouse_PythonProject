import bcrypt
import pandas as pd
import streamlit as st

import database as db

st.set_page_config(page_title="Admin", page_icon="🔐", layout="wide")
st.logo("assets/logo.png", size="large", icon_image="assets/logo_icon.png")
st.title("🔐 Admin")

ROLES = ["Admin", "Staff", "Students", "Customers"]
user = st.session_state.get("user")

if not user:
    st.warning("Please log in first.")
    st.page_link("pages/Signup.py", label="Go to the Sign Up / Log In page")
    st.stop()
if user.get("role") != "Admin":
    st.error("You are not authorized to view this page! (Admins only)")
    st.stop()

st.write("Create staff accounts and manage everyone's role. Students and Customers sign up on their "
         "own; Staff and Admin accounts can only be created here.")

# ---------------- create a staff / admin account ----------------
with st.container(border=True):
    st.subheader("➕ Add a staff account")
    with st.form("add_staff", clear_on_submit=True):
        role = st.selectbox("Role", ["Staff", "Admin"])
        c1, c2 = st.columns(2)
        first = c1.text_input("First Name")
        last = c2.text_input("Last Name")
        username = c1.text_input("Username")
        email = c2.text_input("Email")
        password = st.text_input("Temporary password (share it with them)", type="password")
        if st.form_submit_button("Create account", type="primary"):
            username = username.strip().lower()
            if not all([first.strip(), last.strip(), username, email.strip(), password]):
                st.error("Please fill in every field.")
            elif db.username_exists(username):
                st.error("Username already exists. Choose a different one.")
            elif len(password) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
                db.insert_user(role, first.strip(), last.strip(), username, email.strip(), hashed)
                st.success(f"{role} account created for **{username}**. They can log in now.")

# ---------------- all accounts ----------------
st.subheader("👥 All accounts")
accounts = db.get_all_users()
df = pd.DataFrame(accounts)
k1, k2, k3, k4 = st.columns(4)
for col, r in zip((k1, k2, k3, k4), ROLES):
    col.metric(r, int((df.role == r).sum()) if not df.empty else 0)

role_filter = st.selectbox("Show", ["Everyone"] + ROLES)
view = df if role_filter == "Everyone" else df[df.role == role_filter]
if not view.empty:
    cols = [c for c in ["username", "first_name", "last_name", "email", "role", "date_joined"] if c in view]
    st.dataframe(view[cols], hide_index=True, width="stretch",
                 column_config={"date_joined": st.column_config.DatetimeColumn("joined", format="MMM D, YYYY")})

# ---------------- change role / remove ----------------
with st.container(border=True):
    st.subheader("✏️ Change role or remove an account")
    others = [a["username"] for a in accounts if a["username"] != user["username"]]
    if not others:
        st.caption("No other accounts yet.")
    else:
        who = st.selectbox("Account", others)
        current = next(a["role"] for a in accounts if a["username"] == who)
        c1, c2 = st.columns(2)
        new_role = c1.selectbox("Role", ROLES, index=ROLES.index(current) if current in ROLES else 3)
        if c1.button("Save role"):
            db.update_role(who, new_role)
            st.success(f"{who} is now {new_role}.")
            st.rerun()
        confirm = c2.checkbox(f"Yes, permanently delete {who}")
        if c2.button("Delete account", disabled=not confirm):
            db.delete_user(who)
            st.success(f"{who} was deleted.")
            st.rerun()
    st.caption("You can't change or delete your own account here, so the app always keeps at least one admin.")