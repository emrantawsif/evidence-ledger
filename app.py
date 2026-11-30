"""
Evidence Ledger: the Streamlit app.

Run locally with ``streamlit run app.py``. The app has two parts. Before the
interviews, the founder checks the questions they plan to ask. After the
interviews, the founder walks through seven steps: choose the interviews,
record beliefs (human checkpoint 1), run the analysis, decide on every theme
(human checkpoint 2), compare the beliefs with the evidence, decide what to do
next (human checkpoint 3) and build the report.
"""

import datetime
import html
import json
import re
import time
from typing import Dict, List, Optional, Tuple

import streamlit
import streamlit.components.v1

from evidence_ledger import app_support
from evidence_ledger import idea_decision
from evidence_ledger import interview_quality
from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import question_review
from evidence_ledger import schemas
from evidence_ledger import segments


PREPARE_MODE_LABEL = "Prepare interviews"
ANALYSE_MODE_LABEL = "Analyse interviews"
SAMPLE_SOURCE_LABEL = "Use the 10 sample interviews (synthetic)"
UPLOAD_SOURCE_LABEL = "Upload my own transcripts"
UPLOAD_FILE_TYPES = ["txt", "vtt", "srt", "docx", "md"]
MAXIMUM_BELIEFS = 3
QUOTES_SHOWN_PER_THEME = 4
SUMMARY_FRAME_HEIGHT = 900
MINIMUM_REASON_WORDS = 3
STEP_TITLES = ["Interviews", "Your beliefs", "Analysis", "Theme decisions", "Beliefs and evidence", "Next step", "Report"]
DECISION_LABELS = {
    "Accept": "accept",
    "Needs more evidence": "needs_more_evidence",
    "Reject": "reject",
    "Merge into another theme": "merge"
}
DECISION_BADGES = {
    "accept": ":green-badge[:material/check: Accepted]",
    "needs_more_evidence": ":orange-badge[:material/help: Needs more evidence]",
    "reject": ":gray-badge[:material/close: Rejected]",
    "merge": ":blue-badge[:material/merge: Merged]"
}
DECISION_TEXTS = {"accept": "accepted", "needs_more_evidence": "needs more evidence", "reject": "rejected", "merge": "merged"}
STRENGTH_DISPLAY = {
    "strong": ":green-badge[:material/check_circle: Strong evidence]",
    "moderate": ":orange-badge[:material/adjust: Moderate evidence]",
    "weak": ":red-badge[:material/error: Weak evidence]"
}
VERDICT_DISPLAY = {
    "supported": ":green-badge[Supported by the evidence]",
    "contradicted": ":red-badge[Contradicted by the evidence]",
    "mixed": ":orange-badge[Evidence on both sides]",
    "unclear": ":gray-badge[Unclear: only weak evidence either way]",
    "no_evidence": ":gray-badge[Not addressed in the interviews]"
}
SEVERITY_DISPLAY = {
    "fix": ":red-badge[Fix]",
    "consider": ":orange-badge[Consider]",
    "fine": ":green-badge[Fine]"
}
QUESTION_ISSUE_LABELS = {
    "leading": "suggests the answer",
    "hypothetical": "asks about the future",
    "pitch": "pitches the idea",
    "double": "two questions in one",
    "closed": "invites a yes or no",
    "vague": "too general",
    "none": ""
}
HEAT_STEPS = [
    (0.0, "#f2efe7", "#5d6472"),
    (0.25, "#cde2fb", "#1d2330"),
    (0.5, "#86b6ef", "#1d2330"),
    (0.75, "#256abf", "#ffffff"),
    (1.0, "#104281", "#ffffff")
]
TRANSCRIPT_FORMAT_EXAMPLE = """Interview: 01
Interviewee: Full Name
Role: Freelance designer
Segment: Designers
---
Interviewer: Tell me about the last time a client paid late.
Fullname: It was in March..."""
PAGE_STYLES = """
<style>
.el-steps { display: flex; flex-wrap: wrap; gap: 6px; margin: 0.1rem 0 0.4rem; padding: 0; list-style: none; }
.el-steps li { display: flex; align-items: center; gap: 6px; padding: 3px 10px 3px 3px; border: 1px solid #e2ddd1;
               border-radius: 999px; font-size: 0.8rem; color: #5d6472; background: #fbfaf6; margin: 0; }
.el-steps .el-step-number { display: inline-flex; width: 20px; height: 20px; border-radius: 50%; align-items: center;
                            justify-content: center; font-size: 0.7rem; font-weight: 600; background: #ece8de; color: #5d6472; }
.el-steps li.is-done { color: #1d2330; }
.el-steps li.is-done .el-step-number { background: #2f7d4f; color: #ffffff; }
.el-steps li.is-current { border-color: #1d4e89; color: #1d4e89; font-weight: 600; }
.el-steps li.is-current .el-step-number { background: #1d4e89; color: #ffffff; }
.el-grid { border-collapse: separate; border-spacing: 3px; width: 100%; font-size: 0.84rem; margin-bottom: 0.25rem; }
.el-grid th { font-weight: 600; text-align: center; padding: 4px; color: #1d2330; vertical-align: bottom; }
.el-grid th.el-theme-head { text-align: left; }
.el-grid td { text-align: center; padding: 8px 4px; border-radius: 5px; line-height: 1.25; }
.el-grid td.el-theme { text-align: left; background: transparent; padding-left: 0; color: #1d2330; }
.el-grid td small { display: block; font-size: 0.7rem; }
.el-grid-legend { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 0.75rem; color: #5d6472; margin: 0.25rem 0 0.75rem; }
.el-grid-legend span.el-swatch { display: inline-block; width: 14px; height: 14px; border-radius: 3px; vertical-align: -2px; margin-right: 4px; }
[data-testid="stMarkdownContainer"] blockquote { border-left: 3px solid #d6cfbf; margin: 0.35rem 0 0.15rem; padding: 0.1rem 0 0.1rem 0.9rem; opacity: 1; }
[data-testid="stMarkdownContainer"] blockquote p { color: #1d2330; }
[data-testid="stMarkdownContainer"] blockquote + p { font-size: 0.8rem; color: #5d6472; margin-bottom: 0.8rem; }
[data-testid="stMainBlockContainer"] { max-width: 74rem; padding-top: 3.2rem; }
[data-testid="stElementContainer"]:has(.el-steps) { position: sticky; top: 3.4rem; z-index: 90; background: #fbfaf6; padding: 0.4rem 0 0.2rem; border-bottom: 1px solid #ece8de; }
.el-steps a { color: inherit; text-decoration: none; display: flex; align-items: center; gap: 6px; }
.el-steps li:hover { border-color: #1d4e89; }
h2[id^="step-"], h3[id^="card-"] { scroll-margin-top: 7.5rem; }
.el-overview { width: 100%; border-collapse: collapse; font-size: 0.88rem; margin: 0.1rem 0 1rem; }
.el-overview th { text-align: left; font-weight: 600; font-size: 0.75rem; color: #5d6472; text-transform: uppercase; letter-spacing: 0.04em;
                  padding: 6px 12px 6px 0; border: 0; border-bottom: 1px solid #d9d4c7; background: transparent; white-space: nowrap; }
.el-overview td { padding: 8px 12px 8px 0; border: 0; border-bottom: 1px solid #ece8de; vertical-align: top; line-height: 1.35; color: #1d2330; }
.el-overview .el-number { text-align: right; white-space: nowrap; }
.el-overview a { color: #1d4e89; font-weight: 600; text-decoration: none; white-space: nowrap; margin-right: 4px; }
.el-overview a:hover { text-decoration: underline; }
.el-pill { display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: 0.78rem; white-space: nowrap; }
.el-pill-strong, .el-pill-accept { background: #e2f0e5; color: #1e6b34; }
.el-pill-moderate, .el-pill-needs_more_evidence { background: #fbecd8; color: #8a4b12; }
.el-pill-weak { background: #f8e2df; color: #9b2c22; }
.el-pill-reject { background: #ebeae6; color: #4a4f59; }
.el-pill-merge { background: #e1ebf6; color: #1d4e89; }
.el-pill-open { color: #8b919c; border: 1px dashed #c9c4b8; }
iframe[data-testid="stIFrame"] { border: 1px solid #e2ddd1; border-radius: 6px; }
.el-table-scroll { overflow-x: auto; }
@media (max-width: 640px) {
  [data-testid="stElementContainer"]:has(.el-steps) { position: static; }
  h2[id^="step-"], h3[id^="card-"] { scroll-margin-top: 4rem; }
  .el-overview th { white-space: normal; }
}
.el-lead { font-size: 1.15rem; color: #3b4252; margin: -0.4rem 0 0.6rem; }
.el-mode-note { color: #3b4252; margin: 0.2rem 0 0.4rem; }
</style>
"""



def current_timestamp() -> str:
    """
    Return the current UTC time in a readable form with seconds.
    """

    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")



