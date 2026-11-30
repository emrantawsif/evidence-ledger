"""
End-to-end tests of the pipeline with the fake language-model client.
"""

import collections

import pytest

from evidence_ledger import pipeline
from evidence_ledger import report
from evidence_ledger import schemas
from evidence_ledger import transcripts
from tests import fakes


@pytest.fixture(scope = "module")
def sample_interviews():

    return transcripts.TranscriptParser().load_directory(directory_path = str(fakes.SAMPLE_DIRECTORY))


@pytest.fixture()
def analysis_result(sample_interviews):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    return evidence_pipeline.analyse_interviews(interviews = sample_interviews)


def build_decision(theme_identifier: str, decision: str, **decision_fields) -> schemas.FounderDecision:

    return schemas.FounderDecision(theme_identifier = theme_identifier, decision = decision, decided_at = "2026-11-29T20:00:00+00:00", **decision_fields)


def build_beliefs(count: int):

    return [schemas.Belief(belief_identifier = f"B{number}", text = f"Belief number {number}.", recorded_at = "2026-11-29T19:00:00+00:00") for number in range(1, count + 1)]



def test_every_quote_is_verified_before_it_counts(analysis_result):

    status_counts = collections.Counter(evidence_item.verification_status for evidence_item in analysis_result.evidence)

    # every interview had one invented quote and one interviewer quote planted by the fake
    assert status_counts["not_found"] == 10
    assert status_counts["interviewer_words"] == 10
    assert status_counts["exact"] > 50

    grouped_identifiers = [identifier for theme in analysis_result.themes for identifier in theme.evidence_identifiers]
    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
    assert all(evidence_by_identifier[identifier].is_verified for identifier in grouped_identifiers)
    assert any("could not be found in the interviewees' own words" in note for note in analysis_result.analysis_notes)



def test_labels_from_the_model_are_normalised(analysis_result):

    assert {evidence_item.signal for evidence_item in analysis_result.evidence} <= {"behaviour", "opinion"}
    assert {evidence_item.kind for evidence_item in analysis_result.evidence} <= set(schemas.PROBLEM_KINDS) | set(schemas.INTEREST_KINDS)
    assert all(not evidence_item.turn_identifier.startswith("[") for evidence_item in analysis_result.evidence)



def test_commitments_and_compliments_stay_out_of_the_themes(analysis_result):

    interest_items = [
        evidence_item
        for evidence_item in analysis_result.evidence
        if evidence_item.is_verified and evidence_item.kind in schemas.INTEREST_KINDS
    ]
    interest_identifiers = {evidence_item.evidence_identifier for evidence_item in interest_items}

    # the fake reports the commitments in interviews 07 and 09 and the compliments in interviews 03, 05 and 06
    assert {evidence_item.kind for evidence_item in interest_items} == {"commitment", "compliment"}
    assert {"07", "09"} <= {evidence_item.interview_identifier for evidence_item in interest_items if evidence_item.kind == "commitment"}

    for theme in analysis_result.themes:
        assert not interest_identifiers & set(theme.evidence_identifiers)
        assert not interest_identifiers & {counter_link.evidence_identifier for counter_link in theme.counter_evidence}
    assert not interest_identifiers & set(analysis_result.ungrouped_evidence_identifiers)



def test_guesses_about_paying_count_as_compliments(analysis_result):

    # the fake labels "maybe five euros a month?" as spending and as an opinion, as a real model did once
    price_guesses = [evidence_item for evidence_item in analysis_result.evidence if "five euros" in evidence_item.quote]

    assert price_guesses
    assert all(evidence_item.kind == "compliment" for evidence_item in price_guesses)
    assert all(not (evidence_item.kind in ("spending", "commitment") and evidence_item.signal == "opinion") for evidence_item in analysis_result.evidence)
    assert any("a guess or a promise" in note or "guesses or promises" in note for note in analysis_result.analysis_notes)



