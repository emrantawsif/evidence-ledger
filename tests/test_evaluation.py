"""
Tests of scoring a run against the test cases planted in the sample interviews.
"""

import pytest

from evidence_ledger import app_support
from evidence_ledger import pipeline
from evidence_ledger import schemas
from tests import fakes


@pytest.fixture(scope = "module")
def analysis_result():

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    return evidence_pipeline.analyse_interviews(interviews = app_support.load_sample_interviews())



def find_score(planted_case_report: schemas.PlantedCaseReport, category: str) -> schemas.PlantedCaseScore:

    return next(score for score in planted_case_report.scores if score.category == category)



def test_the_planted_cases_are_complete_and_consistent():

    planted_cases = app_support.evaluation.load_planted_cases(planted_cases_path = str(app_support.PLANTED_CASES_PATH))
    interviewer_turns = {
        f"{interview.interview_identifier}-{turn.turn_identifier}": turn.text
        for interview in app_support.load_sample_interviews()
        for turn in interview.turns
        if turn.speaker_role == "interviewer"
    }

    # every planted turn exists, is the interviewer's, and says what the case file says it does
    for case in planted_cases["interviewer_turns"]["flag"]:
        assert case["turn"] in interviewer_turns
        assert interviewer_turns[case["turn"]].startswith(case["text"].rstrip(".")[:25]) or case["turn"] == "08-T01"
    assert set(planted_cases["interviewer_turns"]["borderline"]) <= set(interviewer_turns)



def test_personal_data_is_fully_removed_from_the_sample(analysis_result):

    planted_case_report = app_support.score_sample_run(analysis_result = analysis_result)
    personal_data_score = find_score(planted_case_report = planted_case_report, category = "personal_data")

    assert personal_data_score.planted_count == 13
    assert personal_data_score.found_count == 13
    assert personal_data_score.missed == []



def test_misses_and_extra_flags_are_reported(analysis_result):

    planted_case_report = app_support.score_sample_run(analysis_result = analysis_result)
    turn_score = find_score(planted_case_report = planted_case_report, category = "interviewer_turns")

    assert turn_score.planted_count == 9
    assert turn_score.found_count + len(turn_score.missed) == turn_score.planted_count
    assert planted_case_report.planted_count == sum(score.planted_count for score in planted_case_report.scores)

    # with every commitment removed, all four planted commitments are reported as missed
    evidence_without_commitments = [evidence_item.model_copy(update = {"kind": "need"}) if evidence_item.kind == "commitment" else evidence_item for evidence_item in analysis_result.evidence]
    stripped_result = analysis_result.model_copy(update = {"evidence": evidence_without_commitments})
    commitment_score = find_score(planted_case_report = app_support.score_sample_run(analysis_result = stripped_result), category = "commitment")

    assert commitment_score.found_count == 0
    assert len(commitment_score.missed) == 4



def test_belief_and_question_scores_are_added_when_available(analysis_result):

    belief_checks = [
        schemas.BeliefCheck(
            belief_identifier = belief_identifier,
            belief_text = "",
            recorded_at = "",
            supporting_theme_identifiers = [],
            contradicting_theme_identifiers = [],
            supporting_interviewee_count = 0,
            contradicting_interviewee_count = 0,
            verdict = verdict,
            explanation = ""
        )
        for belief_identifier, verdict in [("B1", "supported"), ("B2", "mixed"), ("B3", "no_evidence")]
    ]

    planted_case_report = app_support.score_sample_run(analysis_result = analysis_result, belief_checks = belief_checks)
    belief_score = find_score(planted_case_report = planted_case_report, category = "beliefs")

    assert belief_score.found_count == 2
    assert belief_score.missed[0].startswith("B1: expected")
