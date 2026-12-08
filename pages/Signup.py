import bcrypt
import streamlit as st
import database as db

st.logo("assets/logo.png", size="large", icon_image="assets/logo_icon.png")

st.title("Account")

user = st.session_state.get("user")

if user:
    st.success(f"Logged in as {user['username']}")
    if st.button("Log out"):
        st.session_state.pop("user")
        st.rerun()
else:
    st.write("Login to Activate Your Account")

    # ---------- Sign Up ----------
    with st.expander(":green[Not registered yet? Sign Up here to be a registered user]"):
        st.subheader(":green[Sign Up]")
        role = st.selectbox("Choose Your Role", ["Students", "Customers"])
        c1, c2 = st.columns(2)
        first = c1.text_input("First Name")
        last = c2.text_input("Last Name")
        username = st.text_input("Username").strip().lower()
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")

        if username and db.username_exists(username):
            st.caption("Username already exists. Choose a different one.")

        if st.button("Sign Up"):
            if not all([first, last, username, email, password]):
                st.error("Please fill in every field.")
            elif db.username_exists(username):
                st.error("Username already exists.")
            else:
                hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
                db.insert_user(role, first, last, username, email, hashed)
                st.success("Account created! Log in below.")

    # ---------- Login ----------
    st.subheader("Log In")
    lu = st.text_input("Username", key="login_user").strip().lower()
    lp = st.text_input("Password", type="password", key="login_pw")
    if st.button("Log In"):
        found = db.get_user(lu)
        if found and bcrypt.checkpw(lp.encode(), found["password"].encode()):
            found.pop("password")
            st.session_state["user"] = found
            st.rerun()
        else:
            st.error("Incorrect username or password.")

# ---------- Show stored record ----------
if st.checkbox(":green[Want to see your current account information stored in the database?]"):
    if user:
        st.json(user, expanded=True)
    else:
        st.info("Log in first.")