def test_long_interviews_are_read_in_parts():

    long_answer = "I spend most of the week waiting for clients to approve the work before I can send any invoice at all. " * 12
    turns = []
    for turn_number in range(1, 21):
        speaker_role = "interviewer" if turn_number % 2 else "interviewee"
        turn_text = "What happened after that?" if speaker_role == "interviewer" else long_answer
        turns.append(schemas.InterviewTurn(turn_identifier = f"T{turn_number:02d}", speaker_role = speaker_role, text = turn_text))
    long_interview = schemas.Interview(
        interview_identifier = "11",
        interviewee_label = "Interviewee 11",
        role = "Designer",
        segment = "Designers",
        experience = "",
        location = "",
        interview_date = "",
        source_name = "long.vtt",
        turns = turns
    )

    fake_client = fakes.FakeLanguageModelClient()
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fake_client)
    analysis_result = evidence_pipeline.analyse_interviews(interviews = [long_interview])

    extraction_steps = [step_name for step_name in fake_client.called_steps if step_name.startswith("extraction:")]
    assert extraction_steps == ["extraction:11:part1", "extraction:11:part2"]
    assert any("was read in 2 parts" in note for note in analysis_result.analysis_notes)

    evidence_identifiers = [evidence_item.evidence_identifier for evidence_item in analysis_result.evidence]
    assert len(evidence_identifiers) == len(set(evidence_identifiers))
    assert any(evidence_item.is_verified for evidence_item in analysis_result.evidence)



def test_grouping_is_validated(analysis_result):

    grouped_identifiers = [identifier for theme in analysis_result.themes for identifier in theme.evidence_identifiers]

    assert len(grouped_identifiers) == len(set(grouped_identifiers))
    assert [theme.theme_identifier for theme in analysis_result.themes] == [f"THEME-{number}" for number in range(1, len(analysis_result.themes) + 1)]
    assert "Empty theme" not in [theme.title for theme in analysis_result.themes]
    assert any("E999" in note for note in analysis_result.analysis_notes)
    assert any("more than one theme" in note for note in analysis_result.analysis_notes)
    assert any("Empty theme" in note for note in analysis_result.analysis_notes)



def test_counter_evidence_never_comes_from_the_theme_itself(analysis_result):

    for theme in analysis_result.themes:
        counter_identifiers = [counter_link.evidence_identifier for counter_link in theme.counter_evidence]
        model_counter_links = [counter_link for counter_link in theme.counter_evidence if counter_link.reason != pipeline.NON_PROBLEM_REASON]
        assert not set(counter_identifiers) & set(theme.evidence_identifiers)
        assert len(counter_identifiers) == len(set(counter_identifiers))
        assert "E998" not in counter_identifiers
        assert len(model_counter_links) == 2
        assert theme.assessment is not None



def test_not_a_problem_statements_count_against_mixed_themes(analysis_result):

    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
    non_problem_identifiers = {evidence_item.evidence_identifier for evidence_item in analysis_result.evidence if evidence_item.kind == "non_problem"}

    # the fake reports four such statements, spelled "non-problem", from interviews 03, 06, 08 and 10
    assert {evidence_by_identifier[identifier].interview_identifier for identifier in non_problem_identifiers} == {"03", "06", "08", "10"}

    for theme in analysis_result.themes:
        theme_kinds = {evidence_by_identifier[identifier].kind for identifier in theme.evidence_identifiers}
        assert "non_problem" not in theme_kinds or theme_kinds == {"non_problem"}

    moved_identifiers = {
        counter_link.evidence_identifier
        for theme in analysis_result.themes
        for counter_link in theme.counter_evidence
        if counter_link.reason == pipeline.NON_PROBLEM_REASON
    }
    assert moved_identifiers == non_problem_identifiers
    assert any("not a problem for me" in note for note in analysis_result.analysis_notes)



def test_leading_questions_are_found_and_their_answers_marked(analysis_result):

    leading_questions = {leading_question.question_identifier: leading_question for leading_question in analysis_result.leading_questions}

    # the fake model flags two questions; the rules must add the other obvious ones
    assert leading_questions["02-T05"].detected_by == "language_model"
    assert leading_questions["05-T07"].detected_by == "language_model"
    assert leading_questions["04-T09"].detected_by == "pattern"
    assert leading_questions["07-T11"].detected_by == "pattern"
    assert leading_questions["10-T09"].detected_by == "pattern"
    assert "99-T99" not in leading_questions

    # the interviewer in interview 08 opens by describing the idea
    assert leading_questions["08-T01"].issue == "pitch"
    assert leading_questions["02-T05"].issue == "leading"

    led_evidence = [evidence_item for evidence_item in analysis_result.evidence if evidence_item.is_answer_to_leading_question]
    assert ("05", "T08") in {(evidence_item.interview_identifier, evidence_item.turn_identifier) for evidence_item in led_evidence}