def initialise_session_state():
    """
    Create every session value the app relies on, once per browser session.
    """

    default_values = {
        "interviews": None,
        "interview_errors": [],
        "loaded_source": None,
        "upload_signature": None,
        "upload_drafts": [],
        "upload_read_errors": [],
        "beliefs": None,
        "analysis_result": None,
        "analysis_seconds": None,
        "decision_times": {},
        "comparison": None,
        "comparison_signature": None,
        "chosen_idea_decision": None,
        "report_outputs": None,
        "report_generated_at": None,
        "question_check": None
    }

    for state_key, default_value in default_values.items():
        if state_key not in streamlit.session_state:
            streamlit.session_state[state_key] = default_value



def start_over():
    """
    Clear the whole session so the founder can begin again.
    """

    for state_key in list(streamlit.session_state.keys()):
        del streamlit.session_state[state_key]



def fill_sample_beliefs():
    """
    Copy the sample founder's idea and beliefs into the input fields.
    """

    venture_idea, belief_texts = app_support.load_sample_beliefs()
    streamlit.session_state["venture_idea_input"] = venture_idea
    for belief_number in range(1, MAXIMUM_BELIEFS + 1):
        streamlit.session_state[f"belief_{belief_number}"] = belief_texts[belief_number - 1] if belief_number <= len(belief_texts) else ""



def copy_prepared_beliefs():
    """
    Copy the beliefs typed for the question check into the first checkpoint.
    """

    for belief_number in range(1, MAXIMUM_BELIEFS + 1):
        streamlit.session_state[f"belief_{belief_number}"] = streamlit.session_state.get(f"prepare_belief_{belief_number}", "")



def fill_sample_questions():
    """
    Copy the sample founder's beliefs and planned questions into the question check.
    """

    sample_founder = app_support.load_sample_founder()
    for belief_number in range(1, MAXIMUM_BELIEFS + 1):
        belief_texts = sample_founder["beliefs"]
        streamlit.session_state[f"prepare_belief_{belief_number}"] = belief_texts[belief_number - 1] if belief_number <= len(belief_texts) else ""
    streamlit.session_state["prepare_questions"] = "\n".join(sample_founder["planned_questions"])
    streamlit.session_state["question_check"] = None



def record_beliefs():
    """
    Record the typed beliefs with a time stamp, which locks them for the rest of the session.
    """

    belief_texts = [streamlit.session_state.get(f"belief_{belief_number}", "") for belief_number in range(1, MAXIMUM_BELIEFS + 1)]
    beliefs = app_support.build_beliefs(belief_texts = belief_texts, recorded_at = current_timestamp())

    if beliefs:
        streamlit.session_state["beliefs"] = beliefs



def unlock_beliefs():
    """
    Allow the beliefs to be changed again, which is only offered before the analysis.
    """

    streamlit.session_state["beliefs"] = None



def record_decision_time(theme_identifier: str):
    """
    Remember when the founder last changed a decision, for the decision log.
    """

    streamlit.session_state["decision_times"][theme_identifier] = current_timestamp()



def unlock_idea_decision():
    """
    Allow the decision on the idea to be changed.
    """

    streamlit.session_state["chosen_idea_decision"] = None
    streamlit.session_state["report_outputs"] = None



def build_client(client_parameters: dict, api_key_override: str):
    """
    Build the language-model client, writing replies to disk only for the synthetic sample.
    """

    return app_support.build_language_model_client(
        client_parameters = app_support.add_privacy_settings(client_parameters = client_parameters, loaded_source = streamlit.session_state["loaded_source"]),
        api_key = api_key_override
    )



def render_sidebar() -> Tuple[dict, str]:
    """
    Show the model settings, the API key status and the project notes.

    Returns
    -------
    tuple of (dict, str)
        The client parameters chosen in the sidebar, and an API key typed for
        this session (empty if none).
    """

    default_parameters = language_model.LanguageModelClient().client_parameters

    with streamlit.sidebar:
        streamlit.header("Evidence Ledger")
        streamlit.caption("Helps founders plan customer interviews and analyse them.")

        if app_support.is_fake_model_enabled():
            streamlit.warning("Development mode: a fake model answers every step. The output is not real AI analysis.")

        api_key_override = streamlit.text_input(
            "Your own Groq API key (optional)",
            type = "password",
            key = "api_key_override",
            help = "Used only in this browser session and never stored. Free keys: console.groq.com/keys"
        )

        with streamlit.expander("Model settings"):
            base_url = streamlit.text_input("Endpoint (OpenAI-compatible)", value = default_parameters["base_url"], key = "base_url")
            primary_model = streamlit.text_input("Primary model", value = default_parameters["primary_model"], key = "primary_model")
            fallback_text = streamlit.text_input("Fallback models, comma-separated", value = ", ".join(default_parameters["fallback_models"]), key = "fallback_models")
            extraction_model = streamlit.text_input(
                "Smaller model for the per-interview step (optional)",
                value = (default_parameters["step_models"].get("extraction") or [""])[0],
                key = "extraction_model",
                help = "Reading one interview at a time is a simpler task, so a smaller free model saves the larger model's daily quota."
            )
            is_key_not_needed = streamlit.checkbox("This endpoint needs no API key (for example a local Ollama)", key = "is_key_not_needed")
            streamlit.caption("Only free models are allowed: open-weight models or free tiers.")

        client_parameters = {
            "base_url": base_url.strip() or default_parameters["base_url"],
            "primary_model": primary_model.strip() or default_parameters["primary_model"],
            "fallback_models": [model_name.strip() for model_name in fallback_text.split(",") if model_name.strip()],
            "step_models": {"extraction": [extraction_model.strip()]} if extraction_model.strip() else {},
            "is_api_key_required": not is_key_not_needed
        }

        has_model_access = True
        if not app_support.is_fake_model_enabled():
            language_model_client = app_support.build_language_model_client(client_parameters = client_parameters, api_key = api_key_override)
            has_model_access = language_model_client.has_api_key()
            if has_model_access:
                streamlit.success("Model access is ready.")
            else:
                streamlit.info("No API key is set. The sample can be replayed from a recorded run. Add a free Groq key above to analyse anything else.")
        streamlit.session_state["has_model_access"] = has_model_access

        streamlit.divider()
        streamlit.button("Start over", key = "start_over", on_click = start_over)
        streamlit.caption(
            "Built for the AI Agents for Founders Challenge (HETIC 2026). Runs only on free models. "
            "The code, tests and sample interviews were written with the help of Claude Code (Anthropic), as declared in the AI Disclosure Statement."
        )

    return client_parameters, api_key_override



def render_introduction() -> str:
    """
    Explain the two parts of the app and let the founder choose one.

    Returns
    -------
    str
        The chosen part.
    """

    streamlit.title("Evidence Ledger")
    streamlit.markdown(
        "<p class=\"el-lead\">Helps founders plan customer interviews and analyse them. The founder decides at three checkpoints.</p>",
        unsafe_allow_html = True
    )

    chosen_mode = streamlit.segmented_control(
        "What do you want to do?",
        [PREPARE_MODE_LABEL, ANALYSE_MODE_LABEL],
        default = ANALYSE_MODE_LABEL,
        required = True,
        key = "app_mode"
    )

    mode_notes = {
        PREPARE_MODE_LABEL: (
            "Before the interviews: paste the questions you plan to ask. The check flags questions that suggest the answer, "
            "ask about the future or pitch your idea, and shows which of your beliefs no question tests."
        ),
        ANALYSE_MODE_LABEL: (
            "After the interviews: the agent pulls quotes from the transcripts, checks each one word for word, groups them into "
            "themes and looks for evidence against each theme. You decide on every theme and on what to do next."
        )
    }
    streamlit.markdown(f"<p class=\"el-mode-note\">{html.escape(mode_notes[chosen_mode])}</p>", unsafe_allow_html = True)

    if not streamlit.session_state.get("has_model_access", True):
        streamlit.caption(
            "The sample works without an API key. To analyse your own interviews, add a free Groq key under the settings "
            "in the sidebar (the arrow at the top left)."
        )

    return chosen_mode



