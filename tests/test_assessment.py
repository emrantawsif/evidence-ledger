"""
Tests for the rule-based strength assessment of themes.
"""

from evidence_ledger import assessment
from evidence_ledger import schemas


def build_evidence(
        evidence_identifier: str,
        interviewee_number: int,
        signal: str = "behaviour",
        segment: str = "Designer",
        is_answer_to_leading_question: bool = False
) -> schemas.EvidenceItem:

    return schemas.EvidenceItem(
        evidence_identifier = evidence_identifier,
        interview_identifier = f"{interviewee_number:02d}",
        interviewee_label = f"Interviewee {interviewee_number:02d}",
        segment = segment,
        kind = "pain",
        signal = signal,
        summary = "summary",
        quote = "a quote that is long enough",
        turn_identifier = "T02",
        verification_status = "exact",
        is_answer_to_leading_question = is_answer_to_leading_question
    )


def assess(evidence_items, counter_identifiers = None, total_segment_count = 3) -> schemas.ThemeAssessment:

    evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in evidence_items}
    counter_identifiers = counter_identifiers or []
    theme = schemas.Theme(
        theme_identifier = "THEME-1",
        title = "A theme",
        description = "",
        evidence_identifiers = [identifier for identifier in evidence_by_identifier if identifier not in counter_identifiers],
        counter_evidence = [schemas.CounterEvidenceLink(evidence_identifier = identifier, reason = "against") for identifier in counter_identifiers]
    )

    return assessment.ThemeAssessor().assess_theme(
        theme = theme,
        evidence_by_identifier = evidence_by_identifier,
        total_interviewee_count = 10,
        total_segment_count = total_segment_count
    )



def test_broad_behaviour_evidence_without_counter_evidence_is_strong():

    evidence_items = [build_evidence(evidence_identifier = f"E00{number}", interviewee_number = number, segment = "Designer" if number % 2 else "Developer") for number in range(1, 5)]

    theme_assessment = assess(evidence_items = evidence_items)

    assert theme_assessment.strength == "strong"
    assert theme_assessment.interviewee_count == 4
    assert theme_assessment.flags == []
    assert theme_assessment.reasons[0] == "Backed by 4 of 10 interviewees (Designer, Developer)."



def test_three_interviewees_with_some_opinions_is_moderate():

    evidence_items = [
        build_evidence(evidence_identifier = "E001", interviewee_number = 1),
        build_evidence(evidence_identifier = "E002", interviewee_number = 2, signal = "opinion"),
        build_evidence(evidence_identifier = "E003", interviewee_number = 3, signal = "opinion"),
        build_evidence(evidence_identifier = "E004", interviewee_number = 3)
    ]

    theme_assessment = assess(evidence_items = evidence_items)

    assert theme_assessment.strength == "moderate"
    assert theme_assessment.behaviour_share == 0.5



def test_two_interviewees_is_weak_and_flagged_as_thin():

    evidence_items = [build_evidence(evidence_identifier = f"E00{number}", interviewee_number = number) for number in range(1, 3)]

    theme_assessment = assess(evidence_items = evidence_items)

    assert theme_assessment.strength == "weak"
    assert "Thin evidence: only 2 interviewees." in theme_assessment.flags
    assert "Only one segment: Designer." in theme_assessment.flags



def test_mostly_answers_to_leading_questions_is_weak():

    evidence_items = [
        build_evidence(evidence_identifier = f"E00{number}", interviewee_number = number, signal = "opinion", is_answer_to_leading_question = number > 1)
        for number in range(1, 6)
    ]

    theme_assessment = assess(evidence_items = evidence_items)

    assert theme_assessment.strength == "weak"
    assert theme_assessment.led_share == 0.8
    assert "Mostly answers to leading questions." in theme_assessment.flags
    assert "Mostly opinions rather than past behaviour." in theme_assessment.flags



def test_counter_evidence_from_two_interviewees_prevents_strong():

    evidence_items = [build_evidence(evidence_identifier = f"E00{number}", interviewee_number = number) for number in range(1, 8)]

    theme_assessment = assess(evidence_items = evidence_items, counter_identifiers = ["E006", "E007"])

    assert theme_assessment.strength == "moderate"
    assert theme_assessment.counter_interviewee_count == 2
    assert "Contradicted by 2 interviewees." in theme_assessment.flags
    assert "2 items from 2 interviewees point the other way." in theme_assessment.reasons



def test_a_single_counter_item_is_described_in_the_singular():

    evidence_items = [build_evidence(evidence_identifier = f"E00{number}", interviewee_number = number) for number in range(1, 6)]

    theme_assessment = assess(evidence_items = evidence_items, counter_identifiers = ["E005"])

    assert "1 item from 1 interviewee points the other way." in theme_assessment.reasons