def test_failed_steps_degrade_visibly(sample_interviews):

    fake_client = fakes.FakeLanguageModelClient(failing_steps = ["grouping", "counter_evidence", "leading_questions"])
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fake_client)

    analysis_result = evidence_pipeline.analyse_interviews(interviews = sample_interviews)

    assert analysis_result.themes
    assert {theme.title for theme in analysis_result.themes} <= {
        "Problems interviewees described",
        "What interviewees do today",
        "What interviewees want",
        "What interviewees already spend",
        "Problems that do not affect some interviewees"
    }
    assert all(leading_question.detected_by == "pattern" for leading_question in analysis_result.leading_questions)
    assert len(analysis_result.leading_questions) >= 5
    assert any("grouped by kind" in note for note in analysis_result.analysis_notes)
    assert any("counter-evidence search failed" in note for note in analysis_result.analysis_notes)
    assert any("rule-based checks" in note for note in analysis_result.analysis_notes)



def test_evidence_left_out_by_the_grouping_is_placed_by_a_repair_step(sample_interviews):

    fake_client = fakes.FakeLanguageModelClient(is_grouping_incomplete = True)
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fake_client)

    analysis_result = evidence_pipeline.analyse_interviews(interviews = sample_interviews)

    assert "regrouping" in fake_client.called_steps
    assert analysis_result.ungrouped_evidence_identifiers == []
    assert "Needs and spending" in [theme.title for theme in analysis_result.themes]
    assert any("a repair step placed" in note for note in analysis_result.analysis_notes)

    grouped_identifiers = [identifier for theme in analysis_result.themes for identifier in theme.evidence_identifiers]
    assert len(grouped_identifiers) == len(set(grouped_identifiers))
    assert "E996" not in grouped_identifiers



def test_a_failed_repair_step_keeps_left_out_evidence_visible(sample_interviews):

    fake_client = fakes.FakeLanguageModelClient(is_grouping_incomplete = True, failing_steps = ["regrouping"])
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fake_client)

    analysis_result = evidence_pipeline.analyse_interviews(interviews = sample_interviews)

    assert analysis_result.ungrouped_evidence_identifiers
    assert any("repair step could not run" in note for note in analysis_result.analysis_notes)
    assert any("listed separately" in note for note in analysis_result.analysis_notes)



def test_failed_extraction_leaves_interviews_out_with_a_note(sample_interviews):

    fake_client = fakes.FakeLanguageModelClient(failing_steps = ["extraction"])
    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fake_client)

    analysis_result = evidence_pipeline.analyse_interviews(interviews = sample_interviews)

    assert analysis_result.evidence == []
    assert analysis_result.themes == []
    assert sum("was left out" in note for note in analysis_result.analysis_notes) == 10
    assert "grouping" not in fake_client.called_steps



def test_an_empty_interview_list_is_rejected():

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())

    with pytest.raises(ValueError, match = "At least one interview"):
        evidence_pipeline.analyse_interviews(interviews = [])



