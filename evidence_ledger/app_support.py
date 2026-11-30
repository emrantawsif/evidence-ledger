"""
Helpers that keep the Streamlit app thin and testable.

Everything here works outside Streamlit's script runner, so the logic behind
each screen can be tested directly, and ``app.py`` only arranges widgets.
"""

import json
import os
import pathlib
import re
from typing import Dict, List, Optional, Tuple

import dotenv
import streamlit

from evidence_ledger import evaluation
from evidence_ledger import idea_decision
from evidence_ledger import interview_quality
from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import report
from evidence_ledger import schemas
from evidence_ledger import segments
from evidence_ledger import summary
from evidence_ledger import transcripts


PROJECT_DIRECTORY = pathlib.Path(__file__).resolve().parent.parent
SAMPLE_DIRECTORY = PROJECT_DIRECTORY / "data" / "sample_interviews"
SAMPLE_CACHE_DIRECTORY = PROJECT_DIRECTORY / "data" / "sample_run_cache"
PLANTED_CASES_PATH = SAMPLE_DIRECTORY / "planted_cases.json"
RUNTIME_CACHE_DIRECTORY = PROJECT_DIRECTORY / "cache" / "language_model"
API_KEY_NAME = "GROQ_API_KEY"
FAKE_MODEL_VARIABLE = "EVIDENCE_LEDGER_FAKE_MODEL"
MAXIMUM_UPLOADED_INTERVIEWS = 20
MAXIMUM_TRANSCRIPT_CHARACTERS = 120_000
MARKDOWN_SPECIAL_CHARACTERS = re.compile(r"([\\`*_\[\]#<>|~$])")



def is_fake_model_enabled() -> bool:
    """
    Return whether the development switch for the fake language model is on.
    """

    return os.environ.get(FAKE_MODEL_VARIABLE, "").strip() == "1"



def read_configured_api_key() -> str:
    """
    Return the API key from Streamlit's secrets, the environment or the local ``.env`` file.

    Returns
    -------
    str
        The key, or an empty string if none is configured.
    """

    dotenv.load_dotenv(PROJECT_DIRECTORY / ".env")

    try:
        if API_KEY_NAME in streamlit.secrets:
            return str(streamlit.secrets[API_KEY_NAME]).strip()
    except Exception:
        # outside Streamlit Community Cloud there is usually no secrets file, which is expected
        pass

    return os.environ.get(API_KEY_NAME, "").strip()



def build_language_model_client(
        client_parameters: Optional[dict] = None,
        api_key: Optional[str] = None
):
    """
    Build the language-model client the app uses.

    The committed sample cache is always searched, so the sample analysis can
    be replayed without an API key once it has been recorded.

    Parameters
    ----------
    client_parameters : dict, optional
        Overrides for the client, such as the endpoint and the models.
    api_key : str, optional
        A key typed into the app for this session; it takes precedence over
        the configured key.

    Returns
    -------
    LanguageModelClient or FakeLanguageModelClient
        The client. The fake client is returned only when the development
        switch is on.
    """

    if is_fake_model_enabled():
        # the fake client lives with the tests and is imported only for local development
        from tests import fakes
        return fakes.FakeLanguageModelClient()

    parameters = {
        "cache_directory": str(RUNTIME_CACHE_DIRECTORY),
        "read_only_cache_directories": [str(SAMPLE_CACHE_DIRECTORY)]
    }
    parameters.update(client_parameters or {})

    return language_model.LanguageModelClient(
        client_parameters = parameters,
        api_key = (api_key or "").strip() or read_configured_api_key() or None
    )



