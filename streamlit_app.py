import os
import re
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Agile User Story Auditor", page_icon="✅", layout="wide")

st.markdown("""
<style>
    html, body, .stApp, [data-testid="stSidebar"], [data-testid="stAppViewContainer"] * {
        font-family: "Times New Roman", Times, serif !important;
    }

    @keyframes colorCycle {
        0%, 19%   { background-color: #EFF6FF; }
        20%, 39%  { background-color: #ECFDF5; }
        40%, 59%  { background-color: #FFFBEB; }
        60%, 79%  { background-color: #F5F3FF; }
        80%, 99%  { background-color: #FFF1F2; }
        100%      { background-color: #EFF6FF; }
    }

    .stApp {
        animation: colorCycle 25s ease-in-out infinite !important;
    }

    [data-testid="stSidebar"] {
        background-color: rgba(255, 255, 255, 0.80) !important;
    }

    @keyframes buttonPop {
        0%, 80%, 100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(255, 75, 75, 0.0); }
        88%           { transform: scale(1.06); box-shadow: 0 0 12px 4px rgba(255, 75, 75, 0.45); }
        94%           { transform: scale(1.02); box-shadow: 0 0 6px 2px rgba(255, 75, 75, 0.2); }
    }

    div[data-testid="stButton"] button[kind="primary"] {
        animation: buttonPop 3s ease-in-out infinite !important;
    }
</style>
""", unsafe_allow_html=True)

VAGUE_WORDS = [
    "fast", "quick", "easy", "user-friendly", "efficient",
    "good", "nice", "some", "etc", "properly", "secure"
]

def calculate_invest_score(story: str, priority: str, estimate: int) -> dict:
    s = story.strip().lower()
    words = s.split()
    word_count = len(words)

    dep_hits = len(re.findall(r"\b(after|depends on|requires|blocked by|once)\b", s))
    independent = max(40, 100 - dep_hits * 30)

    rigid_hits = len(re.findall(r"\b(must use|sql|button color|popup|dropdown|exactly|pixel)\b", s))
    negotiable = max(40, 100 - rigid_hits * 25)

    has_role = "as a " in s or "as an " in s
    has_want = "i want" in s or "i need" in s
    has_value = "so that" in s or "in order to" in s
    valuable = (35 if has_role else 0) + (35 if has_want else 0) + (30 if has_value else 0)

    vague_found = [w for w in VAGUE_WORDS if re.search(rf"\b{w}\b", s)]
    if 10 <= word_count <= 45:
        estimable = 100 - len(vague_found) * 15
    elif word_count < 10:
        estimable = 45 - len(vague_found) * 10
    else:
        estimable = 75 - len(vague_found) * 15
    estimable = max(20, min(100, estimable))

    if estimate <= 5 and word_count <= 35:
        small = 100
    elif estimate <= 8 and word_count <= 50:
        small = 75
    else:
        small = 45

    has_measurable = bool(re.search(
        r"\d+|within|limit|error|message|confirm|email|download|save|login|search", s
    ))
    testable = (85 if has_measurable else 55) - len(vague_found) * 15
    testable = max(20, min(100, testable))

    scores = {
        "Independent": independent,
        "Negotiable": negotiable,
        "Valuable": valuable,
        "Estimable": estimable,
        "Small": small,
        "Testable": testable,
    }
    total = round(sum(scores.values()) / 6, 1)
    return {
        "criteria": scores,
        "total": total,
        "vague_words": vague_found,
        "has_format": has_role and has_want and has_value,
        "priority": priority,
        "word_count": word_count,
    }

def generate_ai_analysis(story: str, use_case_id: str) -> dict:
    api_key = st.secrets.get("GEMINI_API_KEY", os.getenv("GEMINI_API_KEY", ""))
    if not api_key:
        return {
            "source": "Rule-Based Fallback (add GEMINI_API_KEY in Secrets for live AI)",
            "use_case_title": f"{use_case_id}: Process User Request",
            "acceptance_criteria": [
                "Given a registered user is logged in, When they perform the requested action, Then the system completes it within 2 seconds and shows a confirmation message.",
                "Given invalid or missing input is submitted, When the user clicks submit, Then a clear validation error message is displayed without losing entered data.",
                "Given the action succeeds, When the page refreshes, Then the updated state persists accurately in the database."
            ],
            "improved_story": (
                story.strip()
                if "so that" in story.lower()
                else f"{story.strip().rstrip('.')} so that I can complete my task accurately and save time."
            )
        }

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        prompt = f"""
You are a Senior Software Engineer reviewing a Jira user story.
Analyze this story: "{story}"
Return ONLY valid JSON (no markdown fences) with these exact keys:
{{
  "use_case_title": "{use_case_id}: <short title>",
  "acceptance_criteria": ["Given ..., When ..., Then ...", "Given ..., When ..., Then ...", "Given ..., When ..., Then ..."],
  "improved_story": "As a ..., I want ..., so that ..."
}}
"""
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        raw = resp.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw)
        data["source"] = "Gemini AI (gemini-2.5-flash)"
        return data
    except Exception as e:
        return {
            "source": f"Fallback Mode ({type(e).__name__})",
            "use_case_title": f"{use_case_id}: Automated Functional Requirement",
            "acceptance_criteria": [
                "Given valid preconditions, When the user triggers the main flow, Then the expected outcome is saved and confirmed.",
                "Given an invalid input or unauthorized state, When the action is attempted, Then the system rejects it with a clear error message."
            ],
            "improved_story": story.strip()
        }

if
