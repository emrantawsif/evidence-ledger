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

from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import report
from evidence_ledger import schemas
from evidence_ledger import transcripts


PROJECT_DIRECTORY = pathlib.Path(__file__).resolve().parent.parent
SAMPLE_DIRECTORY = PROJECT_DIRECTORY / "data" / "sample_interviews"
SAMPLE_CACHE_DIRECTORY = PROJECT_DIRECTORY / "data" / "sample_run_cache"
RUNTIME_CACHE_DIRECTORY = PROJECT_DIRECTORY / "cache" / "language_model"
API_KEY_NAME = "GROQ_API_KEY"
FAKE_MODEL_VARIABLE = "EVIDENCE_LEDGER_FAKE_MODEL"
MAXIMUM_UPLOADED_INTERVIEWS = 20
MAXIMUM_TRANSCRIPT_CHARACTERS = 30_000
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



def load_sample_beliefs() -> Tuple[str, List[str]]:
    """
    Return the sample founder's venture idea and beliefs.
    """

    sample_data = json.loads((SAMPLE_DIRECTORY / "founder_beliefs.json").read_text(encoding = "utf-8"))
    return sample_data["venture_idea"], list(sample_data["beliefs"])



def parse_uploaded_transcripts(uploaded_transcripts: List[Tuple[str, bytes]]) -> Tuple[List[schemas.Interview], List[str]]:
    """
    Parse uploaded transcript files, collecting a readable error for each file that fails.

    Parameters
    ----------
    uploaded_transcripts : list of tuple of (str, bytes)
        The file name and raw content of each uploaded file.

    Returns
    -------
    tuple of (list of Interview, list of str)
        The parsed interviews in identifier order, and the error messages.
    """

    transcript_parser = transcripts.TranscriptParser()
    interviews = []
    errors = []

    if len(uploaded_transcripts) > MAXIMUM_UPLOADED_INTERVIEWS:
        errors.append(f"Only the first {MAXIMUM_UPLOADED_INTERVIEWS} files are used.")
        uploaded_transcripts = uploaded_transcripts[:MAXIMUM_UPLOADED_INTERVIEWS]

    seen_identifiers = set()
    for file_name, file_bytes in uploaded_transcripts:
        try:
            transcript_text = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            errors.append(f"{file_name}: the file is not UTF-8 text.")
            continue

        if len(transcript_text) > MAXIMUM_TRANSCRIPT_CHARACTERS:
            errors.append(f"{file_name}: the transcript is longer than {MAXIMUM_TRANSCRIPT_CHARACTERS:,} characters.")
            continue

        try:
            interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = file_name)
        except ValueError as error:
            errors.append(str(error))
            continue

        if interview.interview_identifier in seen_identifiers:
            errors.append(f"{file_name}: the interview number {interview.interview_identifier} is already used by another file.")
            continue

        seen_identifiers.add(interview.interview_identifier)
        interviews.append(interview)

    interviews.sort(key = lambda interview: interview.interview_identifier)
    return interviews, errors



def build_beliefs(belief_texts: List[str], recorded_at: str) -> List[schemas.Belief]:
    """
    Turn the founder's typed beliefs into numbered, time-stamped beliefs.
    """

    cleaned_texts = [belief_text.strip() for belief_text in belief_texts if belief_text and belief_text.strip()]
    return [
        schemas.Belief(belief_identifier = f"B{belief_index + 1}", text = belief_text, recorded_at = recorded_at)
        for belief_index, belief_text in enumerate(cleaned_texts)
    ]



def build_founder_report(
        evidence_pipeline: pipeline.EvidenceLedgerPipeline,
        analysis_result: schemas.AnalysisResult,
        decisions: Dict[str, schemas.FounderDecision],
        beliefs: List[schemas.Belief],
        generated_at: str
) -> Tuple[str, List[schemas.BeliefCheck], List[schemas.ReviewedTheme]]:
    """
    Apply the decisions, compare the beliefs, suggest next questions and build the report.

    Without an API key, the comparison and the suggestions are skipped with a
    note rather than failing, so a replayed sample analysis still produces a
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
    generated_at : str
        The time stamp printed on the report.

    Returns
    -------
    tuple of (str, list of BeliefCheck, list of ReviewedTheme)
        The Markdown report, the belief checks and the reviewed themes.
    """

    extra_notes = []
    reviewed_themes = evidence_pipeline.build_reviewed_themes(analysis_result = analysis_result, decisions = decisions)

    try:
        belief_checks = evidence_pipeline.check_beliefs(beliefs = beliefs, analysis_result = analysis_result, reviewed_themes = reviewed_themes)
    except language_model.ApiKeyError:
        extra_notes.append("Your beliefs were not compared with the evidence because no API key is set.")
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
        extra_notes.extend(question_notes)
    except language_model.ApiKeyError:
        next_questions = []
        extra_notes.append("No questions for the next round were suggested because no API key is set.")

    report_markdown = report.ReportBuilder().build_markdown(
        analysis_result = analysis_result,
        reviewed_themes = reviewed_themes,
        beliefs = beliefs,
        belief_checks = belief_checks,
        next_questions = next_questions,
        generated_at = generated_at,
        extra_notes = extra_notes
    )

    return report_markdown, belief_checks, reviewed_themes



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
        beliefs: List[schemas.Belief]
) -> str:
    """
    Serialise the analysis, the beliefs and the decisions as JSON for download.
    """

    export_data = {
        "beliefs": [belief.model_dump(mode = "json") for belief in beliefs],
        "decisions": {theme_identifier: decision.model_dump(mode = "json") for theme_identifier, decision in decisions.items()},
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
