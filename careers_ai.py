"""HR Mgmt: Careers (apply with resume) + AI resume screening for HR."""
import io
import re
import uuid

import pandas as pd
import streamlit as st

import database as db

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
POSITIONS = ["Barista", "Shift Lead", "Kitchen"]
STATUSES = ["New", "Shortlisted", "Interview", "Hired", "Rejected"]
STATUS_ICON = {"New": "🆕", "Shortlisted": "⭐", "Interview": "🗣️", "Hired": "✅", "Rejected": "❌"}
MAX_MB = 5

# skills the AI looks for in a resume, per position
KEYWORDS = {
    "Barista": ["barista", "coffee", "espresso", "latte", "customer service", "cash", "pos",
                "food safety", "fast-paced", "team", "starbucks", "cafe", "restaurant"],
    "Shift Lead": ["lead", "supervis", "manag", "train", "schedul", "inventory", "customer service",
                   "coffee", "cash", "opening", "closing", "team", "cafe", "restaurant"],
    "Kitchen": ["kitchen", "food", "prep", "cook", "food safety", "servsafe", "sanitation",
                "bakery", "fast-paced", "team", "restaurant", "dish"],
}


def fmt(h):
    return f"{(h - 1) % 12 + 1}{'am' if h < 12 else 'pm'}"


# =============== AI resume screening ===============
def extract_text(filename, data):
    """Read the text out of a PDF, Word, or text resume."""
    try:
        name = filename.lower()
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        if name.endswith(".docx"):
            import docx
            return "\n".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)
        return data.decode(errors="ignore")
    except Exception:
        return ""


def screen_resume(text, position, days, start, end):
    """Score 0-100: skills match (60) + experience (20) + availability (20)."""
    t = text.lower()
    words = KEYWORDS[position]
    found = [k for k in words if k in t]
    skills = round(60 * min(1.0, len(found) / (len(words) * 0.5)))

    years = [int(y) for y in re.findall(r"(\d{1,2})\+?\s*(?:years?|yrs?)", t)]
    exp_years = max(years) if years else 0
    experience = min(20, exp_years * 5) if exp_years else (8 if found else 0)

    weekend = any(d in days for d in [5, 6])
    availability = min(20, len(days) * 3 + (4 if weekend else 0) + (2 if end - start >= 8 else 0))

    score = skills + experience + availability
    label = "Strong match" if score >= 70 else "Possible match" if score >= 45 else "Weak match"
    summary = (f"{label}: {len(found)} relevant skills found"
               f"{f', about {exp_years} years of experience' if exp_years else ''}, "
               f"available {len(days)} days{' including weekends' if weekend else ''}.")

    try:
        key = st.secrets.get("OPENAI_API_KEY")
    except Exception:
        key = None
    if key and text.strip():
        try:
            from openai import OpenAI
            resp = OpenAI(api_key=key).chat.completions.create(
                model="gpt-4o-mini", temperature=0.3,
                messages=[{"role": "user", "content":
                           f"In 2 sentences, summarize this applicant's fit for a {position} job at a "
                           f"coffee house, naming one strength and one gap.\n\nResume:\n{text[:6000]}"}])
            summary = resp.choices[0].message.content.strip()
        except Exception:
            pass
    return {"score": score, "skills_score": skills, "experience_score": experience,
            "availability_score": availability, "skills_found": found, "years": exp_years,
            "label": label, "ai_summary": summary}


# =============== applicant view ===============
def apply_view(user):
    st.markdown("### 💼 Join the Fairlane Team")
    st.write("Interested in working at Fairlane Coffee House? Upload your resume and our AI will match "
             "you with the right role. HR reviews every application.")

    mine = db.get_applications(user["username"])
    if mine:
        st.markdown("**Your applications**")
        for a in mine:
            st.write(f"{STATUS_ICON.get(a['status'], '')} **{a['position']}**: {a['status']} "
                     f"· applied {a['created_at']:%b %d, %Y}")

    with st.form("apply", clear_on_submit=True):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", value=f"{user.get('first_name', '')} {user.get('last_name', '')}".strip())
        email = c2.text_input("Email", value=user.get("email", ""))
        phone = c1.text_input("Phone (optional)")
        position = c2.selectbox("Position", POSITIONS)
        days = st.multiselect("Days you can work", DAYS, default=DAYS[:5])
        c3, c4 = st.columns(2)
        start, end = c3.slider("Hours you can work", 7, 22, (7, 15))
        max_hours = c4.number_input("Max hours per week", 5, 40, 25)
        why = st.text_area("Why do you want to work at Fairlane?")
        resume = st.file_uploader(f"Upload your resume (PDF, Word, or TXT · max {MAX_MB} MB)",
                                  type=["pdf", "docx", "txt"])
        submitted = st.form_submit_button("Submit application", type="primary")

    if submitted:
        if not name.strip() or not email.strip() or not days or resume is None:
            st.error("Please fill in your name, email, days, and upload your resume.")
            return
        data = resume.getvalue()
        if len(data) > MAX_MB * 1024 * 1024:
            st.error(f"Resume is too large. Max {MAX_MB} MB.")
            return
        day_nums = [DAYS.index(d) for d in days]
        with st.spinner("AI is reading your resume..."):
            text = extract_text(resume.name, data)
            result = screen_resume(text + " " + why, position, day_nums, start, end)
        db.insert_application({
            "app_id": uuid.uuid4().hex[:10], "username": user["username"], "name": name.strip(),
            "email": email.strip().lower(), "phone": phone.strip(), "position": position,
            "days": day_nums, "start": start, "end": end, "max_hours": int(max_hours),
            "why": why.strip(), "resume_name": resume.name, "resume_file": data,
            "resume_text": text[:20000], "status": "New", "notes": "", **result,
        })
        st.success("Application submitted! You can check its status here anytime.")
        st.rerun()


