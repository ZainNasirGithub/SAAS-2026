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

if "history" not in st.session_state:
    st.session_state.history = []

st.title("Agile User Story Auditor")
st.caption("ISE SaaS Project — Multi-Project INVEST Scoring Algorithm, AI Acceptance Criteria Generator & Traceability Matrix")

with st.sidebar:
    st.header("Workspace & Story Settings")
    project_name = st.text_input("Project / Team Name", value="LMS Portal")
    story_points = st.selectbox("Story Points Estimate", [1, 2, 3, 5, 8, 13], index=2)
    priority = st.selectbox("MoSCoW Priority", ["Must Have", "Should Have", "Could Have", "Won't Have"])
    st.divider()
    st.subheader("Quick Samples")
    if st.button("Load Ambiguous Story"):
        st.session_state.story_input = "As a user, I want a fast, easy, and user-friendly dashboard that works properly and shows some reports quickly."
    if st.button("Load Strong Story"):
        st.session_state.story_input = "As a student, I want to download my course attendance PDF so that I can verify my exam eligibility before the deadline."
    if st.button("Clear History"):
        st.session_state.history = []

story_text = st.text_area(
    "Paste your User Story",
    key="story_input",
    height=115,
    placeholder="Example: As a customer, I want to reset my password via email link so that I can regain access securely."
)

if st.button("Audit User Story", type="primary"):
    if not story_text.strip():
        st.warning("Please enter a user story first.")
    else:
        uc_num = len(st.session_state.history) + 1
        uc_id = f"UC-{uc_num:03d}"
        req_id = f"US-{uc_num:03d}"

        with st.spinner("Running INVEST scoring algorithm & generating Acceptance Criteria..."):
            result = calculate_invest_score(story_text, priority, story_points)
            ai_out = generate_ai_analysis(story_text, uc_id)

        grade = (
            "Ready for Sprint" if result["total"] >= 80
            else ("Needs Refinement" if result["total"] >= 60 else "Rewrite Required")
        )

        st.toast(f"Audit complete! {uc_id} ({result['total']}/100) added to {project_name}.", icon="✅")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall INVEST Score", f"{result['total']}/100")
        m2.metric("Use Case ID", uc_id)
        m3.metric("Vague Words Found", len(result["vague_words"]))
        m4.metric("Readiness Status", grade)

        bar_color = "#10B981" if result["total"] >= 80 else ("#F59E0B" if result["total"] >= 60 else "#EF4444")
        st.markdown(f"**Sprint Readiness Meter ({result['total']}%)**")
        st.progress(int(min(100, max(0, result["total"]))))
        st.markdown(
            f"<div style='height:4px; width:100%; background:#E5E7EB; border-radius:4px; margin-top:-12px; margin-bottom:12px;'>"
            f"<div style='height:4px; width:{result['total']}%; background:{bar_color}; border-radius:4px;'></div></div>",
            unsafe_allow_html=True
        )

        c_bar, c_radar = st.columns([1, 1])
        categories = list(result["criteria"].keys())
        values = list(result["criteria"].values())

        with c_bar:
            st.subheader("INVEST Bar Breakdown")
            chart_df = pd.DataFrame({"Criterion": categories, "Score": values})
            fig_bar = px.bar(
                chart_df, x="Criterion", y="Score", color="Score",
                range_y=[0, 100], color_continuous_scale="Tealgrn", text="Score"
            )
            fig_bar.update_layout(height=320, margin=dict(t=20, b=20))
            st.plotly_chart(fig_bar, use_container_width=True)

        with c_radar:
            st.subheader("INVEST Radar Profile")
            fig_radar = go.Figure(data=go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                fillcolor="rgba(13, 148, 136, 0.28)",
                line=dict(color="#0F766E", width=2),
                name=uc_id
            ))
            fig_radar.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
                showlegend=False,
                height=320,
                margin=dict(t=30, b=20)
            )
            st.plotly_chart(fig_radar, use_container_width=True)

        if result["vague_words"]:
            st.error(f"Ambiguous words flagged: {', '.join(result['vague_words'])}")
        else:
            st.success("No ambiguous words detected.")

        st.subheader("AI-Generated Artifacts")
        st.caption(f"Engine: {ai_out['source']}")
        st.markdown(f"**Mapped Use Case:** {ai_out['use_case_title']}")
        st.markdown("**Suggested Refined Story:**")
        st.info(ai_out["improved_story"])
        st.markdown("**Acceptance Criteria (Given / When / Then):**")
        for idx, ac in enumerate(ai_out["acceptance_criteria"], 1):
            st.write(f"{idx}. {ac}")

        st.session_state.history.append({
            "Project": project_name.strip() or "Default Project",
            "Story ID": req_id,
            "Use Case ID": uc_id,
            "Priority": priority,
            "Points": story_points,
            "INVEST Score": result["total"],
            "Status": grade,
            "Vague Words": ", ".join(result["vague_words"]) or "None",
            "User Story": story_text.strip(),
        })

if st.session_state.history:
    st.divider()
    st.subheader("Requirements Traceability Matrix")
    hist_df = pd.DataFrame(st.session_state.history)
    projects = ["All Projects"] + sorted(hist_df["Project"].unique().tolist())
    selected_project = st.selectbox("Filter Matrix by Project / Team", projects)
    filtered_df = hist_df if selected_project == "All Projects" else hist_df[hist_df["Project"] == selected_project]
    st.dataframe(filtered_df, use_container_width=True)
    csv = filtered_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Matrix as CSV",
        data=csv,
        file_name="traceability_matrix.csv",
        mime="text/csv"
    )
