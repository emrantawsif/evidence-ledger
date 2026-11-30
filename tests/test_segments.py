"""
Tests of the results by customer group, the decision options at the third
checkpoint and the short exports, on the sample interviews with the fake model.
"""

import csv
import io

import pytest

from evidence_ledger import app_support
from evidence_ledger import idea_decision
from evidence_ledger import pipeline
from evidence_ledger import schemas
from evidence_ledger import segments
from tests import fakes


@pytest.fixture(scope = "module")
def analysis_result():

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    return evidence_pipeline.analyse_interviews(interviews = app_support.load_sample_interviews())


@pytest.fixture()
def comparison(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    first_theme, second_theme, third_theme = analysis_result.themes[:3]
    decisions = {
        first_theme.theme_identifier: schemas.FounderDecision(theme_identifier = first_theme.theme_identifier, decision = "accept", decided_at = "2026-11-30 12:00:00 UTC"),
        second_theme.theme_identifier: schemas.FounderDecision(theme_identifier = second_theme.theme_identifier, decision = "needs_more_evidence", decided_at = "2026-11-30 12:01:00 UTC"),
        third_theme.theme_identifier: schemas.FounderDecision(theme_identifier = third_theme.theme_identifier, decision = "reject", decided_at = "2026-11-30 12:02:00 UTC")
    }
    _, belief_texts = app_support.load_sample_beliefs()
    beliefs = app_support.build_beliefs(belief_texts = belief_texts, recorded_at = "2026-11-30 11:00:00 UTC")

    return app_support.compare_with_beliefs(
        evidence_pipeline = evidence_pipeline,
        analysis_result = analysis_result,
        decisions = decisions,
        beliefs = beliefs
    ), beliefs



def test_every_customer_group_is_summarised(analysis_result):

    segment_analysis = segments.SegmentAnalyser().analyse(analysis_result = analysis_result)
    summary_by_segment = {summary.segment: summary for summary in segment_analysis.summaries}

    assert set(summary_by_segment) == {"Copywriters", "Designers", "Developers", "Photographers"}
    assert summary_by_segment["Designers"].interview_count == 4
    assert summary_by_segment["Photographers"].interview_count == 1
    assert sum(summary.commitment_count for summary in segment_analysis.summaries) == len(segment_analysis.commitment_identifiers)
    assert segment_analysis.compliment_identifiers



def test_cells_count_backing_and_contradicting_interviewees(analysis_result):

    segment_analysis = segments.SegmentAnalyser().analyse(analysis_result = analysis_result)
    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}

    first_theme = analysis_result.themes[0]
    designer_cell = next(cell for cell in segment_analysis.cells if cell.theme_identifier == first_theme.theme_identifier and cell.segment == "Designers")
    expected_backing = {
        evidence_by_identifier[identifier].interviewee_label
        for identifier in first_theme.evidence_identifiers
        if evidence_by_identifier[identifier].segment == "Designers"
    }

    assert designer_cell.backing_interviewee_count == len(expected_backing)
    assert designer_cell.segment_interviewee_count == 4
    assert len(segment_analysis.cells) == len(analysis_result.themes) * 4



def test_small_groups_and_open_themes_get_suggestions(comparison):

    comparison_result, _ = comparison
    suggestion_texts = [suggestion.text for suggestion in comparison_result["segment_analysis"].suggestions]

    assert any(text.startswith("Only 1 interview with Photographers") for text in suggestion_texts)
    assert len(suggestion_texts) <= 6



def test_rejected_themes_leave_the_breakdown(analysis_result, comparison):

    comparison_result, _ = comparison
    rejected_identifier = analysis_result.themes[2].theme_identifier

    assert rejected_identifier not in {cell.theme_identifier for cell in comparison_result["segment_analysis"].cells}



def test_every_option_lists_evidence_for_and_against(analysis_result, comparison):

    comparison_result, _ = comparison
    options = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison_result)

    assert [option.kind for option in options] == ["continue", "narrow_segment", "change_problem", "more_interviews", "stop"]
    assert all(option.evidence_for and option.evidence_against for option in options)

    more_interviews_option = options[3]
    assert any("needing more evidence" in line for line in more_interviews_option.evidence_for)
    assert any("Photographers" in line for line in more_interviews_option.evidence_for)



def test_the_idea_decision_needs_a_reason(analysis_result, comparison):

    comparison_result, _ = comparison
    narrow_option = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison_result)[1]

    with pytest.raises(ValueError, match = "why"):
        idea_decision.build_idea_decision(option = narrow_option, reason = "   ", decided_at = "2026-11-30 13:00:00 UTC")

    chosen_decision = idea_decision.build_idea_decision(
        option = narrow_option,
        reason = "Designers describe the problem in detail and two of them offered help.",
        decided_at = "2026-11-30 13:00:00 UTC",
        focus_segment = "Designers",
        focus_theme = analysis_result.themes[0]
    )

    assert chosen_decision.kind == "narrow_segment"
    assert chosen_decision.focus_segment == "Designers"
    assert chosen_decision.focus_theme_identifier is None



def test_the_report_and_the_exports_carry_every_decision(analysis_result, comparison):

    comparison_result, beliefs = comparison
    options = app_support.build_decision_options(analysis_result = analysis_result, comparison = comparison_result)
    chosen_decision = idea_decision.build_idea_decision(
        option = options[3],
        reason = "Two beliefs are still open and photographers are barely covered.",
        decided_at = "2026-11-30 13:00:00 UTC"
    )

    outputs = app_support.build_founder_report(
        analysis_result = analysis_result,
        beliefs = beliefs,
        comparison = comparison_result,
        generated_at = "2026-11-30 13:05:00 UTC",
        chosen_idea_decision = chosen_decision,
        decision_options = options,
        venture_idea = "A tool that automatically chases late invoices for freelancers."
    )

    decision_section = outputs["report_markdown"].split("## 1.")[1].split("## 2.")[0]
    assert "Run another round of interviews first" in decision_section
    assert "Two beliefs are still open" in decision_section
    assert "The evidence you saw against it" in decision_section
    assert "## 7. Results by customer group" in outputs["report_markdown"]
    assert "## 8. Commitments and compliments" in outputs["report_markdown"]
    assert "Interviewer's share of the words" in outputs["report_markdown"]

    assert outputs["summary_markdown"].startswith("# Customer evidence: A tool that automatically chases late invoices for freelancers")
    assert "Run another round of interviews first" in outputs["summary_markdown"]
    assert "<h1>Customer evidence: A tool that automatically chases late invoices for freelancers</h1>" in outputs["summary_html"]

    csv_rows = list(csv.DictReader(io.StringIO(outputs["quotes_csv"])))
    assert len(csv_rows) == len(analysis_result.evidence)
    assert {"accepted", "rejected", "needs more evidence"} <= {row["founder_decision"] for row in csv_rows}