def add_privacy_settings(client_parameters: dict, loaded_source: Optional[str]) -> dict:
    """
    Return the client parameters with disk caching limited to the synthetic sample.

    Replies quote the transcripts, so the analysis of a founder's own
    interviews is never written to the server's disk.

    Parameters
    ----------
    client_parameters : dict
        The parameters chosen in the sidebar.
    loaded_source : str or None
        ``"sample"`` for the synthetic interviews, ``"upload"`` for the founder's own.

    Returns
    -------
    dict
        A copy of the parameters with ``is_cache_write_enabled`` set.
    """

    private_parameters = dict(client_parameters)
    private_parameters["is_cache_write_enabled"] = loaded_source == "sample"
    return private_parameters



def load_sample_interviews() -> List[schemas.Interview]:
    """
    Load and scrub the ten synthetic sample interviews.
    """

    return transcripts.TranscriptParser().load_directory(directory_path = str(SAMPLE_DIRECTORY))



def load_sample_founder() -> dict:
    """
    Return the sample founder's venture idea, beliefs and planned interview questions.
    """

    return json.loads((SAMPLE_DIRECTORY / "founder_beliefs.json").read_text(encoding = "utf-8"))



def load_sample_beliefs() -> Tuple[str, List[str]]:
    """
    Return the sample founder's venture idea and beliefs.
    """

    sample_data = load_sample_founder()
    return sample_data["venture_idea"], list(sample_data["beliefs"])



def prepare_uploaded_transcripts(uploaded_transcripts: List[Tuple[str, bytes]]) -> Tuple[List[schemas.ConversationDraft], List[str]]:
    """
    Read uploaded transcript files of any supported format, collecting a readable error for each file that fails.

    A file in Evidence Ledger's own format becomes an interview straight away.
    Any other file is split into speaker turns, with a first guess at who the
    interviewer is; it becomes an interview once the founder confirms the
    speakers and names the customer group.

    Parameters
    ----------
    uploaded_transcripts : list of tuple of (str, bytes)
        The file name and raw content of each uploaded file.

    Returns
    -------
    tuple of (list of ConversationDraft, list of str)
        One draft per readable file, in upload order, and the error messages.
    """

    transcript_parser = transcripts.TranscriptParser()
    conversation_reader = transcripts.ConversationReader()
    drafts = []
    errors = []

    if len(uploaded_transcripts) > MAXIMUM_UPLOADED_INTERVIEWS:
        errors.append(f"Only the first {MAXIMUM_UPLOADED_INTERVIEWS} files are used.")
        uploaded_transcripts = uploaded_transcripts[:MAXIMUM_UPLOADED_INTERVIEWS]

    seen_identifiers = set()
    for file_name, file_bytes in uploaded_transcripts:
        try:
            transcript_text = conversation_reader.read_text(file_name = file_name, file_bytes = file_bytes)
        except ValueError as error:
            errors.append(str(error))
            continue

        if len(transcript_text) > MAXIMUM_TRANSCRIPT_CHARACTERS:
            errors.append(f"{file_name}: the transcript is longer than {MAXIMUM_TRANSCRIPT_CHARACTERS:,} characters.")
            continue

        if transcripts.is_own_format(transcript_text = transcript_text):
            try:
                interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = file_name)
            except ValueError as error:
                errors.append(str(error))
                continue
            if interview.interview_identifier in seen_identifiers:
                errors.append(f"{file_name}: the interview number {interview.interview_identifier} is already used by another file.")
                continue
            seen_identifiers.add(interview.interview_identifier)
            drafts.append(
                schemas.ConversationDraft(
                    file_name = file_name,
                    interview = interview,
                    detected_format = "Evidence Ledger format",
                    character_count = len(transcript_text)
                )
            )
            continue

        utterances, detected_format = conversation_reader.read_utterances(transcript_text = transcript_text)
        speaker_turn_counts = {}
        for speaker_name, _ in utterances:
            speaker_turn_counts[speaker_name] = speaker_turn_counts.get(speaker_name, 0) + 1

        if len(speaker_turn_counts) < 2:
            errors.append(
                f"{file_name}: fewer than two speakers were found. Each turn needs the speaker's name, "
                "for example \"Lena: I send invoices by hand.\", as Zoom, Teams, Google Meet and Otter transcripts have."
            )
            continue

        drafts.append(
            schemas.ConversationDraft(
                file_name = file_name,
                utterances = [[speaker_name, turn_text] for speaker_name, turn_text in utterances],
                speaker_turn_counts = speaker_turn_counts,
                guessed_interviewer = conversation_reader.guess_interviewer(utterances = utterances),
                detected_format = detected_format,
                character_count = len(transcript_text)
            )
        )

    return drafts, errors