def render_prepare_mode(client_parameters: dict, api_key_override: str):
    """
    The question check before the interviews.
    """

    streamlit.header("Check your interview questions")
    streamlit.markdown(
        "Paste the questions you plan to ask, one per line. Add the beliefs you want the interviews to test, "
        "so the check can tell you which of them no question covers."
    )
    streamlit.button("Fill in the sample founder's questions", key = "use_sample_questions", on_click = fill_sample_questions)

    belief_columns = streamlit.columns(MAXIMUM_BELIEFS)
    for belief_number in range(1, MAXIMUM_BELIEFS + 1):
        belief_columns[belief_number - 1].text_area(
            f"Belief {belief_number} (optional)",
            key = f"prepare_belief_{belief_number}",
            height = 90,
            placeholder = "For example: Freelancers' biggest pain is chasing late payments." if belief_number == 1 else ""
        )

    streamlit.text_area("Your questions, one per line", key = "prepare_questions", height = 240)
    question_texts = question_review.split_question_text(question_text = streamlit.session_state.get("prepare_questions", ""))

    if streamlit.button("Check my questions", key = "check_questions", type = "primary", disabled = not question_texts):
        belief_texts = [streamlit.session_state.get(f"prepare_belief_{belief_number}", "") for belief_number in range(1, MAXIMUM_BELIEFS + 1)]
        beliefs = app_support.build_beliefs(belief_texts = belief_texts, recorded_at = current_timestamp())

        # only the sample founder's own list may be written to the disk cache; a founder's real questions are not
        sample_founder = app_support.load_sample_founder()
        is_sample_list = question_texts == sample_founder["planned_questions"] and [belief.text for belief in beliefs] == sample_founder["beliefs"]
        language_model_client = app_support.build_language_model_client(
            client_parameters = app_support.add_privacy_settings(client_parameters = client_parameters, loaded_source = "sample" if is_sample_list else "upload"),
            api_key = api_key_override
        )
        question_reviewer = question_review.QuestionReviewer(language_model_client = language_model_client)
        with streamlit.spinner("Checking your questions"):
            streamlit.session_state["question_check"] = question_reviewer.review_questions(question_texts = question_texts, beliefs = beliefs)
            streamlit.session_state["question_check_beliefs"] = beliefs
            streamlit.session_state["question_check_is_sample"] = is_sample_list

    question_check = streamlit.session_state["question_check"]
    if question_check is None:
        return

    render_question_check(question_check = question_check, beliefs = streamlit.session_state.get("question_check_beliefs", []))



def render_question_check(question_check: schemas.QuestionReview, beliefs: List[schemas.Belief]):
    """
    Show the outcome of the question check: the figures, each question, coverage and a revised list.
    """

    fix_count = sum(reviewed_question.severity == "fix" for reviewed_question in question_check.questions)
    consider_count = sum(reviewed_question.severity == "consider" for reviewed_question in question_check.questions)

    metric_columns = streamlit.columns(4)
    metric_columns[0].metric("Questions", len(question_check.questions))
    metric_columns[1].metric("To fix", fix_count)
    metric_columns[2].metric("To consider", consider_count)
    metric_columns[3].metric("Beliefs tested", f"{len(question_check.tested_belief_identifiers)} of {len(beliefs)}" if beliefs else "none given")

    coverage_parts = []
    for topic in ["past_behaviour", "current_practice", "spending"]:
        topic_label = question_review.TOPIC_LABELS[topic]
        question_count = question_check.topic_counts.get(topic, 0)
        if question_count:
            coverage_parts.append(f":green-badge[:material/check: {topic_label}: {question_count}]")
        else:
            coverage_parts.append(f":orange-badge[:material/close: {topic_label}: none]")
    streamlit.markdown("**What the questions ask about.** " + " ".join(coverage_parts))
    if question_check.missing_topics:
        streamlit.caption(
            "Questions about specific past events, what people do today and what they already spend give the most reliable answers. "
            "Opinions and predictions about the future are easy to give and often wrong."
        )

    belief_by_identifier = {belief.belief_identifier: belief for belief in beliefs}
    for suggestion in question_check.untested_belief_suggestions:
        belief = belief_by_identifier.get(suggestion.belief_identifier)
        with streamlit.container(border = True):
            streamlit.markdown(
                f":orange-badge[No question tests {suggestion.belief_identifier}] "
                + (f"\"{app_support.escape_markdown(belief.text)}\"" if belief else "")
            )
            streamlit.markdown(f"A question that would test it without leading: **{app_support.escape_markdown(suggestion.question)}**")

    # the questions to fix come first; questions that look fine are folded away, so the founder's attention goes where it is needed
    questions_by_severity = {severity: [reviewed_question for reviewed_question in question_check.questions if reviewed_question.severity == severity] for severity in ("fix", "consider", "fine")}
    severity_headings = {"fix": "To fix", "consider": "To consider"}
    for severity in ("fix", "consider"):
        if not questions_by_severity[severity]:
            continue
        streamlit.subheader(f"{severity_headings[severity]} ({len(questions_by_severity[severity])})")
        question_columns = streamlit.columns(2, gap = "medium")
        for question_index, reviewed_question in enumerate(questions_by_severity[severity]):
            with question_columns[question_index % 2]:
                render_reviewed_question(reviewed_question = reviewed_question)

    if questions_by_severity["fine"]:
        with streamlit.expander(f"Questions that look fine ({len(questions_by_severity['fine'])})"):
            for reviewed_question in questions_by_severity["fine"]:
                render_reviewed_question(reviewed_question = reviewed_question)

    revised_questions = [
        reviewed_question.neutral_rewrite if reviewed_question.severity == "fix" and reviewed_question.neutral_rewrite else reviewed_question.question_text
        for reviewed_question in question_check.questions
    ]
    revised_questions += [suggestion.question for suggestion in question_check.untested_belief_suggestions]
    # two flawed questions can share a rewrite, which should appear only once
    revised_questions = list(dict.fromkeys(revised_questions))
    streamlit.subheader("Your revised list")
    streamlit.caption("Questions marked Fix are replaced by their suggested version, and a question is added for each untested belief. Edit it to fit your own words.")
    streamlit.code("\n".join(revised_questions), language = None)

    for note in question_check.notes:
        streamlit.caption(app_support.escape_markdown(note))
    trace_summary = app_support.summarise_trace(trace = question_check.trace)
    if trace_summary["call_count"]:
        replay_text = " (replayed from a recorded run)" if trace_summary["live_call_count"] == 0 else ""
        streamlit.caption(
            f"{trace_summary['call_count']} model call{replay_text}: {trace_summary['prompt_tokens']:,} prompt tokens, "
            f"{trace_summary['completion_tokens']:,} completion tokens."
        )



def render_reviewed_question(reviewed_question: schemas.ReviewedQuestion):
    """
    Show one checked question with its issue, what it asks about and a neutral version.
    """

    with streamlit.container(border = True):
        issue_label = QUESTION_ISSUE_LABELS[reviewed_question.issue]
        streamlit.markdown(
            f"{SEVERITY_DISPLAY[reviewed_question.severity]}"
            + (f" {issue_label}" if issue_label else "")
            + f"  \n**{reviewed_question.question_number}. {app_support.escape_markdown(reviewed_question.question_text)}**"
        )
        detail_parts = [f"About: {question_review.TOPIC_LABELS[reviewed_question.topic]}"]
        if reviewed_question.belief_identifiers:
            detail_parts.append(f"tests {', '.join(reviewed_question.belief_identifiers)}")
        if reviewed_question.reason:
            detail_parts.append(reviewed_question.reason)
        streamlit.caption(" · ".join(app_support.escape_markdown(part) for part in detail_parts))
        if reviewed_question.neutral_rewrite:
            streamlit.markdown(f"Try instead: *{app_support.escape_markdown(reviewed_question.neutral_rewrite)}*")