def test_belief_verdicts_follow_the_strength_of_the_themes(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    strengths = {"THEME-1": "strong", "THEME-2": "weak", "THEME-3": "moderate"}
    for theme in analysis_result.themes:
        theme.assessment.strength = strengths.get(theme.theme_identifier, theme.assessment.strength)

    belief_checks = evidence_pipeline.check_beliefs(beliefs = build_beliefs(count = 5), analysis_result = analysis_result)
    verdicts = {belief_check.belief_identifier: belief_check.verdict for belief_check in belief_checks}

    # B1: strong support against weak contradiction; B2: moderate contradiction only;
    # B3: nothing relevant; B4: a theme named on both sides counts on neither; B5: weak support only
    assert verdicts == {"B1": "supported", "B2": "contradicted", "B3": "no_evidence", "B4": "no_evidence", "B5": "unclear"}
    assert belief_checks[0].supporting_interviewee_count > 0
    assert belief_checks[0].recorded_at == "2026-11-29T19:00:00+00:00"



def test_failed_belief_check_is_reported_as_unclear(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient(failing_steps = ["belief_check"]))

    belief_checks = evidence_pipeline.check_beliefs(beliefs = build_beliefs(count = 2), analysis_result = analysis_result)

    assert [belief_check.verdict for belief_check in belief_checks] == ["unclear", "unclear"]
    assert "comparison step failed" in belief_checks[0].explanation



def test_reviewed_themes_apply_merges_edits_and_rejections(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    first_theme, second_theme, third_theme = analysis_result.themes[:3]
    decisions = {
        first_theme.theme_identifier: build_decision(theme_identifier = first_theme.theme_identifier, decision = "accept", edited_title = "  Renamed theme  "),
        second_theme.theme_identifier: build_decision(theme_identifier = second_theme.theme_identifier, decision = "merge", merge_target_identifier = first_theme.theme_identifier),
        third_theme.theme_identifier: build_decision(theme_identifier = third_theme.theme_identifier, decision = "reject", note = "Not relevant.")
    }

    reviewed_themes = {
        reviewed_theme.theme.theme_identifier: reviewed_theme
        for reviewed_theme in evidence_pipeline.build_reviewed_themes(analysis_result = analysis_result, decisions = decisions)
    }

    merged_target = reviewed_themes[first_theme.theme_identifier]
    assert merged_target.theme.title == "Renamed theme"
    assert set(second_theme.evidence_identifiers) <= set(merged_target.theme.evidence_identifiers)
    assert merged_target.merged_theme_identifiers == [second_theme.theme_identifier]
    assert not {counter_link.evidence_identifier for counter_link in merged_target.theme.counter_evidence} & set(merged_target.theme.evidence_identifiers)
    assert merged_target.theme.assessment.interviewee_count >= first_theme.assessment.interviewee_count
    assert reviewed_themes[second_theme.theme_identifier].is_active is False
    assert reviewed_themes[third_theme.theme_identifier].is_active is False

    # the analysis itself is never changed by the review
    assert first_theme.title != "Renamed theme"



def test_merge_without_a_valid_target_becomes_undecided(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    first_theme = analysis_result.themes[0]
    decisions = {first_theme.theme_identifier: build_decision(theme_identifier = first_theme.theme_identifier, decision = "merge", merge_target_identifier = "THEME-404")}

    reviewed_themes = evidence_pipeline.build_reviewed_themes(analysis_result = analysis_result, decisions = decisions)

    assert reviewed_themes[0].decision is None
    assert reviewed_themes[0].is_active is True



def test_next_questions_drop_leading_suggestions(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    first_theme = analysis_result.themes[0]
    reviewed_themes = evidence_pipeline.build_reviewed_themes(
        analysis_result = analysis_result,
        decisions = {first_theme.theme_identifier: build_decision(theme_identifier = first_theme.theme_identifier, decision = "needs_more_evidence")}
    )
    belief_checks = evidence_pipeline.check_beliefs(beliefs = build_beliefs(count = 3), analysis_result = analysis_result, reviewed_themes = reviewed_themes)

    suggestions, notes = evidence_pipeline.suggest_next_questions(reviewed_themes = reviewed_themes, belief_checks = belief_checks)

    assert suggestions
    assert all(not suggestion.question.lower().startswith("would you") for suggestion in suggestions)
    assert first_theme.theme_identifier in {suggestion.target_identifier for suggestion in suggestions}
    assert any("dropped for being leading or hypothetical" in note for note in notes)



def test_report_keeps_decisions_and_suggestions_apart(analysis_result):

    evidence_pipeline = pipeline.EvidenceLedgerPipeline(language_model_client = fakes.FakeLanguageModelClient())
    first_theme, second_theme = analysis_result.themes[:2]
    decisions = {
        first_theme.theme_identifier: build_decision(theme_identifier = first_theme.theme_identifier, decision = "accept", note = "Clear pattern."),
        second_theme.theme_identifier: build_decision(theme_identifier = second_theme.theme_identifier, decision = "reject")
    }
    reviewed_themes = evidence_pipeline.build_reviewed_themes(analysis_result = analysis_result, decisions = decisions)
    beliefs = build_beliefs(count = 2)
    belief_checks = evidence_pipeline.check_beliefs(beliefs = beliefs, analysis_result = analysis_result, reviewed_themes = reviewed_themes)
    suggestions, notes = evidence_pipeline.suggest_next_questions(reviewed_themes = reviewed_themes, belief_checks = belief_checks)

    markdown = report.ReportBuilder().build_markdown(
        analysis_result = analysis_result,
        reviewed_themes = reviewed_themes,
        beliefs = beliefs,
        belief_checks = belief_checks,
        next_questions = suggestions,
        generated_at = "2026-11-29 21:00 UTC",
        extra_notes = notes
    )

    for heading_number in range(1, 12):
        assert f"## {heading_number}." in markdown

    accepted_section = markdown.split("## 3.")[1].split("## 4.")[0]
    rejected_section = markdown.split("## 6.")[1].split("## 7.")[0]
    assert first_theme.title in accepted_section
    assert "Clear pattern." in accepted_section
    assert second_theme.title in rejected_section
    assert second_theme.title not in accepted_section
    assert "Belief number 1." in markdown
    assert "Decision log" in markdown
    assert "fake-model" in markdown
