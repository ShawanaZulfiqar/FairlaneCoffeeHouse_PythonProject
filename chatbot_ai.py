"""FairlaneGPT: an AI assistant (Google Gemini) that answers from Fairlane's real menu and hours
and knows the logged-in customer's order history and offers."""
import ast
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

import ai_client
import database as db

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("America/Detroit")
MAX_HISTORY = 12  # messages sent to the AI each time
SUGGESTIONS = ["What do you recommend today?", "Are you open right now?", "Something sweet under $5?"]


@st.cache_data
def menu_and_hours_text():
    """Copy the menu, sizes and hours straight out of Home.py (and menu_data.py if it exists),
    so the chatbot always matches what customers see on the Home page."""
    wanted = {"MENU", "menu", "SIZES", "MILKS", "HOURS", "TAX_RATE"}
    parts = []
    for file in ("menu_data.py", "Home.py"):
        path = ROOT / file
        if not path.exists():
            continue
        source = path.read_text(encoding="utf-8")
        for node in ast.parse(source).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) in wanted for t in node.targets):
                parts.append(ast.get_source_segment(source, node))
    return "\n\n".join(parts)


def customer_context(user):
    lines = [f"Customer: {user.get('first_name', '')} (username {user['username']}, role {user.get('role')})."]
    try:
        orders = db.get_orders(user["username"])[:5]
        if orders:
            recent = "; ".join(", ".join(f"{i.get('qty', 1)}x {i['item']}" for i in o.get("items", []))
                               for o in orders)
            lines.append(f"Their last {len(orders)} orders (newest first): {recent}.")
        else:
            lines.append("They have not ordered yet.")
        offers = db.get_offers_for(user["username"])
        if offers:
            lines.append("Their unused offers: " + "; ".join(f"{o['message']} (code {o['code']})" for o in offers))
    except Exception:
        pass
    return "\n".join(lines)


def system_prompt(user):
    now = datetime.now(TZ)
    return f"""You are FairlaneGPT, the friendly AI assistant of Fairlane Coffee House, an app-based
coffee house near the University of Michigan-Dearborn.

Rules:
- Answer only questions about Fairlane: menu, prices, sizes, recommendations, hours, ordering,
  rewards and offers, sustainability, and jobs. Politely decline anything else.
- Use ONLY the menu and hours below. Never invent items, prices or promotions.
- For allergies or dietary needs, give what you can from the menu and suggest asking staff to confirm.
- To order, tell them to go to Home -> Purchase. For jobs, tell them to use the Careers tab.
- Keep answers short (under 120 words), warm, and use the customer's first name sometimes.
- Use their past orders to personalize recommendations.

Right now it is {now:%A, %B %d, %Y, %I:%M %p} (Detroit time). Use this to say whether we are open.

Menu and hours (from the app's code):
{menu_and_hours_text()}

{customer_context(user)}"""


def _stream_text(stream):
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content

def _join(first, rest):
    if first:
        yield first
    yield from rest

def render(user):
    st.subheader("🤖 FairlaneGPT")
    st.write("Ask our AI assistant anything about the menu, hours, recommendations, or your rewards. "
             "It's powered by **Google Gemini** and answers from Fairlane's real menu and your order history.")

    if not ai_client.ai_enabled():
        st.info("FairlaneGPT is offline right now. (Add GEMINI_API_KEY to the app's secrets to turn it on.)")
        return

    history = st.session_state.setdefault("fgpt_messages", [])
    if not history:
        history.append({"role": "assistant",
                        "content": f"Hi {user.get('first_name', 'there')}! ☕ I'm FairlaneGPT. "
                                   f"What can I get you today?"})

    box = st.container(height=420)
    for m in history:
        box.chat_message(m["role"], avatar="☕" if m["role"] == "assistant" else None).markdown(m["content"])

    # quick-start buttons
    picked = None
    cols = st.columns(len(SUGGESTIONS) + 1)
    for col, text in zip(cols, SUGGESTIONS):
        if col.button(text, key=f"fgpt_{text}", width="stretch"):
            picked = text
    if cols[-1].button("🧹 Clear chat", width="stretch"):
        st.session_state.pop("fgpt_messages", None)
        st.rerun()

    prompt = st.chat_input("Ask FairlaneGPT...") or picked
    if not prompt:
        return

    history.append({"role": "user", "content": prompt})
    box.chat_message("user").markdown(prompt)
    messages = [{"role": "system", "content": system_prompt(user)}] + history[-MAX_HISTORY:]
    with box.chat_message("assistant", avatar="☕"):
        try:
            with st.spinner("FairlaneGPT is thinking..."):
                chunks = _stream_text(ai_client.chat(messages, stream=True))
                first = next(chunks, "")  # wait here (with the spinner) for the first words
            answer = st.write_stream(_join(first, chunks)) or ""
            if not str(answer).strip():
                answer = "Sorry, I didn't catch that. Could you ask again?"
                st.markdown(answer)
        except Exception as e:
            answer = "Sorry, I'm having trouble connecting right now. Please try again in a moment."
            st.markdown(answer)
            if user.get("role") in ("Admin", "Staff"):
                st.caption(f"Error for staff: {type(e).__name__}: {str(e)[:300]}")
    history.append({"role": "assistant", "content": answer if isinstance(answer, str) else str(answer)})