def compute_step_states() -> List[str]:
    """
    Return the state of each analysis step: ``"done"``, ``"current"`` or ``"later"``.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    decisions = collect_decisions(analysis_result = analysis_result) if analysis_result is not None else {}
    is_done = [
        bool(streamlit.session_state["interviews"]),
        streamlit.session_state["beliefs"] is not None,
        analysis_result is not None,
        analysis_result is not None and len(decisions) == len(analysis_result.themes),
        streamlit.session_state["comparison"] is not None and not is_comparison_stale(analysis_result = analysis_result),
        streamlit.session_state["chosen_idea_decision"] is not None,
        streamlit.session_state["report_outputs"] is not None
    ]

    step_states = []
    has_current = False
    for step_done in is_done:
        if step_done:
            step_states.append("done")
        elif not has_current:
            step_states.append("current")
            has_current = True
        else:
            step_states.append("later")

    return step_states



def render_step_tracker():
    """
    Show where the founder is in the seven analysis steps.
    """

    step_items = []
    for step_number, (step_title, step_state) in enumerate(zip(STEP_TITLES, compute_step_states()), start = 1):
        state_class = {"done": "is-done", "current": "is-current", "later": ""}[step_state]
        # each step links to its section, so the tracker doubles as a table of contents
        step_items.append(
            f"<li class=\"{state_class}\"><a href=\"#step-{step_number}\"><span class=\"el-step-number\">{step_number}</span>"
            f"{html.escape(step_title)}</a></li>"
        )

    streamlit.markdown("<ul class=\"el-steps\">" + "".join(step_items) + "</ul>", unsafe_allow_html = True)



def render_interview_step():
    """
    Step 1: choose the sample interviews or upload transcripts, then show what the AI will see.
    """

    streamlit.header("1. Interviews", anchor = "step-1")
    is_locked = streamlit.session_state["analysis_result"] is not None

    source_label = streamlit.radio(
        "Which interviews should the agent read?",
        [SAMPLE_SOURCE_LABEL, UPLOAD_SOURCE_LABEL],
        key = "interview_source",
        horizontal = True,
        disabled = is_locked
    )

    if source_label == SAMPLE_SOURCE_LABEL:
        if streamlit.session_state["loaded_source"] != "sample" and not is_locked:
            streamlit.session_state["interviews"] = app_support.load_sample_interviews()
            streamlit.session_state["interview_errors"] = []
            streamlit.session_state["loaded_source"] = "sample"
        streamlit.caption("Ten fictional freelancers talk to a founder who wants to build a tool that chases late invoices.")
    else:
        render_upload_area(is_locked = is_locked)

    for error_message in streamlit.session_state["interview_errors"]:
        streamlit.warning(error_message)

    interviews = streamlit.session_state["interviews"]
    if not interviews:
        return

    streamlit.dataframe(
        [
            {
                "Interview": interview.interview_identifier,
                "Customer group": interview.segment,
                "Role": interview.role,
                "Turns": len(interview.turns),
                "Personal details removed": interview.redaction_count
            }
            for interview in interviews
        ],
        hide_index = True
    )

    with streamlit.expander("See exactly what the AI will read"):
        interview_identifiers = [interview.interview_identifier for interview in interviews]
        chosen_identifier = streamlit.selectbox("Interview", interview_identifiers, key = "preview_interview")
        chosen_interview = next(interview for interview in interviews if interview.interview_identifier == chosen_identifier)
        streamlit.text("\n".join(f"[{turn.turn_identifier}] {turn.speaker_role.capitalize()}: {turn.text}" for turn in chosen_interview.turns))



def render_upload_area(is_locked: bool):
    """
    Read uploaded transcripts and ask the founder who is who in each one.
    """

    uploaded_files = streamlit.file_uploader(
        "Transcript files: Zoom, Teams or Google Meet captions (.vtt, .srt), Otter or plain text exports (.txt), Word documents (.docx)",
        type = UPLOAD_FILE_TYPES,
        accept_multiple_files = True,
        key = "uploaded_files",
        disabled = is_locked
    )
    with streamlit.expander("What the files need"):
        streamlit.markdown(
            "One interview per file. Each turn needs the speaker's name, as transcripts from Zoom, Teams, Google Meet and Otter have, "
            "for example `Lena Hoffmann: I send invoices by hand.` After uploading, you say which speaker is you and which customer group "
            "each interviewee belongs to. Files in Evidence Ledger's own format, with a header like this, are read without questions:"
        )
        streamlit.code(TRANSCRIPT_FORMAT_EXAMPLE, language = None)
        streamlit.caption(
            "Speakers' names, the names you list, e-mail addresses, phone numbers and links are removed before any AI step. "
            "Long interviews are read in parts so that each request fits the free tier's limits."
        )

    pasted_text = streamlit.text_area(
        "Or paste one transcript here",
        key = "pasted_transcript",
        height = 140,
        disabled = is_locked,
        placeholder = "Lena Hoffmann: I sent the invoice the same day...\nEmran: What happened in between?",
        help = "Each line or block needs the speaker's name, as in the files above."
    )

    if is_locked:
        return

    streamlit.session_state["loaded_source"] = "upload"
    uploaded_transcripts = [(uploaded_file.name, uploaded_file.getvalue()) for uploaded_file in uploaded_files or []]
    if pasted_text.strip():
        uploaded_transcripts.append(("Pasted transcript", pasted_text.encode("utf-8")))

    if not uploaded_transcripts:
        streamlit.session_state["interviews"] = None
        streamlit.session_state["interview_errors"] = []
        return

    upload_signature = tuple((file_name, len(file_bytes), hash(file_bytes)) for file_name, file_bytes in uploaded_transcripts)
    if upload_signature != streamlit.session_state["upload_signature"]:
        drafts, read_errors = app_support.prepare_uploaded_transcripts(uploaded_transcripts = uploaded_transcripts)
        streamlit.session_state["upload_drafts"] = drafts
        streamlit.session_state["upload_read_errors"] = read_errors
        streamlit.session_state["upload_signature"] = upload_signature

    speaker_mappings = {}
    drafts_to_map = [draft for draft in streamlit.session_state["upload_drafts"] if draft.interview is None]
    if drafts_to_map:
        streamlit.markdown("**Who is who in each transcript?**")
    for draft in drafts_to_map:
        speaker_names = list(draft.speaker_turn_counts)
        with streamlit.container(border = True):
            streamlit.markdown(
                f"**{app_support.escape_markdown(draft.file_name)}** · {app_support.escape_markdown(draft.detected_format)} · "
                + ", ".join(f"{app_support.escape_markdown(speaker_name)} ({turn_count} turns)" for speaker_name, turn_count in draft.speaker_turn_counts.items())
            )
            mapping_columns = streamlit.columns([1.3, 1, 1])
            interviewer_names = mapping_columns[0].multiselect(
                "Who asked the questions?",
                speaker_names,
                default = [draft.guessed_interviewer] if draft.guessed_interviewer in speaker_names else [],
                key = f"map_interviewers::{draft.file_name}",
                help = "Our guess is the speaker who asks the most questions."
            )
            segment = mapping_columns[1].text_input("Customer group", key = f"map_segment::{draft.file_name}", placeholder = "for example Designers")
            role = mapping_columns[2].text_input("Role (optional)", key = f"map_role::{draft.file_name}")
            other_names_text = streamlit.text_input(
                "Other names mentioned in the conversation, to remove (optional, comma-separated)",
                key = f"map_other_names::{draft.file_name}"
            )
        speaker_mappings[draft.file_name] = {
            "interviewer_names": interviewer_names,
            "segment": segment,
            "role": role,
            "other_names": [name.strip() for name in other_names_text.split(",") if name.strip()]
        }

    interviews, mapping_errors = app_support.build_uploaded_interviews(drafts = streamlit.session_state["upload_drafts"], speaker_mappings = speaker_mappings)
    streamlit.session_state["interviews"] = interviews or None
    streamlit.session_state["interview_errors"] = streamlit.session_state["upload_read_errors"] + mapping_errors



def render_belief_step():
    """
    Step 2, human checkpoint 1: record beliefs before the agent reads anything.
    """

    streamlit.header("2. Your beliefs (checkpoint 1)", anchor = "step-2")
    streamlit.markdown(
        "Before the agent reads anything, write down what you expect your customers to say. "
        "Your beliefs are locked once recorded, and the analysis never sees them. "
        "Later you will see whether the evidence supports them."
    )

    beliefs = streamlit.session_state["beliefs"]
    is_recorded = beliefs is not None
    is_analysed = streamlit.session_state["analysis_result"] is not None

    if not is_recorded:
        button_columns = streamlit.columns(2)
        if streamlit.session_state["loaded_source"] == "sample":
            button_columns[0].button("Fill in the sample founder's beliefs", key = "use_sample_beliefs", on_click = fill_sample_beliefs)
        has_prepared_beliefs = any(streamlit.session_state.get(f"prepare_belief_{belief_number}", "").strip() for belief_number in range(1, MAXIMUM_BELIEFS + 1))
        if has_prepared_beliefs:
            button_columns[1].button("Use the beliefs from the question check", key = "use_prepared_beliefs", on_click = copy_prepared_beliefs)

    streamlit.text_input("Your venture idea (optional)", key = "venture_idea_input", disabled = is_recorded)
    for belief_number in range(1, MAXIMUM_BELIEFS + 1):
        streamlit.text_input(
            f"Belief {belief_number}" + (" (required)" if belief_number == 1 else " (optional)"),
            key = f"belief_{belief_number}",
            disabled = is_recorded,
            placeholder = "For example: Freelancers' biggest pain is chasing late payments." if belief_number == 1 else ""
        )

    if not is_recorded:
        has_belief_text = any(streamlit.session_state.get(f"belief_{belief_number}", "").strip() for belief_number in range(1, MAXIMUM_BELIEFS + 1))
        streamlit.button("Record my beliefs", key = "record_beliefs", type = "primary", on_click = record_beliefs, disabled = not has_belief_text)
        return

    streamlit.success(f"{len(beliefs)} belief{'s' if len(beliefs) != 1 else ''} recorded at {beliefs[0].recorded_at}. They stay fixed so the comparison is fair.")
    if not is_analysed:
        streamlit.button("Change my beliefs", key = "change_beliefs", on_click = unlock_beliefs)



def render_analysis_step(client_parameters: dict, api_key_override: str):
    """
    Step 3: run the analysis, then show what it found, by customer group, in commitments and in the interviews themselves.
    """

    streamlit.header("3. Analysis", anchor = "step-3")
    has_beliefs = streamlit.session_state["beliefs"] is not None
    analysis_result = streamlit.session_state["analysis_result"]

    if not has_beliefs:
        streamlit.info("Record at least one belief first. The analysis only starts after your beliefs are locked.")

    if analysis_result is None:
        is_clicked = streamlit.button("Run the analysis", key = "run_analysis", type = "primary", disabled = not has_beliefs)
        if is_clicked:
            run_analysis(client_parameters = client_parameters, api_key_override = api_key_override)
        return

    evidence = analysis_result.evidence
    verified_count = sum(evidence_item.is_verified for evidence_item in evidence)
    segment_analysis = segments.SegmentAnalyser().analyse(analysis_result = analysis_result)
    trace_summary = app_support.summarise_trace(trace = analysis_result.trace)
    # a run whose every reply came from the stored recording took no model time, which "0 s" would hide
    is_replayed = bool(analysis_result.trace) and trace_summary["live_call_count"] == 0

    # the run-time column is widest so that "replayed" is not cut off
    metric_columns = streamlit.columns([1, 1.2, 0.8, 1.1, 1.3])
    metric_columns[0].metric("Interviews", len(analysis_result.interviews))
    metric_columns[1].metric("Quotes verified", f"{verified_count} of {len(evidence)}")
    metric_columns[2].metric("Themes", len(analysis_result.themes))
    metric_columns[3].metric("Commitments", len(segment_analysis.commitment_identifiers))
    metric_columns[4].metric(
        "Run time",
        "replayed" if is_replayed else f"{streamlit.session_state['analysis_seconds']:.0f} s",
        help = "Every model reply came from a stored live run of the sample, so there was nothing to wait for." if is_replayed else None
    )

    is_sample = streamlit.session_state["loaded_source"] == "sample"
    tab_titles = ["By customer group", "Commitments and compliments", "How the interviews went", "Quote checks", "AI calls"]
    if is_sample:
        tab_titles.append("Test cases")
    analysis_tabs = streamlit.tabs(tab_titles)
    group_tab, interest_tab, interview_tab, check_tab, call_tab = analysis_tabs[:5]
    if is_sample:
        with analysis_tabs[5]:
            render_planted_case_scores(analysis_result = analysis_result)
    with group_tab:
        render_segment_breakdown(segment_analysis = segment_analysis, themes = analysis_result.themes)
    with interest_tab:
        render_interest_signals(segment_analysis = segment_analysis, analysis_result = analysis_result)
    with interview_tab:
        render_interview_feedback(analysis_result = analysis_result)
    with check_tab:
        render_quote_checks(analysis_result = analysis_result)
    with call_tab:
        if is_replayed:
            call_description = f"{trace_summary['call_count']} calls, all replayed from a stored live run. When it was recorded, they used "
        else:
            call_description = f"{trace_summary['call_count']} calls ({trace_summary['live_call_count']} live): "
        streamlit.caption(
            call_description
            + f"{trace_summary['prompt_tokens']:,} prompt tokens and {trace_summary['completion_tokens']:,} completion tokens."
        )
        streamlit.dataframe([trace_entry.model_dump() for trace_entry in analysis_result.trace], hide_index = True)



def run_analysis(client_parameters: dict, api_key_override: str):
    """
    Run the pipeline with a progress bar and store the result in the session.
    """

    language_model_client = build_client(client_parameters = client_parameters, api_key_override = api_key_override)
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)
    progress_bar = streamlit.progress(0.0, text = "Starting the analysis")

    started_at = time.monotonic()
    try:
        analysis_result = evidence_pipeline.analyse_interviews(
            interviews = streamlit.session_state["interviews"],
            progress_callback = lambda message, fraction: progress_bar.progress(min(max(fraction, 0.0), 1.0), text = message)
        )
    except language_model.ApiKeyError as error:
        progress_bar.empty()
        streamlit.error(f"The analysis could not start. {error}")
        return

    streamlit.session_state["analysis_result"] = analysis_result
    streamlit.session_state["analysis_seconds"] = time.monotonic() - started_at
    streamlit.rerun()



def pick_heat_colours(share: float) -> Tuple[str, str]:
    """
    Return the background and text colour for a cell of the customer-group grid.
    """

    if share <= 0:
        return HEAT_STEPS[0][1], HEAT_STEPS[0][2]

    for upper_share, background_colour, text_colour in HEAT_STEPS[1:]:
        if share <= upper_share:
            return background_colour, text_colour

    return HEAT_STEPS[-1][1], HEAT_STEPS[-1][2]



def render_segment_breakdown(segment_analysis: schemas.SegmentAnalysis, themes: List[schemas.Theme]):
    """
    Show which customer groups back each theme, a summary of each group and whom to interview next.
    """

    if not segment_analysis.summaries:
        streamlit.caption("No customer groups to compare.")
        return

    summaries = segment_analysis.summaries
    cells_by_key = {(cell.theme_identifier, cell.segment): cell for cell in segment_analysis.cells}
    theme_identifiers = list(dict.fromkeys(cell.theme_identifier for cell in segment_analysis.cells))
    theme_by_identifier = {theme.theme_identifier: theme for theme in themes}

    header_cells = "".join(f"<th>{html.escape(summary.segment)}<br><small>{summary.interview_count} interviewed</small></th>" for summary in summaries)
    body_rows = []
    for theme_identifier in theme_identifiers:
        theme = theme_by_identifier.get(theme_identifier)
        theme_title = theme.title if theme is not None else ""
        row_cells = [f"<td class=\"el-theme\"><b>{html.escape(theme_identifier)}</b> {html.escape(theme_title)}</td>"]
        for summary in summaries:
            cell = cells_by_key.get((theme_identifier, summary.segment))
            if cell is None:
                row_cells.append("<td></td>")
                continue
            share = cell.backing_interviewee_count / cell.segment_interviewee_count if cell.segment_interviewee_count else 0.0
            background_colour, text_colour = pick_heat_colours(share = share)
            counter_html = f"<small>{cell.counter_interviewee_count} against</small>" if cell.counter_interviewee_count else ""
            tooltip = (
                f"{summary.segment}: {cell.backing_interviewee_count} of {cell.segment_interviewee_count} back {theme_identifier}; "
                f"{cell.counter_interviewee_count} point the other way"
            )
            row_cells.append(
                f"<td style=\"background:{background_colour};color:{text_colour}\" title=\"{html.escape(tooltip)}\">"
                f"{cell.backing_interviewee_count} of {cell.segment_interviewee_count}{counter_html}</td>"
            )
        body_rows.append("<tr>" + "".join(row_cells) + "</tr>")

    streamlit.markdown(
        "Each cell shows how many interviewees in a group back the theme, out of everyone interviewed in that group. "
        "The darker the cell, the larger the share."
    )
    streamlit.markdown(
        "<div class=\"el-table-scroll\"><table class=\"el-grid\"><thead><tr><th class=\"el-theme-head\">Theme</th>" + header_cells + "</tr></thead>"
        "<tbody>" + "".join(body_rows) + "</tbody></table></div>",
        unsafe_allow_html = True
    )
    legend_items = ["none", "up to a quarter", "up to half", "up to three quarters", "more"]
    legend_html = "".join(
        f"<span><span class=\"el-swatch\" style=\"background:{background_colour}\"></span>{legend_label}</span>"
        for (_, background_colour, _), legend_label in zip(HEAT_STEPS, legend_items)
    )
    streamlit.markdown(f"<div class=\"el-grid-legend\">Share of the group: {legend_html}</div>", unsafe_allow_html = True)

    streamlit.dataframe(
        [
            {
                "Group": summary.segment,
                "Interviews": summary.interview_count,
                "Pains": summary.pain_quote_count,
                "Past behaviour": round(summary.behaviour_share, 2),
                "Commitments": summary.commitment_count,
                "Compliments": summary.compliment_count,
                "Not a problem": summary.non_problem_count
            }
            for summary in summaries
        ],
        hide_index = True,
        column_config = {
            "Pains": streamlit.column_config.NumberColumn("Pains", help = "Quotes about a problem the interviewee has."),
            "Past behaviour": streamlit.column_config.ProgressColumn(
                "Past behaviour",
                help = "Share of the group's quotes that describe something that actually happened, rather than an opinion.",
                min_value = 0.0,
                max_value = 1.0,
                format = "percent"
            ),
            "Not a problem": streamlit.column_config.NumberColumn("Not a problem", help = "Statements that a problem does not affect the interviewee.")
        }
    )

    if segment_analysis.suggestions:
        streamlit.markdown("**Whom to interview next**")
        streamlit.markdown("\n".join(f"- {app_support.escape_markdown(suggestion.text)}" for suggestion in segment_analysis.suggestions))



def render_interest_signals(segment_analysis: schemas.SegmentAnalysis, analysis_result: schemas.AnalysisResult):
    """
    Show commitments apart from compliments and promises.
    """

    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
    streamlit.markdown(
        "A commitment costs the interviewee something: time for a follow-up, an introduction, a document or money. "
        "A compliment or a promise about the future costs nothing, so it does not show that anyone will buy."
    )

    streamlit.markdown(f"**Commitments ({len(segment_analysis.commitment_identifiers)})**")
    if not segment_analysis.commitment_identifiers:
        streamlit.caption("None yet. Ending each interview with a small request, such as a follow-up call or an introduction, shows who is really interested.")
    for identifier in segment_analysis.commitment_identifiers:
        render_quote(evidence_item = evidence_by_identifier[identifier])

    streamlit.markdown(f"**Compliments and promises ({len(segment_analysis.compliment_identifiers)})**")
    if not segment_analysis.compliment_identifiers:
        streamlit.caption("None.")
    for identifier in segment_analysis.compliment_identifiers:
        render_quote(evidence_item = evidence_by_identifier[identifier])



def render_interview_feedback(analysis_result: schemas.AnalysisResult):
    """
    Show how each interview was conducted, and the questions to ask differently next time.
    """

    interview_feedback = interview_quality.measure_interviews(
        interviews = analysis_result.interviews,
        leading_questions = analysis_result.leading_questions
    )

    streamlit.markdown("These figures are counted from the transcripts. They are about how the interviews were asked, not about the customers.")
    streamlit.dataframe(
        [
            {
                "Interview": feedback.interview_identifier,
                "Group": feedback.segment,
                "Interviewer talked": round(feedback.interviewer_share, 2),
                "Questions": feedback.question_count,
                "Leading": feedback.leading_count,
                "Future": feedback.hypothetical_count,
                "Early pitch": feedback.early_pitch_turn_identifier or "no",
                "Long turns": feedback.long_statement_count
            }
            for feedback in interview_feedback
        ],
        hide_index = True,
        column_config = {
            "Interviewer talked": streamlit.column_config.ProgressColumn(
                "Interviewer talked",
                help = "The interviewer's share of all the words in the interview.",
                min_value = 0.0,
                max_value = 1.0,
                format = "percent"
            ),
            "Future": streamlit.column_config.NumberColumn("Future", help = "Hypothetical questions about future behaviour or prices."),
            "Early pitch": streamlit.column_config.TextColumn("Early pitch", help = "The turn where the idea was described in the first half of the interview."),
            "Long turns": streamlit.column_config.NumberColumn("Long turns", help = "Interviewer turns of more than 60 words.")
        }
    )

    for feedback in interview_feedback:
        if feedback.notes:
            streamlit.markdown(f"- Interview {feedback.interview_identifier}: " + " ".join(app_support.escape_markdown(note) for note in feedback.notes))

    if analysis_result.leading_questions:
        with streamlit.expander(f"Questions to ask differently ({len(analysis_result.leading_questions)})"):
            streamlit.caption("Answers to these count as weaker evidence. The suggested version asks about real past behaviour instead.")
            for leading_question in analysis_result.leading_questions:
                streamlit.markdown(
                    f"- Interview {leading_question.interview_identifier}, {QUESTION_ISSUE_LABELS[leading_question.issue]}: "
                    f"\"{app_support.escape_markdown(leading_question.question_text)}\"  \n"
                    f"  Try instead: *{app_support.escape_markdown(leading_question.neutral_rewrite)}*"
                )



def render_planted_case_scores(analysis_result: schemas.AnalysisResult):
    """
    Show how many of the test cases planted in the sample this run found, with every miss and extra flag.
    """

    comparison = streamlit.session_state["comparison"]
    question_check = streamlit.session_state["question_check"] if streamlit.session_state.get("question_check_is_sample") else None
    planted_case_report = app_support.score_sample_run(
        analysis_result = analysis_result,
        belief_checks = comparison["belief_checks"] if comparison is not None else None,
        question_check = question_check
    )

    streamlit.markdown(
        "We wrote the ten sample interviews ourselves and put known test cases into them: leading questions, commitments, "
        "compliments, people for whom the problem does not exist, an early pitch, personal details and a deeper cause. "
        "This tab compares the run with that known answer, so you can see how reliable the agent is instead of taking our word for it."
    )
    streamlit.markdown(
        f"**This run found {planted_case_report.found_count} of {planted_case_report.planted_count} planted test cases**, "
        f"with {planted_case_report.extra_count} extra flags for a person to judge."
    )
    if comparison is None or question_check is None:
        missing_parts = []
        if comparison is None:
            missing_parts.append("the belief verdicts appear after step 5")
        if question_check is None:
            missing_parts.append("the question check counts once you check the sample founder's questions under Prepare interviews")
        streamlit.caption("Not counted yet: " + "; ".join(missing_parts) + ".")

    streamlit.dataframe(
        [
            {"Test case": score.label, "Planted": score.planted_count, "Found": score.found_count, "Extra flags": len(score.extra)}
            for score in planted_case_report.scores
        ],
        hide_index = True
    )

    with streamlit.expander("Every miss and extra flag"):
        has_details = False
        for score in planted_case_report.scores:
            detail_lines = [f"- Missed: {app_support.escape_markdown(text)}" for text in score.missed]
            detail_lines += [f"- Extra flag: {app_support.escape_markdown(text)}" for text in score.extra]
            detail_lines += [f"- Borderline, not counted: {app_support.escape_markdown(text)}" for text in score.borderline]
            if detail_lines:
                has_details = True
                streamlit.markdown(f"**{score.label}**\n" + "\n".join(detail_lines))
        if not has_details:
            streamlit.caption("Nothing was missed and nothing extra was flagged.")



def render_quote_checks(analysis_result: schemas.AnalysisResult):
    """
    Show the run notes and the quotes the agent got wrong.
    """

    excluded_evidence = [evidence_item for evidence_item in analysis_result.evidence if not evidence_item.is_verified]
    streamlit.markdown(
        f"Every quote is looked up in the transcript before it can count. {len(excluded_evidence)} of {len(analysis_result.evidence)} "
        "proposed quotes failed that check and are left out."
    )
    status_explanations = {
        "interviewer_words": "these were the interviewer's words, not the interviewee's",
        "not_found": "not found in the transcript",
        "too_short": "too short to count"
    }
    for evidence_item in excluded_evidence:
        streamlit.markdown(
            f"- \"{app_support.escape_markdown(evidence_item.quote)}\" ({evidence_item.interviewee_label}): "
            f"{status_explanations[evidence_item.verification_status]}"
        )

    if analysis_result.analysis_notes:
        streamlit.markdown("**Notes from the run**")
        streamlit.markdown("\n".join(f"- {app_support.escape_markdown(note)}" for note in analysis_result.analysis_notes))



def render_quote(evidence_item: schemas.EvidenceItem, reason: Optional[str] = None):
    """
    Show one quote with who said it, what kind of evidence it is and any warning.
    """

    details = [evidence_item.interviewee_label, evidence_item.segment, "past behaviour" if evidence_item.signal == "behaviour" else "opinion"]
    if evidence_item.is_answer_to_leading_question:
        details.append(":orange[answer to a leading question]")
    if evidence_item.verification_status == "near_exact":
        details.append("matched with small differences")

    reason_text = f" Why it counts against: {app_support.escape_markdown(reason)}" if reason else ""
    streamlit.markdown(f"> {app_support.escape_markdown(evidence_item.quote)}\n\n{' · '.join(details)}.{reason_text}")



def render_theme_card(
        theme: schemas.Theme,
        evidence_by_identifier: Dict[str, schemas.EvidenceItem],
        themes: List[schemas.Theme]
):
    """
    Show one theme with its evidence and counter-evidence, and collect the founder's decision.
    """

    theme_identifier = theme.theme_identifier
    theme_assessment = theme.assessment
    current_label = streamlit.session_state.get(f"decision_{theme_identifier}")

    title_columns = streamlit.columns([5, 1.3], vertical_alignment = "center")
    title_columns[0].subheader(f"{theme_identifier}: {app_support.escape_markdown(theme.title)}", anchor = build_theme_anchor(theme_identifier = theme_identifier))
    if current_label is not None:
        title_columns[1].markdown(DECISION_BADGES[DECISION_LABELS[current_label]])
    streamlit.markdown(f"{STRENGTH_DISPLAY[theme_assessment.strength]} {app_support.escape_markdown(theme.description)}")
    streamlit.markdown(
        "\n".join(f"- {app_support.escape_markdown(reason)}" for reason in theme_assessment.reasons)
        + "".join(f"\n- :orange[Warning: {app_support.escape_markdown(flag)}]" for flag in theme_assessment.flags)
    )

    theme_evidence = [evidence_by_identifier[identifier] for identifier in theme.evidence_identifiers if identifier in evidence_by_identifier]
    counter_links = [counter_link for counter_link in theme.counter_evidence if counter_link.evidence_identifier in evidence_by_identifier]

    # the evidence for and against sit side by side, so that neither is read without the other
    evidence_columns = streamlit.columns(2, gap = "large")
    with evidence_columns[0]:
        streamlit.markdown(f"**What interviewees said ({len(theme_evidence)})**")
        for evidence_item in theme_evidence[:QUOTES_SHOWN_PER_THEME]:
            render_quote(evidence_item = evidence_item)
        if len(theme_evidence) > QUOTES_SHOWN_PER_THEME:
            with streamlit.expander(f"{len(theme_evidence) - QUOTES_SHOWN_PER_THEME} more quotes"):
                for evidence_item in theme_evidence[QUOTES_SHOWN_PER_THEME:]:
                    render_quote(evidence_item = evidence_item)
    with evidence_columns[1]:
        streamlit.markdown(f"**What points the other way ({len(counter_links)})**")
        if counter_links:
            for counter_link in counter_links:
                render_quote(evidence_item = evidence_by_identifier[counter_link.evidence_identifier], reason = counter_link.reason)
        else:
            streamlit.caption("No quotes against this theme were found. That does not prove it.")

    chosen_label = streamlit.radio(
        "Your decision",
        list(DECISION_LABELS),
        index = None,
        key = f"decision_{theme_identifier}",
        horizontal = True,
        on_change = record_decision_time,
        args = (theme_identifier,)
    )

    if chosen_label is not None and DECISION_LABELS[chosen_label] == "merge":
        other_themes = {other_theme.theme_identifier: other_theme.title for other_theme in themes if other_theme.theme_identifier != theme_identifier}
        streamlit.selectbox(
            "Merge into",
            list(other_themes),
            format_func = lambda identifier: f"{identifier}: {other_themes[identifier]}",
            key = f"merge_target_{theme_identifier}"
        )

    decision_columns = streamlit.columns(2)
    decision_columns[0].text_input("Reword the title (optional)", key = f"title_{theme_identifier}", placeholder = theme.title)
    decision_columns[1].text_input("Why? (optional, goes into the report)", key = f"note_{theme_identifier}")



def collect_decisions(analysis_result: schemas.AnalysisResult) -> Dict[str, schemas.FounderDecision]:
    """
    Read the founder's decisions from the review widgets.
    """

    decisions = {}
    for theme in analysis_result.themes:
        theme_identifier = theme.theme_identifier
        chosen_label = streamlit.session_state.get(f"decision_{theme_identifier}")
        if chosen_label is None:
            continue

        decision_kind = DECISION_LABELS[chosen_label]
        edited_title = streamlit.session_state.get(f"title_{theme_identifier}", "").strip()

        decisions[theme_identifier] = schemas.FounderDecision(
            theme_identifier = theme_identifier,
            decision = decision_kind,
            merge_target_identifier = streamlit.session_state.get(f"merge_target_{theme_identifier}") if decision_kind == "merge" else None,
            edited_title = edited_title if edited_title and edited_title != theme.title else None,
            note = streamlit.session_state.get(f"note_{theme_identifier}", "").strip(),
            decided_at = streamlit.session_state["decision_times"].get(theme_identifier, current_timestamp())
        )

    return decisions



def build_decision_signature(decisions: Dict[str, schemas.FounderDecision]) -> str:
    """
    Describe the theme decisions without their time stamps, to notice when they change.
    """

    return json.dumps(
        {theme_identifier: decision.model_dump(exclude = {"decided_at"}) for theme_identifier, decision in sorted(decisions.items())},
        sort_keys = True
    )



def is_comparison_stale(analysis_result: Optional[schemas.AnalysisResult]) -> bool:
    """
    Return whether the theme decisions changed after the beliefs were compared with the evidence.
    """

    if analysis_result is None or streamlit.session_state["comparison"] is None:
        return False

    current_signature = build_decision_signature(decisions = collect_decisions(analysis_result = analysis_result))
    return current_signature != streamlit.session_state["comparison_signature"]



def render_review_step():
    """
    Step 4, human checkpoint 2: the founder decides on every theme.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}

    streamlit.header("4. Decide on every theme (checkpoint 2)", anchor = "step-4")
    streamlit.markdown(
        "Themes are ordered from the best to the worst supported. "
        "Read the quotes and the counter-evidence, then accept, merge, reject or ask for more evidence for each one."
    )

    decisions = collect_decisions(analysis_result = analysis_result)
    theme_count = len(analysis_result.themes)
    streamlit.progress(len(decisions) / theme_count if theme_count else 1.0, text = f"Decided {len(decisions)} of {theme_count} themes")
    streamlit.markdown(build_theme_overview_html(themes = analysis_result.themes, decisions = decisions), unsafe_allow_html = True)

    for theme in analysis_result.themes:
        with streamlit.container(border = True):
            render_theme_card(theme = theme, evidence_by_identifier = evidence_by_identifier, themes = analysis_result.themes)

    if analysis_result.ungrouped_evidence_identifiers:
        with streamlit.expander(f"Verified quotes that are in no theme ({len(analysis_result.ungrouped_evidence_identifiers)})"):
            for identifier in analysis_result.ungrouped_evidence_identifiers:
                render_quote(evidence_item = evidence_by_identifier[identifier])



