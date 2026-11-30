"""
Tests of the figures about how each interview was conducted.
"""

from evidence_ledger import interview_quality
from evidence_ledger import schemas


def build_interview(turn_texts):

    turns = [
        schemas.InterviewTurn(
            turn_identifier = f"T{turn_number:02d}",
            speaker_role = "interviewer" if turn_number % 2 else "interviewee",
            text = turn_text
        )
        for turn_number, turn_text in enumerate(turn_texts, start = 1)
    ]

    return schemas.Interview(
        interview_identifier = "01",
        interviewee_label = "Interviewee 01",
        role = "",
        segment = "Designers",
        experience = "",
        location = "",
        interview_date = "",
        source_name = "test.txt",
        turns = turns
    )



def build_flag(turn_identifier: str, issue: str) -> schemas.LeadingQuestion:

    return schemas.LeadingQuestion(
        question_identifier = f"01-{turn_identifier}",
        interview_identifier = "01",
        turn_identifier = turn_identifier,
        question_text = "",
        reason = "",
        neutral_rewrite = "",
        issue = issue
    )



def test_talk_share_questions_and_an_early_pitch_are_counted():

    pitch_turn = "Let me tell you what we are building first. " * 10 + "How do you invoice?"
    interview = build_interview(
        [
            pitch_turn,
            "I use a spreadsheet.",
            "Would you use our tool?",
            "Maybe.",
            "Tell me about the last late payment.",
            "It was in March and it took eleven weeks to arrive."
        ]
    )

    interview_feedback = interview_quality.measure_interviews(
        interviews = [interview],
        leading_questions = [build_flag(turn_identifier = "T01", issue = "pitch"), build_flag(turn_identifier = "T03", issue = "hypothetical")]
    )[0]

    assert interview_feedback.interviewer_share > 0.8
    assert interview_feedback.question_count == 3
    assert interview_feedback.pitch_turn_identifiers == ["T01"]
    assert interview_feedback.early_pitch_turn_identifier == "T01"
    assert interview_feedback.hypothetical_count == 1
    assert interview_feedback.long_statement_count == 1
    assert any("spoke" in note for note in interview_feedback.notes)
    assert any("first half of the interview" in note for note in interview_feedback.notes)



def test_a_pitch_at_the_end_is_not_an_early_pitch():

    interview = build_interview(
        ["How do you invoice?", "With a template I made myself years ago and still use.", "We're building a tool for this. Can I show you?", "Sure."]
    )

    interview_feedback = interview_quality.measure_interviews(
        interviews = [interview],
        leading_questions = [build_flag(turn_identifier = "T03", issue = "pitch")]
    )[0]

    assert interview_feedback.pitch_turn_identifiers == ["T03"]
    assert interview_feedback.early_pitch_turn_identifier is None