def build_uploaded_interviews(
        drafts: List[schemas.ConversationDraft],
        speaker_mappings: Dict[str, dict]
) -> Tuple[List[schemas.Interview], List[str]]:
    """
    Turn the drafts into interviews, using the founder's answers about each file.

    Parameters
    ----------
    drafts : list of ConversationDraft
        The drafts from ``prepare_uploaded_transcripts``.
    speaker_mappings : dict of str to dict
        For each file name of a draft without an interview: the
        ``interviewer_names``, the ``segment``, and optionally the ``role``
        and ``other_names``.

    Returns
    -------
    tuple of (list of Interview, list of str)
        The interviews, numbered and in identifier order, and the reasons any
        file is not used yet.
    """

    transcript_parser = transcripts.TranscriptParser()
    interviews = [draft.interview for draft in drafts if draft.interview is not None]
    used_identifiers = {interview.interview_identifier for interview in interviews}
    errors = []

    next_number = 1
    for draft in drafts:
        if draft.interview is not None:
            continue

        while f"{next_number:02d}" in used_identifiers:
            next_number += 1
        interview_identifier = f"{next_number:02d}"

        speaker_mapping = speaker_mappings.get(draft.file_name, {})
        try:
            interview = transcript_parser.build_interview(
                utterances = [(speaker_name, turn_text) for speaker_name, turn_text in draft.utterances],
                interview_identifier = interview_identifier,
                interviewer_names = list(speaker_mapping.get("interviewer_names", [])),
                segment = speaker_mapping.get("segment", ""),
                source_name = draft.file_name,
                role = speaker_mapping.get("role", ""),
                other_names = list(speaker_mapping.get("other_names", []))
            )
        except ValueError as error:
            errors.append(str(error))
            continue

        used_identifiers.add(interview_identifier)
        interviews.append(interview)

    interviews.sort(key = lambda interview: interview.interview_identifier)
    return interviews, errors



def score_sample_run(
        analysis_result: schemas.AnalysisResult,
        belief_checks: Optional[List[schemas.BeliefCheck]] = None,
        question_check: Optional[schemas.QuestionReview] = None
) -> schemas.PlantedCaseReport:
    """
    Score an analysis of the sample interviews against the test cases planted in them.

    Parameters
    ----------
    analysis_result : AnalysisResult
        The analysis of the ten sample interviews.
    belief_checks : list of BeliefCheck, optional
        The comparison of the sample founder's beliefs with the evidence, if made.
    question_check : QuestionReview, optional
        The check of the sample founder's planned questions, if made.

    Returns
    -------
    PlantedCaseReport
        The score for each kind of planted test case.
    """

    planted_cases = evaluation.load_planted_cases(planted_cases_path = str(PLANTED_CASES_PATH))
    return evaluation.PlantedCaseEvaluator(planted_cases = planted_cases).evaluate(
        analysis_result = analysis_result,
        belief_checks = belief_checks,
        question_check = question_check
    )



def build_beliefs(belief_texts: List[str], recorded_at: str) -> List[schemas.Belief]:
    """
    Turn the founder's typed beliefs into numbered, time-stamped beliefs.
    """

    cleaned_texts = [belief_text.strip() for belief_text in belief_texts if belief_text and belief_text.strip()]
    return [
        schemas.Belief(belief_identifier = f"B{belief_index + 1}", text = belief_text, recorded_at = recorded_at)
        for belief_index, belief_text in enumerate(cleaned_texts)
    ]



