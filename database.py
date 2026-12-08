import certifi
import streamlit as st
from datetime import datetime
from pymongo import MongoClient


@st.cache_resource
def get_db():
    client = MongoClient(st.secrets["MONGO_URI"], tlsCAFile=certifi.where())
    return client["fairlane_coffee"]


# ---------- users ----------
def users():
    return get_db()["users"]


def insert_user(role, first, last, username, email, hashed_pw):
    users().insert_one({
        "role": role, "first_name": first, "last_name": last,
        "username": username, "email": email,
        "password": hashed_pw, "date_joined": datetime.now(),
    })


def get_user(username):
    return users().find_one({"username": username}, {"_id": 0})


def username_exists(username):
    return users().count_documents({"username": username}) > 0


# ---------- orders ----------
def insert_order(username, items, pickup, subtotal, tax, total):
    get_db()["orders"].insert_one({
        "username": username, "items": items, "pickup": pickup,
        "subtotal": subtotal, "tax": tax, "total": total,
        "status": "Received", "created_at": datetime.now(),
    })


def get_orders(username):
    return list(get_db()["orders"].find({"username": username}, {"_id": 0})
                .sort("created_at", -1))


def get_all_orders():
    return list(get_db()["orders"].find({}, {"_id": 0}))


# ---------- comments ----------
def insert_comment(username, topic, rating, message):
    get_db()["comments"].insert_one({
        "username": username, "topic": topic, "rating": rating,
        "message": message, "created_at": datetime.now(),
    })


# ---------- loyalty & win-back offers ----------
def insert_offer(username, segment, message, code, discount):
    get_db()["offers"].insert_one({
        "username": username, "segment": segment, "message": message,
        "code": code, "discount": discount, "redeemed": False,
        "created_at": datetime.now(),
    })


def get_offers_for(username):
    return list(get_db()["offers"].find({"username": username, "redeemed": False}, {"_id": 0})
                .sort("created_at", -1))


def get_all_offers():
    return list(get_db()["offers"].find({}, {"_id": 0}).sort("created_at", -1))


def redeem_offer(code):
    get_db()["offers"].update_one({"code": code}, {"$set": {"redeemed": True,
                                                            "redeemed_at": datetime.now()}})


# ---------- HR: employees & schedules ----------
def insert_employee(doc):
    get_db()["employees"].insert_one({**doc, "created_at": datetime.now()})


def get_employees():
    return list(get_db()["employees"].find({}, {"_id": 0}).sort("name", 1))


def delete_employee(name):
    get_db()["employees"].delete_one({"name": name})


def save_schedule(doc):
    get_db()["schedules"].insert_one({**doc, "published_at": datetime.now()})


def get_latest_schedule():
    return get_db()["schedules"].find_one({}, {"_id": 0}, sort=[("published_at", -1)])


# ---------- HR: job applications ----------
def insert_application(doc):
    get_db()["applications"].insert_one({**doc, "created_at": datetime.now()})


def get_applications(username=None):
    query = {"username": username} if username else {}
    # leave out the resume file itself so the list loads fast
    return list(get_db()["applications"].find(query, {"_id": 0, "resume_file": 0})
                .sort("created_at", -1))


def get_resume(app_id):
    doc = get_db()["applications"].find_one({"app_id": app_id}, {"resume_file": 1, "resume_name": 1})
    return (doc["resume_file"], doc["resume_name"]) if doc else (None, None)


def update_application(app_id, fields):
    get_db()["applications"].update_one({"app_id": app_id},
                                        {"$set": {**fields, "updated_at": datetime.now()}})


# ---------- admin: manage user accounts ----------
def get_all_users():
    return list(users().find({}, {"_id": 0, "password": 0}).sort("date_joined", -1))


def update_role(username, role):
    users().update_one({"username": username}, {"$set": {"role": role}})


def delete_user(username):
    users().delete_one({"username": username})