def build_theme_anchor(theme_identifier: str) -> str:
    """
    Return the anchor of a theme card, so that the overview table can link to it.
    """

    return "card-" + re.sub(r"[^a-z0-9]+", "-", theme_identifier.lower()).strip("-")



def build_theme_overview_html(themes: List[schemas.Theme], decisions: Dict[str, schemas.FounderDecision]) -> str:
    """
    Build the table above the theme cards: every theme with its evidence and the decision so far.

    Parameters
    ----------
    themes : List[schemas.Theme]
        The themes in the order of the cards.
    decisions : Dict[str, schemas.FounderDecision]
        The founder's decisions so far, by theme identifier.

    Returns
    -------
    str
        An HTML table in which every theme links to its card.
    """

    table_rows = []
    for theme in themes:
        theme_assessment = theme.assessment
        decision = decisions.get(theme.theme_identifier)
        decision_cell = (
            f"<span class=\"el-pill el-pill-{decision.decision}\">{DECISION_TEXTS[decision.decision].capitalize()}</span>"
            if decision is not None else "<span class=\"el-pill el-pill-open\">Not yet</span>"
        )
        table_rows.append(
            "<tr>"
            f"<td><a href=\"#{build_theme_anchor(theme_identifier = theme.theme_identifier)}\">{html.escape(theme.theme_identifier)}</a>{html.escape(theme.title)}</td>"
            f"<td><span class=\"el-pill el-pill-{theme_assessment.strength}\">{theme_assessment.strength.capitalize()}</span></td>"
            f"<td class=\"el-number\">{theme_assessment.interviewee_count} of {theme_assessment.total_interviewee_count}</td>"
            f"<td class=\"el-number\">{theme_assessment.counter_interviewee_count}</td>"
            f"<td>{decision_cell}</td>"
            "</tr>"
        )

    # on a narrow screen the table scrolls sideways inside its box instead of being cut off
    return (
        "<div class=\"el-table-scroll\"><table class=\"el-overview\"><thead><tr><th>Theme</th><th>Evidence</th>"
        "<th class=\"el-number\" title=\"Interviewees whose quotes back the theme\">Backed by</th>"
        "<th class=\"el-number\" title=\"Interviewees whose quotes point the other way\">Against</th>"
        "<th>Your decision</th></tr></thead><tbody>" + "".join(table_rows) + "</tbody></table></div>"
    )