def compare_with_beliefs(
        evidence_pipeline: pipeline.EvidenceLedgerPipeline,
        analysis_result: schemas.AnalysisResult,
        decisions: Dict[str, schemas.FounderDecision],
        beliefs: List[schemas.Belief]
) -> dict:
    """
    Apply the theme decisions, compare the beliefs with the evidence and suggest next questions.

    Without an API key, the comparison and the suggestions are skipped with a
    note rather than failing, so a replayed sample analysis still reaches the
    report.

    Parameters
    ----------
    evidence_pipeline : EvidenceLedgerPipeline
        The pipeline, with its language-model client.
    analysis_result : AnalysisResult
        The analysis the founder reviewed.
    decisions : dict of str to FounderDecision
        The founder's decisions keyed by theme identifier.
    beliefs : list of Belief
        The beliefs recorded at the first checkpoint.

    Returns
    -------
    dict
        The ``reviewed_themes``, ``belief_checks``, ``next_questions``,
        ``segment_analysis`` and ``notes``.
    """

    notes = []
    reviewed_themes = evidence_pipeline.build_reviewed_themes(analysis_result = analysis_result, decisions = decisions)

    try:
        belief_checks = evidence_pipeline.check_beliefs(beliefs = beliefs, analysis_result = analysis_result, reviewed_themes = reviewed_themes)
    except language_model.ApiKeyError:
        notes.append("Your beliefs were not compared with the evidence because no API key is set.")
        belief_checks = [
            schemas.BeliefCheck(
                belief_identifier = belief.belief_identifier,
                belief_text = belief.text,
                recorded_at = belief.recorded_at,
                supporting_theme_identifiers = [],
                contradicting_theme_identifiers = [],
                supporting_interviewee_count = 0,
                contradicting_interviewee_count = 0,
                verdict = "unclear",
                explanation = "Not compared, because no API key is set."
            )
            for belief in beliefs
        ]

    try:
        next_questions, question_notes = evidence_pipeline.suggest_next_questions(reviewed_themes = reviewed_themes, belief_checks = belief_checks)
        notes.extend(question_notes)
    except language_model.ApiKeyError:
        next_questions = []
        notes.append("No questions for the next round were suggested because no API key is set.")

    return {
        "reviewed_themes": reviewed_themes,
        "belief_checks": belief_checks,
        "next_questions": next_questions,
        "segment_analysis": segments.SegmentAnalyser().analyse(analysis_result = analysis_result, reviewed_themes = reviewed_themes),
        "notes": notes
    }



def build_decision_options(analysis_result: schemas.AnalysisResult, comparison: dict) -> List[schemas.DecisionOption]:
    """
    List the next steps the founder can choose from at the third checkpoint, with the evidence for and against each.
    """

    return idea_decision.DecisionOptionBuilder().build_options(
        analysis_result = analysis_result,
        reviewed_themes = comparison["reviewed_themes"],
        belief_checks = comparison["belief_checks"],
        segment_analysis = comparison["segment_analysis"]
    )



