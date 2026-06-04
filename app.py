"""
app.py — Grade Pilot: AI-powered grading pipeline.

Run with:  streamlit run app.py
"""

import streamlit as st
import json
import os
import time
from pathlib import Path
from dotenv import load_dotenv
from parser import parse_notebook, format_for_claude
from grader import grade_notebook

# Load .env file (picks up ANTHROPIC_API_KEY if it exists)
load_dotenv()

# ─── Config ──────────────────────────────────────────────────────────────

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

st.set_page_config(
    page_title="Grade Pilot",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Session State Defaults ──────────────────────────────────────────────

defaults = {
    "page": "setup",
    "rubric": "",
    "questions": [{"description": "", "points": 10}],
    "reference_solution": "",
    "notebooks": {},        # {filename: {"parsed": {...}, "formatted": "..."}}
    "results": {},          # {filename: grading result dict}
    "review_status": {},    # {filename: "unreviewed" | "approved" | "flagged" | "edited"}
    "edited_results": {},   # {filename: edited copy of result}
    "current_student": 0,
    "api_key": os.getenv("ANTHROPIC_API_KEY", ""),
    "model": "claude-sonnet-4-20250514",
}

for key, val in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = val


# ─── Sidebar ─────────────────────────────────────────────────────────────

def render_sidebar():
    with st.sidebar:
        st.markdown("## 📝 Grade Pilot")
        st.caption("AI Grading Pipeline")
        st.divider()

        pages = {
            "setup": "1️⃣  Assignment Setup",
            "upload": "2️⃣  Upload & Parse",
            "grading": "3️⃣  Grade",
            "review": "4️⃣  Review & Export",
        }

        for key, label in pages.items():
            if st.button(label, key=f"nav_{key}", use_container_width=True):
                st.session_state.page = key
                st.rerun()

        st.divider()

        # Progress summary
        total = len(st.session_state.notebooks)
        graded = len(st.session_state.results)
        approved = sum(
            1 for s in st.session_state.review_status.values()
            if s in ("approved", "edited")
        )
        flagged = sum(
            1 for s in st.session_state.review_status.values()
            if s == "flagged"
        )

        st.markdown("**Progress**")
        if total > 0:
            st.caption(f"Uploaded: {total}")
            st.caption(f"Graded: {graded}/{total}")
            st.caption(f"Approved: {approved}/{total}")
            if flagged:
                st.caption(f"⚠️ Flagged: {flagged}")
            st.progress(approved / total if total > 0 else 0)
        else:
            st.caption("No notebooks uploaded yet.")

        st.divider()
        st.markdown("**Settings**")
        st.session_state.api_key = st.text_input(
            "Anthropic API Key",
            value=st.session_state.api_key,
            type="password",
            help="Your API key. Never shared or stored beyond this session.",
        )
        st.session_state.model = st.selectbox(
            "Model",
            ["claude-sonnet-4-20250514", "claude-haiku-4-5-20251001"],
            index=0,
            help="Sonnet is recommended. Haiku is faster/cheaper but less thorough.",
        )


# ─── Page: Setup ─────────────────────────────────────────────────────────

def page_setup():
    st.header("Assignment Setup")
    st.caption("Define the rubric and questions for this assignment. This is what Claude grades against.")

    st.subheader("Rubric / Requirements")
    st.session_state.rubric = st.text_area(
        "Paste the full assignment description, requirements, and grading criteria.",
        value=st.session_state.rubric,
        height=200,
        placeholder="e.g. In this assignment you will load a dataset, perform EDA, "
                    "build a linear regression model, and interpret the results...",
    )

    st.subheader("Questions / Tasks")
    st.caption("Define each graded question or task with its point value.")

    questions = st.session_state.questions

    for i, q in enumerate(questions):
        col1, col2, col3 = st.columns([5, 1, 0.5])
        with col1:
            questions[i]["description"] = st.text_input(
                f"Q{i+1} Description",
                value=q["description"],
                key=f"q_desc_{i}",
                label_visibility="collapsed",
                placeholder=f"Q{i+1}: Describe the task...",
            )
        with col2:
            questions[i]["points"] = st.number_input(
                f"Q{i+1} Points",
                value=q["points"],
                min_value=1,
                max_value=100,
                key=f"q_pts_{i}",
                label_visibility="collapsed",
            )
        with col3:
            if len(questions) > 1:
                if st.button("✕", key=f"q_del_{i}"):
                    questions.pop(i)
                    st.rerun()

    if st.button("+ Add Question"):
        questions.append({"description": "", "points": 10})
        st.rerun()

    total_pts = sum(q["points"] for q in questions)
    st.caption(f"**Total: {total_pts} points**")

    st.subheader("Reference Solution (Optional)")
    st.session_state.reference_solution = st.text_area(
        "Paste a reference solution or key answers. This helps Claude grade more accurately.",
        value=st.session_state.reference_solution,
        height=150,
        placeholder="Optional — but improves grading accuracy significantly.",
    )

    # Save / Load assignment config
    st.divider()
    col_save, col_load = st.columns(2)
    with col_save:
        if st.button("💾 Save Assignment Config"):
            config = {
                "rubric": st.session_state.rubric,
                "questions": st.session_state.questions,
                "reference_solution": st.session_state.reference_solution,
            }
            config_path = DATA_DIR / "assignment_config.json"
            config_path.write_text(json.dumps(config, indent=2))
            st.success(f"Saved to {config_path}")

    with col_load:
        config_path = DATA_DIR / "assignment_config.json"
        if config_path.exists():
            if st.button("📂 Load Previous Config"):
                config = json.loads(config_path.read_text())
                st.session_state.rubric = config.get("rubric", "")
                st.session_state.questions = config.get("questions", [{"description": "", "points": 10}])
                st.session_state.reference_solution = config.get("reference_solution", "")
                st.rerun()

    st.divider()
    if st.button("Next → Upload & Parse", type="primary"):
        if not st.session_state.rubric.strip():
            st.error("Please enter a rubric before proceeding.")
        elif not any(q["description"].strip() for q in questions):
            st.error("Please define at least one question.")
        else:
            st.session_state.page = "upload"
            st.rerun()


# ─── Page: Upload ────────────────────────────────────────────────────────

def page_upload():
    st.header("Upload & Parse Notebooks")
    st.caption("Upload student .ipynb files. They'll be parsed and prepared for grading.")

    uploaded = st.file_uploader(
        "Upload .ipynb files",
        type=["ipynb"],
        accept_multiple_files=True,
    )

    if uploaded:
        new_count = 0
        errors = []
        for f in uploaded:
            if f.name not in st.session_state.notebooks:
                try:
                    raw = f.read()
                    parsed = parse_notebook(raw)
                    formatted = format_for_claude(parsed)
                    st.session_state.notebooks[f.name] = {
                        "parsed": parsed,
                        "formatted": formatted,
                    }
                    st.session_state.review_status[f.name] = "unreviewed"
                    new_count += 1
                except Exception as e:
                    errors.append((f.name, str(e)))

        if new_count:
            st.success(f"Parsed {new_count} new notebook(s).")
        if errors:
            for name, err in errors:
                st.error(f"Failed to parse {name}: {err}")

    # Show parsed notebooks
    if st.session_state.notebooks:
        st.subheader(f"Loaded Notebooks ({len(st.session_state.notebooks)})")

        for fname, nb_data in st.session_state.notebooks.items():
            parsed = nb_data["parsed"]
            with st.expander(f"📓 {fname} — {parsed['code_cell_count']} code, {parsed['markdown_cell_count']} markdown cells"):
                st.text(nb_data["formatted"][:3000])
                if len(nb_data["formatted"]) > 3000:
                    st.caption("... (truncated for preview)")

        st.divider()

        col1, col2 = st.columns(2)
        with col1:
            if st.button("← Back to Setup"):
                st.session_state.page = "setup"
                st.rerun()
        with col2:
            if st.button("Next → Grade All", type="primary"):
                if not st.session_state.api_key:
                    st.error("Please enter your Anthropic API key in the sidebar.")
                else:
                    st.session_state.page = "grading"
                    st.rerun()


# ─── Page: Grading ───────────────────────────────────────────────────────

def page_grading():
    st.header("Grading in Progress")

    if not st.session_state.api_key:
        st.error("Please enter your Anthropic API key in the sidebar.")
        return

    notebooks = st.session_state.notebooks
    results = st.session_state.results
    rubric = st.session_state.rubric
    questions = st.session_state.questions
    ref = st.session_state.reference_solution

    # Append reference solution to rubric if provided
    full_rubric = rubric
    if ref.strip():
        full_rubric += f"\n\n## Reference Solution / Key Answers\n{ref}"

    to_grade = [fname for fname in notebooks if fname not in results]
    already_graded = [fname for fname in notebooks if fname in results]

    if already_graded:
        st.success(f"{len(already_graded)} notebook(s) already graded.")

    if to_grade:
        st.info(f"{len(to_grade)} notebook(s) to grade.")

        if st.button("🚀 Start Grading", type="primary"):
            progress_bar = st.progress(0)
            status_text = st.empty()

            for i, fname in enumerate(to_grade):
                status_text.text(f"Grading {fname}... ({i+1}/{len(to_grade)})")
                nb_text = notebooks[fname]["formatted"]

                result = grade_notebook(
                    rubric=full_rubric,
                    questions=questions,
                    notebook_text=nb_text,
                    api_key=st.session_state.api_key,
                    model=st.session_state.model,
                )

                st.session_state.results[fname] = result
                st.session_state.edited_results[fname] = json.loads(json.dumps(result))

                if "error" in result:
                    st.warning(f"⚠️ {fname}: {result['error']}")

                progress_bar.progress((i + 1) / len(to_grade))
                time.sleep(0.3)  # small delay to avoid rate limits

            status_text.text("Done!")
            st.success(f"Graded {len(to_grade)} notebooks.")
            st.rerun()
    else:
        st.success("All notebooks have been graded!")

    # Summary table
    if results:
        st.subheader("Results Summary")
        rows = []
        for fname in notebooks:
            if fname in results:
                r = results[fname]
                rows.append({
                    "Student": fname.replace(".ipynb", ""),
                    "Score": f"{r.get('total_score', '?')}/{r.get('max_score', '?')}",
                    "Status": st.session_state.review_status.get(fname, "unreviewed"),
                    "Error": "⚠️" if "error" in r else "✓",
                })
        st.dataframe(rows, use_container_width=True)

        if st.button("Next → Review", type="primary"):
            st.session_state.current_student = 0
            st.session_state.page = "review"
            st.rerun()


# ─── Page: Review ────────────────────────────────────────────────────────

def page_review():
    st.header("Review & Finalize")

    notebooks = st.session_state.notebooks
    results = st.session_state.results

    if not results:
        st.warning("No graded notebooks to review. Go back and grade first.")
        return

    fnames = list(notebooks.keys())
    graded_fnames = [f for f in fnames if f in results]

    if not graded_fnames:
        st.warning("No graded notebooks found.")
        return

    # Student navigation
    idx = st.session_state.current_student
    idx = max(0, min(idx, len(graded_fnames) - 1))
    st.session_state.current_student = idx

    col_prev, col_select, col_next = st.columns([1, 4, 1])
    with col_prev:
        if st.button("← Prev", disabled=(idx == 0)):
            st.session_state.current_student -= 1
            st.rerun()
    with col_select:
        selected = st.selectbox(
            "Student",
            graded_fnames,
            index=idx,
            format_func=lambda x: f"{x.replace('.ipynb', '')} — {st.session_state.review_status.get(x, 'unreviewed')}",
            label_visibility="collapsed",
        )
        if selected != graded_fnames[idx]:
            st.session_state.current_student = graded_fnames.index(selected)
            st.rerun()
    with col_next:
        if st.button("Next →", disabled=(idx == len(graded_fnames) - 1)):
            st.session_state.current_student += 1
            st.rerun()

    fname = graded_fnames[idx]
    st.caption(f"Reviewing {idx + 1} of {len(graded_fnames)}")

    result = st.session_state.edited_results.get(fname, results[fname])
    status = st.session_state.review_status.get(fname, "unreviewed")

    if "error" in result:
        st.error(f"Grading error: {result['error']}")

    # Two-column layout: student code | Claude's feedback
    left, right = st.columns([1, 1])

    with left:
        st.subheader("Student Submission")
        nb_text = notebooks[fname]["formatted"]
        st.code(nb_text, language="python")

    with right:
        st.subheader("Claude's Feedback")

        # Per-question review
        questions_data = result.get("questions", [])
        for qi, q_result in enumerate(questions_data):
            qnum = q_result.get("question", qi + 1)
            max_pts = q_result.get("max", 0)

            with st.expander(f"Q{qnum}: {q_result.get('score', 0)}/{max_pts}", expanded=True):
                new_score = st.number_input(
                    f"Score (Q{qnum})",
                    value=int(q_result.get("score", 0)),
                    min_value=0,
                    max_value=max_pts,
                    key=f"score_{fname}_{qnum}",
                )
                q_result["score"] = new_score

                new_feedback = st.text_area(
                    f"Feedback (Q{qnum})",
                    value=q_result.get("feedback", ""),
                    key=f"fb_{fname}_{qnum}",
                    height=80,
                )
                q_result["feedback"] = new_feedback

                issues = q_result.get("issues", [])
                if issues:
                    st.caption("Issues found:")
                    for issue in issues:
                        st.markdown(f"- {issue}")

        # Recalculate total
        new_total = sum(q.get("score", 0) for q in questions_data)
        result["total_score"] = new_total

        st.divider()

        # Overall score
        st.metric("Total Score", f"{new_total}/{result.get('max_score', 0)}")

        if result.get("overall_notes"):
            st.caption(f"Overall: {result['overall_notes']}")

    # Canvas comment — editable, copy-ready
    st.divider()
    st.subheader("Canvas Comment (copy-paste ready)")

    # Regenerate canvas comment from current scores/feedback
    canvas_lines = []
    for q_result in questions_data:
        qnum = q_result.get("question", "?")
        score = q_result.get("score", 0)
        max_pts = q_result.get("max", 0)
        fb = q_result.get("feedback", "")
        canvas_lines.append(f"Q{qnum}: {score}/{max_pts} — {fb}")
    canvas_lines.append(f"\nTotal: {new_total}/{result.get('max_score', 0)}")
    regenerated_comment = "\n".join(canvas_lines)

    canvas_comment = st.text_area(
        "Edit the comment below, then copy it into Canvas.",
        value=regenerated_comment,
        height=200,
        key=f"canvas_{fname}",
    )
    result["canvas_comment"] = canvas_comment

    # Save edits back
    st.session_state.edited_results[fname] = result

    # Status buttons
    st.divider()
    col_approve, col_flag, col_status = st.columns([1, 1, 2])
    with col_approve:
        if st.button("✅ Approve", type="primary", use_container_width=True):
            st.session_state.review_status[fname] = "approved"
            # Auto-advance to next
            if idx < len(graded_fnames) - 1:
                st.session_state.current_student += 1
            st.rerun()
    with col_flag:
        if st.button("🚩 Flag for Professor", use_container_width=True):
            st.session_state.review_status[fname] = "flagged"
            st.rerun()
    with col_status:
        status_label = st.session_state.review_status.get(fname, "unreviewed")
        color_map = {"unreviewed": "🔘", "approved": "✅", "flagged": "🚩", "edited": "✏️"}
        st.markdown(f"**Status:** {color_map.get(status_label, '?')} {status_label}")

    # Export section
    st.divider()
    st.subheader("Export All Results")

    if st.button("📋 Export Grades as JSON"):
        export = {}
        for f in graded_fnames:
            r = st.session_state.edited_results.get(f, results.get(f, {}))
            export[f.replace(".ipynb", "")] = {
                "total_score": r.get("total_score"),
                "max_score": r.get("max_score"),
                "canvas_comment": r.get("canvas_comment", ""),
                "status": st.session_state.review_status.get(f, "unreviewed"),
            }

        export_path = DATA_DIR / "grades_export.json"
        export_path.write_text(json.dumps(export, indent=2))
        st.success(f"Exported to {export_path}")
        st.json(export)


# ─── Main ────────────────────────────────────────────────────────────────

def main():
    render_sidebar()

    page = st.session_state.page
    if page == "setup":
        page_setup()
    elif page == "upload":
        page_upload()
    elif page == "grading":
        page_grading()
    elif page == "review":
        page_review()


if __name__ == "__main__":
    main()