def render_comparison_step(client_parameters: dict, api_key_override: str):
    """
    Step 5: compare the recorded beliefs with the evidence, after the theme decisions.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    decisions = collect_decisions(analysis_result = analysis_result)
    undecided_count = len(analysis_result.themes) - len(decisions)

    streamlit.header("5. Your beliefs against the evidence", anchor = "step-5")
    streamlit.markdown("Rejected and merged themes no longer count. The verdicts follow fixed rules: weak themes alone cannot settle a belief.")

    is_allowed = undecided_count == 0
    if undecided_count:
        streamlit.warning(f"{undecided_count} of {len(analysis_result.themes)} themes have no decision yet.")
        is_allowed = streamlit.checkbox("Compare anyway; undecided themes count as they are", key = "allow_undecided")

    comparison = streamlit.session_state["comparison"]
    is_stale = is_comparison_stale(analysis_result = analysis_result)
    if comparison is not None and is_stale:
        streamlit.warning("You changed a theme decision after the comparison. Compare again so the next steps use your latest decisions.")

    button_label = "Compare with my beliefs" if comparison is None else "Compare again"
    if streamlit.button(button_label, key = "compare_beliefs", type = "primary" if comparison is None or is_stale else "secondary", disabled = not is_allowed):
        evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = build_client(client_parameters = client_parameters, api_key_override = api_key_override))
        with streamlit.spinner("Comparing your beliefs with the evidence and preparing questions for the next round"):
            streamlit.session_state["comparison"] = app_support.compare_with_beliefs(
                evidence_pipeline = evidence_pipeline,
                analysis_result = analysis_result,
                decisions = decisions,
                beliefs = streamlit.session_state["beliefs"]
            )
        streamlit.session_state["comparison_signature"] = build_decision_signature(decisions = decisions)
        streamlit.session_state["chosen_idea_decision"] = None
        streamlit.session_state["report_outputs"] = None
        # the step tracker at the top was drawn before the comparison, so the page is drawn again
        streamlit.rerun()

    if comparison is None:
        return

    for belief_check in comparison["belief_checks"]:
        with streamlit.container(border = True):
            streamlit.markdown(f"**{belief_check.belief_identifier}: \"{app_support.escape_markdown(belief_check.belief_text)}\"**")
            streamlit.markdown(VERDICT_DISPLAY[belief_check.verdict])
            streamlit.markdown(app_support.escape_markdown(belief_check.explanation))
            streamlit.caption(
                f"For: {', '.join(belief_check.supporting_theme_identifiers) or 'none'} ({belief_check.supporting_interviewee_count} interviewees). "
                f"Against: {', '.join(belief_check.contradicting_theme_identifiers) or 'none'} ({belief_check.contradicting_interviewee_count} interviewees)."
            )

    for note in comparison["notes"]:
        streamlit.caption(app_support.escape_markdown(note))



def render_idea_decision_step():
    """
    Step 6, human checkpoint 3: the founder decides what to do next and says why.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    comparison = streamlit.session_state["comparison"]
    decision_options = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison)
    chosen_idea_decision = streamlit.session_state["chosen_idea_decision"]

    streamlit.header("6. Decide what to do next (checkpoint 3)", anchor = "step-6")
    streamlit.markdown(
        "The agent does not recommend an option. For each one it lists what in the evidence speaks for it and against it. "
        "Choose one and write down why, so you can check your reasoning later."
    )

    current_title = chosen_idea_decision.title if chosen_idea_decision is not None else streamlit.session_state.get("idea_option")
    for decision_option in decision_options:
        with streamlit.container(border = True):
            choice_badge = " :blue-badge[:material/check: Your choice]" if decision_option.title == current_title else ""
            streamlit.markdown(f"**{decision_option.title}**{choice_badge}  \n:gray[{decision_option.description}]")
            evidence_columns = streamlit.columns(2)
            evidence_columns[0].markdown("**For**\n" + "\n".join(f"- {app_support.escape_markdown(line)}" for line in decision_option.evidence_for))
            evidence_columns[1].markdown("**Against**\n" + "\n".join(f"- {app_support.escape_markdown(line)}" for line in decision_option.evidence_against))

    if chosen_idea_decision is not None:
        focus_text = chosen_idea_decision.focus_segment or chosen_idea_decision.focus_theme_title or ""
        streamlit.success(
            f"Recorded at {chosen_idea_decision.decided_at}: {chosen_idea_decision.title}"
            + (f" ({focus_text})" if focus_text else "") + f". Your reason: {chosen_idea_decision.reason}"
        )
        streamlit.button("Change my decision", key = "change_idea_decision", on_click = unlock_idea_decision)
        return

    option_by_title = {decision_option.title: decision_option for decision_option in decision_options}
    chosen_title = streamlit.radio("Your decision", list(option_by_title), index = None, key = "idea_option")
    chosen_option = option_by_title.get(chosen_title)

    focus_segment = None
    focus_theme = None
    if chosen_option is not None and chosen_option.kind == "narrow_segment":
        segment_choices = chosen_option.candidate_segments or [summary.segment for summary in comparison["segment_analysis"].summaries]
        focus_segment = streamlit.selectbox("Which customer group?", segment_choices, key = "idea_focus_segment")
    if chosen_option is not None and chosen_option.kind == "change_problem":
        theme_by_identifier = {reviewed_theme.theme.theme_identifier: reviewed_theme.theme for reviewed_theme in comparison["reviewed_themes"] if reviewed_theme.is_active}
        theme_choices = chosen_option.candidate_theme_identifiers or list(theme_by_identifier)
        focus_theme_identifier = streamlit.selectbox(
            "Which problem becomes the focus?",
            theme_choices,
            format_func = lambda identifier: f"{identifier}: {theme_by_identifier[identifier].title}" if identifier in theme_by_identifier else identifier,
            key = "idea_focus_theme"
        )
        focus_theme = theme_by_identifier.get(focus_theme_identifier)

    reason = streamlit.text_area("Why? (required, in your own words)", key = "idea_reason", height = 100)
    has_reason = len(reason.split()) >= MINIMUM_REASON_WORDS

    if streamlit.button("Record my decision", key = "record_idea_decision", type = "primary", disabled = chosen_option is None or not has_reason):
        streamlit.session_state["chosen_idea_decision"] = idea_decision.build_idea_decision(
            option = chosen_option,
            reason = reason,
            decided_at = current_timestamp(),
            focus_segment = focus_segment,
            focus_theme = focus_theme
        )
        streamlit.session_state["report_outputs"] = None
        streamlit.rerun()



