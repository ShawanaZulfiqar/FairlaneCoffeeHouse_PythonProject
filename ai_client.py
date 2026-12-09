"""One place for every AI call in the app. Uses Google Gemini through the OpenAI library.

Needs GEMINI_API_KEY in .streamlit/secrets.toml (and in Streamlit Cloud → Settings → Secrets).
Optional: GEMINI_MODEL to pick a specific model; otherwise the newest Gemini Flash is used.
"""
import streamlit as st

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
FALLBACK_MODELS = ["gemini-flash-latest", "gemini-2.5-flash"]


def _secret(name):
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def ai_enabled():
    return bool(_secret("GEMINI_API_KEY"))


@st.cache_resource
def _client():
    from openai import OpenAI
    # give up after 30 seconds instead of hanging, and retry once
    return OpenAI(api_key=_secret("GEMINI_API_KEY"), base_url=GEMINI_URL, timeout=30, max_retries=1)


def _models():
    chosen = _secret("GEMINI_MODEL")
    return [chosen] + FALLBACK_MODELS if chosen else FALLBACK_MODELS


def chat(messages, stream=False):
    """Send a list of {"role", "content"} messages. Tries each model until one works.
    Asks for low 'thinking' so answers come back fast."""
    last_error = None
    for model in _models():
        for extra in ({"reasoning_effort": "low"}, {}):
            try:
                return _client().chat.completions.create(model=model, messages=messages,
                                                         stream=stream, **extra)
            except Exception as e:
                last_error = e
    raise last_error


def ask(prompt, system=None):
    """One question in, one answer out (plain text)."""
    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": prompt})
    return chat(messages).choices[0].message.content.strip()