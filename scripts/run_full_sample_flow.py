"""
Run the complete flow on the sample interviews with the real model and save everything.

The script plays the founder with a fixed, documented policy so that the run
is reproducible: strong and moderate themes are accepted, weak themes are
marked as needing more evidence. It saves the analysis, the belief checks, the
suggested questions and the report, and prints the figures used in the
Time-Saved Report and the AI Disclosure Statement.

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
from evidence_ledger import pipeline
from evidence_ledger import schemas


DECISION_POLICY = {"strong": "accept", "moderate": "accept", "weak": "needs_more_evidence"}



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
    venture_idea, belief_texts = app_support.load_sample_beliefs()
    recorded_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    beliefs = app_support.build_beliefs(belief_texts = belief_texts, recorded_at = recorded_at)

    started_at = time.monotonic()
    analysis_result = evidence_pipeline.analyse_interviews(
        interviews = interviews,
        progress_callback = lambda message, fraction: print(f"[{fraction:4.0%}] {message}", flush = True)
    )
    analysis_seconds = time.monotonic() - started_at

    decided_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    decisions = {
        theme.theme_identifier: schemas.FounderDecision(
            theme_identifier = theme.theme_identifier,
            decision = DECISION_POLICY[theme.assessment.strength],
            note = "Decided by the scripted test policy, not by a person.",
            decided_at = decided_at
        )
        for theme in analysis_result.themes
    }

    report_started_at = time.monotonic()
    report_markdown, belief_checks, reviewed_themes = app_support.build_founder_report(
        evidence_pipeline = evidence_pipeline,
        analysis_result = analysis_result,
        decisions = decisions,
        beliefs = beliefs,
        generated_at = decided_at
    )
    report_seconds = time.monotonic() - report_started_at

    (output_directory / "analysis.json").write_text(analysis_result.model_dump_json(indent = 2), encoding = "utf-8")
    (output_directory / "belief_checks.json").write_text(json.dumps([check.model_dump(mode = "json") for check in belief_checks], indent = 2, ensure_ascii = False), encoding = "utf-8")
    (output_directory / "report.md").write_text(report_markdown, encoding = "utf-8")
    (output_directory / "trace.json").write_text(json.dumps([entry.model_dump(mode = "json") for entry in language_model_client.trace], indent = 2), encoding = "utf-8")

    print(f"\nAnalysis: {analysis_seconds:.1f} s. Report steps: {report_seconds:.1f} s.")
    for theme in analysis_result.themes:
        print(f"  {theme.theme_identifier} [{theme.assessment.strength}, {theme.assessment.interviewee_count}]: {theme.title} (counter {theme.assessment.counter_evidence_count})")
    for belief_check in belief_checks:
        print(f"  {belief_check.belief_identifier} {belief_check.verdict}: {belief_check.explanation}")
    trace_summary = app_support.summarise_trace(trace = language_model_client.trace)
    print(f"Trace: {trace_summary}")
    print(f"Rate-limit waits: {sum(entry.rate_limit_wait_seconds for entry in language_model_client.trace):.1f} s, invalid replies: {sum(entry.invalid_reply_count for entry in language_model_client.trace)}")
    print(f"Saved to {output_directory}")

    return 0



if __name__ == "__main__":
    sys.exit(main())