def render_report_step():
    """
    Step 7: build the report and the short exports from the analysis and every decision.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    comparison = streamlit.session_state["comparison"]
    chosen_idea_decision = streamlit.session_state["chosen_idea_decision"]

    streamlit.header("7. Your report", anchor = "step-7")
    if chosen_idea_decision is None:
        streamlit.info("Record your decision on the idea first, so the report can say what you decided and why.")

    if streamlit.button("Build my report", key = "build_report", type = "primary", disabled = chosen_idea_decision is None):
        generated_at = current_timestamp()
        streamlit.session_state["report_outputs"] = app_support.build_founder_report(
            analysis_result = analysis_result,
            beliefs = streamlit.session_state["beliefs"],
            comparison = comparison,
            generated_at = generated_at,
            chosen_idea_decision = chosen_idea_decision,
            decision_options = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison),
            venture_idea = streamlit.session_state.get("venture_idea_input", "")
        )
        streamlit.session_state["report_generated_at"] = generated_at
        streamlit.rerun()

    report_outputs = streamlit.session_state["report_outputs"]
    if report_outputs is None:
        return

    streamlit.caption(f"Built {streamlit.session_state['report_generated_at']}. Change a decision and build again to update it.")

    streamlit.markdown(
        "The one-page summary is for a co-founder, a mentor or an investor: only the themes you accepted, with counts and quotes, "
        "what you expected and what you decided. Open the HTML file in a browser and print it to PDF."
    )
    download_files = [
        ("One-page summary (.html)", report_outputs["summary_html"], "evidence_ledger_summary.html", "text/html", "download_summary_html"),
        ("Full report (.md)", report_outputs["report_markdown"], "evidence_ledger_report.md", "text/markdown", "download_report"),
        ("One-page summary (.md)", report_outputs["summary_markdown"], "evidence_ledger_summary.md", "text/markdown", "download_summary_markdown"),
        ("All quotes (.csv)", report_outputs["quotes_csv"], "evidence_ledger_quotes.csv", "text/csv", "download_quotes"),
        (
            "All data (.json)",
            app_support.build_export_data(
                analysis_result = analysis_result,
                decisions = collect_decisions(analysis_result = analysis_result),
                beliefs = streamlit.session_state["beliefs"],
                belief_checks = comparison["belief_checks"],
                chosen_idea_decision = chosen_idea_decision
            ),
            "evidence_ledger_data.json",
            "application/json",
            "download_data"
        )
    ]
    download_columns = streamlit.columns(2)
    for file_index, (button_label, file_data, file_name, mime_type, button_key) in enumerate(download_files):
        download_columns[file_index % 2].download_button(
            button_label,
            data = file_data,
            file_name = file_name,
            mime = mime_type,
            key = button_key,
            width = "stretch",
            type = "primary" if file_index == 0 else "secondary"
        )

    summary_tab, report_tab = streamlit.tabs(["One-page summary", "Full report"])
    with summary_tab:
        # the summary is shown as the page that will be printed, in its own frame so that its styles stay apart from the app's
        streamlit.components.v1.html(report_outputs["summary_html"], height = SUMMARY_FRAME_HEIGHT, scrolling = True)
    with report_tab:
        with streamlit.container(border = True):
            streamlit.markdown(prepare_markdown_for_display(markdown_text = report_outputs["report_markdown"]))



def prepare_markdown_for_display(markdown_text: str) -> str:
    """
    Make a downloaded document fit inside the page: smaller headings and literal dollar signs.

    Parameters
    ----------
    markdown_text : str
        The document as it is downloaded.

    Returns
    -------
    str
        The same document with every heading two levels lower, because the page
        already has its own title and step headings.
    """

    display_lines = []
    for line in markdown_text.split("\n"):
        if line.startswith("#"):
            line = "##" + line
        display_lines.append(line)

    # dollar signs would otherwise start mathematical notation in Streamlit's Markdown
    return "\n".join(display_lines).replace("$", "\\$")



def main():
    """
    Lay out the app from top to bottom, showing each step once the previous one is done.
    """

    streamlit.set_page_config(page_title = "Evidence Ledger", page_icon = ":material/fact_check:", layout = "wide", initial_sidebar_state = "collapsed")
    streamlit.markdown(PAGE_STYLES, unsafe_allow_html = True)
    initialise_session_state()

    client_parameters, api_key_override = render_sidebar()
    chosen_mode = render_introduction()

    if chosen_mode == PREPARE_MODE_LABEL:
        render_prepare_mode(client_parameters = client_parameters, api_key_override = api_key_override)
        return

    render_step_tracker()
    render_interview_step()

    if not streamlit.session_state["interviews"]:
        return

    render_belief_step()
    render_analysis_step(client_parameters = client_parameters, api_key_override = api_key_override)

    if streamlit.session_state["analysis_result"] is None:
        return

    render_review_step()
    render_comparison_step(client_parameters = client_parameters, api_key_override = api_key_override)

    if streamlit.session_state["comparison"] is None:
        return

    render_idea_decision_step()
    render_report_step()



main()
