"""
Run the complete flow on the sample interviews with the real model and save everything.

The script plays the founder with a fixed, documented policy so that the run
is reproducible: the sample questions are checked before the interviews,
strong and moderate themes are accepted, weak themes are marked as needing
more evidence, and the decision on the idea is to run another round of
interviews. It saves the question check, the analysis, the belief checks, the
report and the exports, and prints the figures used in the Time-Saved Report
and the AI Disclosure Statement.

Usage
-----
python scripts/run_full_sample_flow.py --output-directory outputs/full_flow
"""

import argparse
import datetime
import json
import pathlib
import sys
import time

import dotenv

PROJECT_DIRECTORY = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIRECTORY))

from evidence_ledger import app_support
from evidence_ledger import idea_decision
from evidence_ledger import interview_quality
from evidence_ledger import pipeline
from evidence_ledger import question_review
from evidence_ledger import schemas


DECISION_POLICY = {"strong": "accept", "moderate": "accept", "weak": "needs_more_evidence"}
IDEA_DECISION_KIND = "more_interviews"
SCRIPTED_NOTE = "Decided by the scripted test policy, not by a person."



def current_timestamp() -> str:
    """
    Return the current UTC time in the form the app uses.
    """

    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")



def main() -> int:

    sys.stdout.reconfigure(encoding = "utf-8", errors = "replace")
    dotenv.load_dotenv(PROJECT_DIRECTORY / ".env")

    argument_parser = argparse.ArgumentParser(description = "Run the full Evidence Ledger flow on the sample interviews.")
    argument_parser.add_argument("--output-directory", default = "outputs/full_flow")
    argument_parser.add_argument("--reasoning-effort", default = None, choices = ["low", "medium", "high"], help = "Reasoning effort for the gpt-oss models.")
    argument_parser.add_argument("--record-directory", default = None, help = "Copy every reply the run uses into this directory, for example data/sample_run_cache.")
    arguments = argument_parser.parse_args()

    output_directory = PROJECT_DIRECTORY / arguments.output_directory
    output_directory.mkdir(parents = True, exist_ok = True)

    client_parameters = {}
    if arguments.record_directory:
        client_parameters["recording_directory"] = str(PROJECT_DIRECTORY / arguments.record_directory)
    if arguments.reasoning_effort:
        client_parameters["model_request_options"] = {
            "openai/gpt-oss-120b": {"reasoning_effort": arguments.reasoning_effort},
            "openai/gpt-oss-20b": {"reasoning_effort": arguments.reasoning_effort}
        }

    language_model_client = app_support.build_language_model_client(client_parameters = client_parameters)
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)
    interviews = app_support.load_sample_interviews()
    sample_founder = app_support.load_sample_founder()
    beliefs = app_support.build_beliefs(belief_texts = sample_founder["beliefs"], recorded_at = current_timestamp())

    question_started_at = time.monotonic()
    question_check = question_review.QuestionReviewer(language_model_client = language_model_client).review_questions(
        question_texts = sample_founder["planned_questions"],
        beliefs = beliefs
    )
    question_seconds = time.monotonic() - question_started_at

    started_at = time.monotonic()
    analysis_result = evidence_pipeline.analyse_interviews(
        interviews = interviews,
        progress_callback = lambda message, fraction: print(f"[{fraction:4.0%}] {message}", flush = True)
    )
    analysis_seconds = time.monotonic() - started_at

    decided_at = current_timestamp()
    decisions = {
        theme.theme_identifier: schemas.FounderDecision(
            theme_identifier = theme.theme_identifier,
            decision = DECISION_POLICY[theme.assessment.strength],
            note = SCRIPTED_NOTE,
            decided_at = decided_at
        )
        for theme in analysis_result.themes
    }

    report_started_at = time.monotonic()
    comparison = app_support.compare_with_beliefs(
        evidence_pipeline = evidence_pipeline,
        analysis_result = analysis_result,
        decisions = decisions,
        beliefs = beliefs
    )
    report_seconds = time.monotonic() - report_started_at

    decision_options = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison)
    chosen_option = next(option for option in decision_options if option.kind == IDEA_DECISION_KIND)
    chosen_idea_decision = idea_decision.build_idea_decision(option = chosen_option, reason = SCRIPTED_NOTE, decided_at = current_timestamp())
    outputs = app_support.build_founder_report(
        analysis_result = analysis_result,
        beliefs = beliefs,
        comparison = comparison,
        generated_at = current_timestamp(),
        chosen_idea_decision = chosen_idea_decision,
        decision_options = decision_options,
        venture_idea = sample_founder["venture_idea"]
    )

    (output_directory / "question_check.json").write_text(question_check.model_dump_json(indent = 2), encoding = "utf-8")
    (output_directory / "analysis.json").write_text(analysis_result.model_dump_json(indent = 2), encoding = "utf-8")
    (output_directory / "belief_checks.json").write_text(json.dumps([check.model_dump(mode = "json") for check in comparison["belief_checks"]], indent = 2, ensure_ascii = False), encoding = "utf-8")
    (output_directory / "report.md").write_text(outputs["report_markdown"], encoding = "utf-8")
    (output_directory / "summary.md").write_text(outputs["summary_markdown"], encoding = "utf-8")
    (output_directory / "summary.html").write_text(outputs["summary_html"], encoding = "utf-8")
    (output_directory / "quotes.csv").write_text(outputs["quotes_csv"], encoding = "utf-8")
    (output_directory / "trace.json").write_text(json.dumps([entry.model_dump(mode = "json") for entry in language_model_client.trace], indent = 2), encoding = "utf-8")

    print(f"\nQuestion check: {question_seconds:.1f} s. Analysis: {analysis_seconds:.1f} s. Report steps: {report_seconds:.1f} s.")
    for reviewed_question in question_check.questions:
        print(f"  Q{reviewed_question.question_number} [{reviewed_question.severity}, {reviewed_question.issue}, {reviewed_question.topic}] {reviewed_question.question_text}")
    print(f"  Beliefs tested: {question_check.tested_belief_identifiers}; missing topics: {question_check.missing_topics}")
    for suggestion in question_check.untested_belief_suggestions:
        print(f"  Untested {suggestion.belief_identifier}: {suggestion.question}")

    evidence_kinds = {}
    for evidence_item in analysis_result.evidence:
        if evidence_item.is_verified:
            evidence_kinds[evidence_item.kind] = evidence_kinds.get(evidence_item.kind, 0) + 1
    verified_count = sum(evidence_item.is_verified for evidence_item in analysis_result.evidence)
    print(f"Quotes: {verified_count} of {len(analysis_result.evidence)} verified; by kind {evidence_kinds}")
    for theme in analysis_result.themes:
        print(f"  {theme.theme_identifier} [{theme.assessment.strength}, {theme.assessment.interviewee_count}]: {theme.title} (counter {theme.assessment.counter_evidence_count})")
    print(f"Leading questions: {[(leading_question.question_identifier, leading_question.issue) for leading_question in analysis_result.leading_questions]}")
    for feedback in interview_quality.measure_interviews(interviews = analysis_result.interviews, leading_questions = analysis_result.leading_questions):
        print(f"  Interview {feedback.interview_identifier}: interviewer {feedback.interviewer_share:.0%}, early pitch {feedback.early_pitch_turn_identifier}, long turns {feedback.long_statement_count}")
    for belief_check in comparison["belief_checks"]:
        print(f"  {belief_check.belief_identifier} {belief_check.verdict}: {belief_check.explanation}")
    print(f"Suggestions: {[suggestion.text for suggestion in comparison['segment_analysis'].suggestions]}")
    trace_summary = app_support.summarise_trace(trace = language_model_client.trace)
    print(f"Trace: {trace_summary}")
    print(f"Rate-limit waits: {sum(entry.rate_limit_wait_seconds for entry in language_model_client.trace):.1f} s, invalid replies: {sum(entry.invalid_reply_count for entry in language_model_client.trace)}")
    print(f"Saved to {output_directory}")

    return 0



if __name__ == "__main__":
    sys.exit(main())
