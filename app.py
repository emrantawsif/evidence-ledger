"""
Evidence Ledger: the Streamlit app.

Run locally with ``streamlit run app.py``. The app walks the founder through
five steps: choose the interviews, record beliefs (human checkpoint 1), run the
analysis, decide on every theme (human checkpoint 2) and build the report.
"""

import datetime
import time
from typing import Dict, List, Optional, Tuple

import streamlit

from evidence_ledger import app_support
from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import schemas


SAMPLE_SOURCE_LABEL = "Use the 10 sample interviews (synthetic)"
UPLOAD_SOURCE_LABEL = "Upload my own transcripts (.txt)"
MAXIMUM_BELIEFS = 3
QUOTES_SHOWN_PER_THEME = 6
DECISION_LABELS = {
    "Accept": "accept",
    "Needs more evidence": "needs_more_evidence",
    "Reject": "reject",
    "Merge into another theme": "merge"
}
STRENGTH_DISPLAY = {
    "strong": ":green[**Strong evidence**]",
    "moderate": ":orange[**Moderate evidence**]",
    "weak": ":red[**Weak evidence**]"
}
VERDICT_DISPLAY = {
    "supported": ":green[**Supported by the evidence**]",
    "contradicted": ":red[**Contradicted by the evidence**]",
    "mixed": ":orange[**Mixed: evidence on both sides**]",
    "unclear": ":gray[**Unclear: only weak evidence either way**]",
    "no_evidence": ":gray[**No evidence either way**]"
}
TRANSCRIPT_FORMAT_EXAMPLE = """Interview: 01
Interviewee: Full Name
Role: Freelance designer
Segment: Designer
Experience: 3 years
Location: Berlin
Date: 2026-11-17
Redact: Other Person; Another Person
---
Interviewer: Tell me about the last time a client paid late.
Fullname: It was in March..."""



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
        "beliefs": None,
        "analysis_result": None,
        "analysis_seconds": None,
        "decision_times": {},
        "report_markdown": None,
        "belief_checks": None,
        "report_generated_at": None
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
        streamlit.caption("Customer-interview synthesis that keeps the founder in charge.")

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

        if not app_support.is_fake_model_enabled():
            language_model_client = app_support.build_language_model_client(client_parameters = client_parameters, api_key = api_key_override)
            if language_model_client.has_api_key():
                streamlit.success("Model access is ready.")
            else:
                streamlit.info("No API key is set. Only a recorded sample analysis can be replayed. Add a free Groq key above to analyse anything else.")

        streamlit.divider()
        streamlit.button("Start over", key = "start_over", on_click = start_over)
        streamlit.caption(
            "Built for the AI Agents for Founders Challenge (HETIC 2026). Runs only on free models. "
            "The code, tests and sample interviews were written with the help of Claude Code (Anthropic), as declared in the AI Disclosure Statement."
        )

    return client_parameters, api_key_override



def render_introduction():
    """
    Explain in a few lines what the agent does and what the founder decides.
    """

    streamlit.title("Evidence Ledger")
    streamlit.markdown(
        "Turn customer interviews into insights you can trust. **The agent does the reading; you make the calls.**\n\n"
        "1. You write down what you expect to hear, before the agent reads anything.\n"
        "2. The agent extracts quotes, checks every one against the transcripts, groups them into themes, "
        "and argues against each theme.\n"
        "3. You accept, merge or reject every theme. Only your decisions reach the report."
    )



