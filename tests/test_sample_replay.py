"""
Check that the recorded sample run in ``data/sample_run_cache`` still replays without any API key.

If a prompt, a model setting or a sample interview changes, the recorded
replies no longer match and this test fails. The fix is to record the sample
run again with ``python scripts/run_full_sample_flow.py --record-directory data/sample_run_cache``.
"""

from evidence_ledger import app_support
from evidence_ledger import language_model
from evidence_ledger import pipeline
from evidence_ledger import question_review
from evidence_ledger import schemas


# the same scripted decisions as in scripts/run_full_sample_flow.py, which recorded the replies
DECISION_POLICY = {"strong": "accept", "moderate": "accept", "weak": "needs_more_evidence"}



def test_the_recorded_sample_flow_replays_without_any_api_key(tmp_path):

    language_model_client = language_model.LanguageModelClient(
        client_parameters = {
            "api_key_environment_variable": "EVIDENCE_LEDGER_KEY_THAT_IS_NEVER_SET",
            "cache_directory": str(tmp_path / "empty_cache"),
            "read_only_cache_directories": [str(app_support.SAMPLE_CACHE_DIRECTORY)],
            "is_cache_write_enabled": False
        }
    )
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = language_model_client)
    sample_founder = app_support.load_sample_founder()
    beliefs = app_support.build_beliefs(belief_texts = sample_founder["beliefs"], recorded_at = "2026-12-01 10:00:00 UTC")

    question_check = question_review.QuestionReviewer(language_model_client = language_model_client).review_questions(
        question_texts = sample_founder["planned_questions"],
        beliefs = beliefs
    )
    analysis_result = evidence_pipeline.analyse_interviews(interviews = app_support.load_sample_interviews())
    decisions = {
        theme.theme_identifier: schemas.FounderDecision(
            theme_identifier = theme.theme_identifier,
            decision = DECISION_POLICY[theme.assessment.strength],
            decided_at = "2026-12-01 10:05:00 UTC"
        )
        for theme in analysis_result.themes
    }
    comparison = app_support.compare_with_beliefs(
        evidence_pipeline = evidence_pipeline,
        analysis_result = analysis_result,
        decisions = decisions,
        beliefs = beliefs
    )

    assert language_model_client.trace
    assert all(trace_entry.is_cache_hit for trace_entry in language_model_client.trace)
    assert question_check.trace and not any("built-in rules only" in note for note in question_check.notes)
    assert len(analysis_result.themes) >= 5

    verified_count = sum(evidence_item.is_verified for evidence_item in analysis_result.evidence)
    assert verified_count >= 0.95 * len(analysis_result.evidence)
    assert not any("no API key" in note for note in comparison["notes"])
    assert all(belief_check.explanation != "Not compared, because no API key is set." for belief_check in comparison["belief_checks"])

    # the recorded run finds every test case planted in the sample; a new recording must not do worse
    planted_case_report = app_support.score_sample_run(
        analysis_result = analysis_result,
        belief_checks = comparison["belief_checks"],
        question_check = question_check
    )
    assert planted_case_report.found_count == planted_case_report.planted_count
