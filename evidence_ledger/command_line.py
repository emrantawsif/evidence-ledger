"""
Command-line entry points for development and measurement runs.

Usage
-----
List the models the configured endpoint offers::

    python -m evidence_ledger.command_line list-models

Analyse a directory of transcripts and save the result as JSON::

    python -m evidence_ledger.command_line analyse --directory data/sample_interviews --output outputs/sample_analysis.json
"""

import argparse
import pathlib
import sys
import time
from typing import List, Optional

import dotenv

from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import transcripts



def build_argument_parser() -> argparse.ArgumentParser:

    argument_parser = argparse.ArgumentParser(prog = "evidence_ledger", description = "Evidence Ledger development commands.")
    argument_parser.add_argument("--primary-model", default = None, help = "Override the primary model.")
    argument_parser.add_argument("--fallback-model", action = "append", default = None, help = "Override the fallback models (repeatable).")
    argument_parser.add_argument("--no-cache", action = "store_true", help = "Ignore and do not write the response cache.")

    subcommands = argument_parser.add_subparsers(dest = "command", required = True)
    subcommands.add_parser("list-models", help = "List the models the endpoint offers.")

    analyse_parser = subcommands.add_parser("analyse", help = "Analyse a directory of transcripts.")
    analyse_parser.add_argument("--directory", default = "data/sample_interviews", help = "The directory with the transcript files.")
    analyse_parser.add_argument("--output", default = "outputs/analysis.json", help = "Where to save the analysis as JSON.")

    return argument_parser



def build_client_parameters(arguments: argparse.Namespace) -> dict:

    client_parameters = {}
    if arguments.primary_model:
        client_parameters["primary_model"] = arguments.primary_model
    if arguments.fallback_model is not None:
        client_parameters["fallback_models"] = arguments.fallback_model
    if arguments.no_cache:
        client_parameters["is_cache_enabled"] = False

    return client_parameters



def run_analysis(directory: str, output_path: str, client_parameters: dict) -> int:
    """
    Analyse a directory of transcripts, print a summary and save the result.

    Parameters
    ----------
    directory : str
        The directory with the transcript files.
    output_path : str
        Where to save the analysis as JSON.
    client_parameters : dict
        Overrides for the language-model client.

    Returns
    -------
    int
        The process exit code.
    """

    interviews = transcripts.TranscriptParser().load_directory(directory_path = directory)
    language_model_client = language_model.LanguageModelClient(client_parameters = client_parameters)
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)

    started_at = time.monotonic()
    analysis_result = evidence_pipeline.analyse_interviews(
        interviews = interviews,
        progress_callback = lambda message, fraction: print(f"[{fraction:4.0%}] {message}", flush = True)
    )
    elapsed_seconds = time.monotonic() - started_at

    output_file = pathlib.Path(output_path)
    output_file.parent.mkdir(parents = True, exist_ok = True)
    output_file.write_text(analysis_result.model_dump_json(indent = 2), encoding = "utf-8")

    verified_count = sum(evidence_item.is_verified for evidence_item in analysis_result.evidence)
    print(f"\n{len(interviews)} interviews, {len(analysis_result.evidence)} quotes proposed, {verified_count} verified, {elapsed_seconds:.1f} s.")
    for theme in analysis_result.themes:
        people_text = "1 person" if theme.assessment.interviewee_count == 1 else f"{theme.assessment.interviewee_count} people"
        print(f"  {theme.theme_identifier} [{theme.assessment.strength}, {people_text}]: {theme.title}")
    print(f"Leading questions: {len(analysis_result.leading_questions)}")
    for note in analysis_result.analysis_notes:
        print(f"Note: {note}")

    live_entries = [trace_entry for trace_entry in analysis_result.trace if not trace_entry.is_cache_hit]
    print(
        f"Calls: {len(analysis_result.trace)} ({len(live_entries)} live). "
        f"Tokens: {sum(entry.prompt_tokens for entry in analysis_result.trace):,} prompt, "
        f"{sum(entry.completion_tokens for entry in analysis_result.trace):,} completion."
    )
    print(f"Saved to {output_file}")

    return 0



def main(argument_values: Optional[List[str]] = None) -> int:

    # model output can contain characters that the Windows console code page cannot show
    sys.stdout.reconfigure(encoding = "utf-8", errors = "replace")
    dotenv.load_dotenv()
    arguments = build_argument_parser().parse_args(argument_values)
    client_parameters = build_client_parameters(arguments = arguments)

    try:
        if arguments.command == "list-models":
            for model_identifier in language_model.LanguageModelClient(client_parameters = client_parameters).list_available_models():
                print(model_identifier)
            return 0

        return run_analysis(directory = arguments.directory, output_path = arguments.output, client_parameters = client_parameters)

    except language_model.ApiKeyError as error:
        print(f"API key problem: {error}", file = sys.stderr)
        return 2



if __name__ == "__main__":
    sys.exit(main())