def render_interview_step():
    """
    Step 1: choose the sample interviews or upload transcripts, then show what the AI will see.
    """

    streamlit.header("1. Interviews")
    is_locked = streamlit.session_state["analysis_result"] is not None

    source_label = streamlit.radio(
        "Which interviews should the agent read?",
        [SAMPLE_SOURCE_LABEL, UPLOAD_SOURCE_LABEL],
        key = "interview_source",
        horizontal = True,
        disabled = is_locked
    )

    if source_label == SAMPLE_SOURCE_LABEL:
        if streamlit.session_state["loaded_source"] != "sample":
            streamlit.session_state["interviews"] = app_support.load_sample_interviews()
            streamlit.session_state["interview_errors"] = []
            streamlit.session_state["loaded_source"] = "sample"
        streamlit.caption("Ten fictional freelancers talk to a founder who wants to build a tool that chases late invoices.")

    else:
        uploaded_files = streamlit.file_uploader(
            "Transcript files",
            type = ["txt"],
            accept_multiple_files = True,
            key = "uploaded_files",
            disabled = is_locked
        )
        with streamlit.expander("File format"):
            streamlit.markdown("One interview per UTF-8 text file: a short header, a line with three dashes, then the conversation.")
            streamlit.code(TRANSCRIPT_FORMAT_EXAMPLE, language = None)
            streamlit.caption("Names in the header, e-mail addresses, phone numbers and links are removed before any AI step.")

        if not is_locked:
            if uploaded_files:
                interviews, errors = app_support.parse_uploaded_transcripts(
                    uploaded_transcripts = [(uploaded_file.name, uploaded_file.getvalue()) for uploaded_file in uploaded_files]
                )
                streamlit.session_state["interviews"] = interviews or None
                streamlit.session_state["interview_errors"] = errors
            else:
                streamlit.session_state["interviews"] = None
                streamlit.session_state["interview_errors"] = []
            streamlit.session_state["loaded_source"] = "upload"

    for error_message in streamlit.session_state["interview_errors"]:
        streamlit.error(error_message)

    interviews = streamlit.session_state["interviews"]
    if not interviews:
        return

    streamlit.dataframe(
        [
            {
                "Interview": interview.interview_identifier,
                "Segment": interview.segment,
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



def render_belief_step():
    """
    Step 2, human checkpoint 1: record beliefs before the agent reads anything.
    """

    streamlit.header("2. Your beliefs (checkpoint 1)")
    streamlit.markdown(
        "Before the agent reads anything, write down what you expect your customers to say. "
        "Your beliefs are locked once recorded, and the analysis never sees them. "
        "At the end you will see whether the evidence supports them."
    )

    beliefs = streamlit.session_state["beliefs"]
    is_recorded = beliefs is not None
    is_analysed = streamlit.session_state["analysis_result"] is not None

    if not is_recorded and streamlit.session_state["loaded_source"] == "sample":
        streamlit.button("Fill in the sample founder's beliefs", key = "use_sample_beliefs", on_click = fill_sample_beliefs)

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
    Step 3: run the analysis, then show its figures, notes and AI calls.
    """

    streamlit.header("3. Analysis")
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
    trace_summary = app_support.summarise_trace(trace = analysis_result.trace)
    # a run whose every reply came from the stored recording took no model time, which "0 s" would hide
    is_replayed = bool(analysis_result.trace) and trace_summary["live_call_count"] == 0

    # the run-time column is widest so that "replayed" is not cut off
    metric_columns = streamlit.columns([1, 1.2, 0.8, 1, 1.3])
    metric_columns[0].metric("Interviews", len(analysis_result.interviews))
    metric_columns[1].metric("Quotes verified", f"{verified_count} of {len(evidence)}")
    metric_columns[2].metric("Themes", len(analysis_result.themes))
    metric_columns[3].metric("Leading questions", len(analysis_result.leading_questions))
    metric_columns[4].metric(
        "Run time",
        "replayed" if is_replayed else f"{streamlit.session_state['analysis_seconds']:.0f} s",
        help = "Every model reply came from a stored live run of the sample, so there was nothing to wait for." if is_replayed else None
    )

    if analysis_result.analysis_notes:
        with streamlit.expander(f"Notes from the run ({len(analysis_result.analysis_notes)})"):
            for note in analysis_result.analysis_notes:
                streamlit.markdown(f"- {app_support.escape_markdown(note)}")

    with streamlit.expander("What the AI did: every call, its model and its tokens"):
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

    language_model_client = app_support.build_language_model_client(
        client_parameters = app_support.add_privacy_settings(client_parameters = client_parameters, loaded_source = streamlit.session_state["loaded_source"]),
        api_key = api_key_override
    )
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

    streamlit.subheader(f"{theme_identifier}: {app_support.escape_markdown(theme.title)}")
    streamlit.markdown(
        f"{STRENGTH_DISPLAY[theme_assessment.strength]} · backed by {theme_assessment.interviewee_count} "
        f"of {theme_assessment.total_interviewee_count} interviewees"
    )
    streamlit.markdown(app_support.escape_markdown(theme.description))
    streamlit.markdown(
        "\n".join(f"- {app_support.escape_markdown(reason)}" for reason in theme_assessment.reasons)
        + "".join(f"\n- :orange[Warning: {app_support.escape_markdown(flag)}]" for flag in theme_assessment.flags)
    )

    theme_evidence = [evidence_by_identifier[identifier] for identifier in theme.evidence_identifiers if identifier in evidence_by_identifier]
    streamlit.markdown("**What interviewees said**")
    for evidence_item in theme_evidence[:QUOTES_SHOWN_PER_THEME]:
        render_quote(evidence_item = evidence_item)
    if len(theme_evidence) > QUOTES_SHOWN_PER_THEME:
        with streamlit.expander(f"{len(theme_evidence) - QUOTES_SHOWN_PER_THEME} more quotes"):
            for evidence_item in theme_evidence[QUOTES_SHOWN_PER_THEME:]:
                render_quote(evidence_item = evidence_item)

    streamlit.markdown("**What points the other way**")
    counter_links = [counter_link for counter_link in theme.counter_evidence if counter_link.evidence_identifier in evidence_by_identifier]
    if counter_links:
        for counter_link in counter_links:
            render_quote(evidence_item = evidence_by_identifier[counter_link.evidence_identifier], reason = counter_link.reason)
    else:
        streamlit.caption("No counter-evidence was found. That means unchallenged, not proven.")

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



def render_review_step():
    """
    Step 4, human checkpoint 2: the founder decides on every theme.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}

    streamlit.header("4. Decide on every theme (checkpoint 2)")
    streamlit.markdown(
        "The agent proposes; you decide. Themes are ordered from the best to the worst supported. "
        "Read the quotes and the counter-evidence, then accept, merge, reject or ask for more evidence."
    )

    if analysis_result.leading_questions:
        with streamlit.expander(f"Interview quality: {len(analysis_result.leading_questions)} leading or hypothetical questions"):
            streamlit.caption("Answers to these questions count as weaker evidence. Ask the neutral version next time.")
            for leading_question in analysis_result.leading_questions:
                streamlit.markdown(
                    f"- Interview {leading_question.interview_identifier}: \"{app_support.escape_markdown(leading_question.question_text)}\"  \n"
                    f"  {app_support.escape_markdown(leading_question.reason)} Try instead: \"{app_support.escape_markdown(leading_question.neutral_rewrite)}\""
                )

    for theme in analysis_result.themes:
        with streamlit.container(border = True):
            render_theme_card(theme = theme, evidence_by_identifier = evidence_by_identifier, themes = analysis_result.themes)

    excluded_evidence = [evidence_item for evidence_item in analysis_result.evidence if not evidence_item.is_verified]
    if excluded_evidence:
        with streamlit.expander(f"Quotes the agent got wrong ({len(excluded_evidence)}, excluded)"):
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

    if analysis_result.ungrouped_evidence_identifiers:
        with streamlit.expander(f"Verified evidence outside every theme ({len(analysis_result.ungrouped_evidence_identifiers)})"):
            for identifier in analysis_result.ungrouped_evidence_identifiers:
                render_quote(evidence_item = evidence_by_identifier[identifier])



def render_report_step(client_parameters: dict, api_key_override: str):
    """
    Step 5: compare the beliefs with the decided themes and build the report.
    """

    analysis_result = streamlit.session_state["analysis_result"]
    decisions = collect_decisions(analysis_result = analysis_result)
    undecided_count = len(analysis_result.themes) - len(decisions)

    streamlit.header("5. Your report")

    is_allowed = undecided_count == 0
    if undecided_count:
        streamlit.warning(f"{undecided_count} of {len(analysis_result.themes)} themes have no decision yet.")
        is_allowed = streamlit.checkbox("Build the report anyway; undecided themes are listed as undecided", key = "allow_undecided")

    if streamlit.button("Build my report", key = "build_report", type = "primary", disabled = not is_allowed):
        language_model_client = app_support.build_language_model_client(
            client_parameters = app_support.add_privacy_settings(client_parameters = client_parameters, loaded_source = streamlit.session_state["loaded_source"]),
            api_key = api_key_override
        )
        evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)
        generated_at = current_timestamp()

        with streamlit.spinner("Comparing your beliefs with the evidence and preparing questions for the next round"):
            report_markdown, belief_checks, _ = app_support.build_founder_report(
                evidence_pipeline = evidence_pipeline,
                analysis_result = analysis_result,
                decisions = decisions,
                beliefs = streamlit.session_state["beliefs"],
                generated_at = generated_at
            )

        streamlit.session_state["report_markdown"] = report_markdown
        streamlit.session_state["belief_checks"] = belief_checks
        streamlit.session_state["report_generated_at"] = generated_at

    report_markdown = streamlit.session_state["report_markdown"]
    if report_markdown is None:
        return

    streamlit.caption(f"Built {streamlit.session_state['report_generated_at']}. Change a decision and build again to update it.")

    streamlit.subheader("Your beliefs against the evidence")
    for belief_check in streamlit.session_state["belief_checks"]:
        with streamlit.container(border = True):
            streamlit.markdown(f"**{belief_check.belief_identifier}: \"{app_support.escape_markdown(belief_check.belief_text)}\"**")
            streamlit.markdown(VERDICT_DISPLAY[belief_check.verdict])
            streamlit.markdown(app_support.escape_markdown(belief_check.explanation))

    download_columns = streamlit.columns(2)
    download_columns[0].download_button(
        "Download the report (Markdown)",
        data = report_markdown,
        file_name = "evidence_ledger_report.md",
        mime = "text/markdown",
        key = "download_report"
    )
    download_columns[1].download_button(
        "Download all data (JSON)",
        data = app_support.build_export_data(analysis_result = analysis_result, decisions = decisions, beliefs = streamlit.session_state["beliefs"]),
        file_name = "evidence_ledger_data.json",
        mime = "application/json",
        key = "download_data"
    )

    with streamlit.container(border = True):
        # dollar signs would otherwise start mathematical notation in Streamlit's Markdown
        streamlit.markdown(report_markdown.replace("$", "\\$"))



def main():
    """
    Lay out the app from top to bottom, showing each step once the previous one is done.
    """

    streamlit.set_page_config(page_title = "Evidence Ledger", page_icon = "\U0001F9FE", layout = "centered")
    initialise_session_state()

    client_parameters, api_key_override = render_sidebar()
    render_introduction()
    render_interview_step()

    if not streamlit.session_state["interviews"]:
        return

    render_belief_step()
    render_analysis_step(client_parameters = client_parameters, api_key_override = api_key_override)

    if streamlit.session_state["analysis_result"] is None:
        return

    render_review_step()
    render_report_step(client_parameters = client_parameters, api_key_override = api_key_override)



main()