# =============== HR review view ===============
def review_view(user):
    apps = db.get_applications()
    if not apps:
        st.info("No applications yet. Users apply from HR Mgmt when logged in with a non-staff account.")
        return

    df = pd.DataFrame(apps)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Applications", len(df))
    k2.metric("New", int((df.status == "New").sum()))
    k3.metric("Strong matches", int((df.score >= 70).sum()))
    k4.metric("Hired", int((df.status == "Hired").sum()))

    c1, c2 = st.columns(2)
    pos_f = c1.selectbox("Position", ["All"] + POSITIONS, key="app_pos")
    stat_f = c2.selectbox("Status", ["All"] + STATUSES, key="app_status")
    view = df.copy()
    if pos_f != "All":
        view = view[view.position == pos_f]
    if stat_f != "All":
        view = view[view.status == stat_f]
    view = view.sort_values("score", ascending=False)

    st.dataframe(view[["name", "position", "score", "label", "status", "created_at"]],
                 hide_index=True, width="stretch",
                 column_config={"score": st.column_config.ProgressColumn("AI match", min_value=0,
                                                                         max_value=100, format="%d"),
                                "created_at": st.column_config.DatetimeColumn("applied", format="MMM D")})

    st.markdown("**Review applications** (best matches first)")
    for a in view.to_dict("records"):
        with st.expander(f"{STATUS_ICON.get(a['status'], '')} {a['name']} · {a['position']} · "
                         f"AI match {a['score']}/100 · {a['status']}"):
            c1, c2 = st.columns([2, 1])
            with c1:
                st.write(f"📧 {a['email']}" + (f" · 📞 {a['phone']}" if a.get("phone") else ""))
                st.write(f"🗓️ {', '.join(DAYS[d][:3] for d in a['days'])} · {fmt(a['start'])}-{fmt(a['end'])} "
                         f"· up to {a['max_hours']} h/week")
                st.info(f"🤖 {a['ai_summary']}")
                if a.get("skills_found"):
                    st.caption("Skills found: " + ", ".join(a["skills_found"]))
                if a.get("why"):
                    st.write(f"💬 *{a['why']}*")
            with c2:
                st.metric("Skills", f"{a['skills_score']}/60")
                st.metric("Experience", f"{a['experience_score']}/20")
                st.metric("Availability", f"{a['availability_score']}/20")

            file, fname = db.get_resume(a["app_id"])
            if file:
                st.download_button(f"📄 Download resume ({fname})", data=file, file_name=fname,
                                   key=f"dl_{a['app_id']}")

            s1, s2 = st.columns([1, 2])
            status = s1.selectbox("Status", STATUSES, index=STATUSES.index(a["status"]),
                                  key=f"st_{a['app_id']}")
            notes = s2.text_input("HR notes", value=a.get("notes", ""), key=f"nt_{a['app_id']}")
            b1, b2 = st.columns(2)
            if b1.button("Save", key=f"sv_{a['app_id']}"):
                db.update_application(a["app_id"], {"status": status, "notes": notes,
                                                    "reviewed_by": user["username"]})
                st.rerun()
            if a["status"] != "Hired" and b2.button("✅ Hire & add to Team", key=f"hire_{a['app_id']}"):
                db.update_application(a["app_id"], {"status": "Hired", "notes": notes,
                                                    "reviewed_by": user["username"]})
                db.insert_employee({"name": a["name"].split()[0], "position": a["position"],
                                    "wage": 16.0 if a["position"] != "Shift Lead" else 19.0,
                                    "max_hours": a["max_hours"], "days": a["days"],
                                    "start": a["start"], "end": a["end"]})
                st.success(f"{a['name']} hired and added to the Team. They'll appear in the next schedule.")
                st.rerun()