def build_founder_report(
        analysis_result: schemas.AnalysisResult,
        beliefs: List[schemas.Belief],
        comparison: dict,
        generated_at: str,
        chosen_idea_decision: Optional[schemas.IdeaDecision] = None,
        decision_options: Optional[List[schemas.DecisionOption]] = None,
        venture_idea: str = ""
) -> dict:
    """
    Assemble the report and the short exports from the analysis and every decision.

    No language model is called here; everything comes from the analysis, the
    founder's decisions and the comparison with the beliefs.

    Parameters
    ----------
    analysis_result : AnalysisResult
        The analysis the founder reviewed.
    beliefs : list of Belief
        The beliefs recorded at the first checkpoint.
    comparison : dict
        The result of ``compare_with_beliefs``.
    generated_at : str
        The time stamp printed on the report.
    chosen_idea_decision : IdeaDecision, optional
        The founder's decision on the idea, from the third checkpoint.
    decision_options : list of DecisionOption, optional
        The options the founder weighed at the third checkpoint.
    venture_idea : str, optional
        The founder's one-line description of the idea, for the summary's title.

    Returns
    -------
    dict
        The ``report_markdown``, ``summary_markdown``, ``summary_html`` and
        ``quotes_csv``.
    """

    interview_feedback = interview_quality.measure_interviews(
        interviews = analysis_result.interviews,
        leading_questions = analysis_result.leading_questions
    )

    report_markdown = report.ReportBuilder().build_markdown(
        analysis_result = analysis_result,
        reviewed_themes = comparison["reviewed_themes"],
        beliefs = beliefs,
        belief_checks = comparison["belief_checks"],
        next_questions = comparison["next_questions"],
        generated_at = generated_at,
        extra_notes = comparison["notes"],
        segment_analysis = comparison["segment_analysis"],
        interview_feedback = interview_feedback,
        idea_decision = chosen_idea_decision,
        decision_options = decision_options
    )

    summary_builder = summary.SummaryBuilder()
    summary_content = summary_builder.build_content(
        analysis_result = analysis_result,
        reviewed_themes = comparison["reviewed_themes"],
        belief_checks = comparison["belief_checks"],
        next_questions = comparison["next_questions"],
        segment_analysis = comparison["segment_analysis"],
        idea_decision = chosen_idea_decision,
        venture_idea = venture_idea
    )

    return {
        "report_markdown": report_markdown,
        "summary_markdown": summary_builder.build_markdown(content = summary_content),
        "summary_html": summary_builder.build_html(content = summary_content),
        "quotes_csv": summary.build_quotes_csv(analysis_result = analysis_result, reviewed_themes = comparison["reviewed_themes"])
    }



def summarise_trace(trace: List[schemas.TraceEntry]) -> Dict[str, float]:
    """
    Summarise language-model calls for display and for the AI Disclosure Statement.
    """

    return {
        "call_count": len(trace),
        "live_call_count": sum(not trace_entry.is_cache_hit for trace_entry in trace),
        "prompt_tokens": sum(trace_entry.prompt_tokens for trace_entry in trace),
        "completion_tokens": sum(trace_entry.completion_tokens for trace_entry in trace),
        "seconds": round(sum(trace_entry.seconds for trace_entry in trace), 1)
    }



def build_export_data(
        analysis_result: schemas.AnalysisResult,
        decisions: Dict[str, schemas.FounderDecision],
        beliefs: List[schemas.Belief],
        belief_checks: Optional[List[schemas.BeliefCheck]] = None,
        chosen_idea_decision: Optional[schemas.IdeaDecision] = None
) -> str:
    """
    Serialise the analysis, the beliefs and every decision as JSON for download.
    """

    export_data = {
        "beliefs": [belief.model_dump(mode = "json") for belief in beliefs],
        "decisions": {theme_identifier: decision.model_dump(mode = "json") for theme_identifier, decision in decisions.items()},
        "belief_checks": [belief_check.model_dump(mode = "json") for belief_check in belief_checks or []],
        "idea_decision": chosen_idea_decision.model_dump(mode = "json") if chosen_idea_decision is not None else None,
        "analysis": analysis_result.model_dump(mode = "json")
    }

    return json.dumps(export_data, indent = 2, ensure_ascii = False)



def escape_markdown(text: str) -> str:
    """
    Escape the characters that Streamlit's Markdown would otherwise interpret.

    Quotes and titles come from transcripts and from a language model, so a
    stray asterisk or dollar sign must not change how they are displayed.
    """

    return MARKDOWN_SPECIAL_CHARACTERS.sub(r"\\\1", text)
