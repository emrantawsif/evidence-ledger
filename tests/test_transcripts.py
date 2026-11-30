"""
Tests for transcript parsing and the removal of personal data.
"""

import pytest

from evidence_ledger import transcripts
from tests import fakes


def build_transcript(body_lines, header_lines = None):

    header_lines = header_lines if header_lines is not None else [
        "Interview: 42",
        "Interviewee: Ada Example",
        "Segment: Tester",
        "Redact: Grace Hopper"
    ]
    return "\n".join(header_lines + ["---"] + body_lines)


def collect_turn_text(interview) -> str:

    return "\n".join(turn.text for turn in interview.turns)



def test_sample_interview_is_parsed_and_scrubbed():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = (fakes.SAMPLE_DIRECTORY / "interview_01.txt").read_text(encoding = "utf-8")

    interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = "interview_01.txt")
    turn_text = collect_turn_text(interview = interview)

    assert interview.interview_identifier == "01"
    assert interview.interviewee_label == "Interviewee 01"
    assert interview.segment == "Designers"
    assert interview.turns[0].speaker_role == "interviewer"
    assert interview.turns[1].speaker_role == "interviewee"
    assert [turn.turn_identifier for turn in interview.turns[:3]] == ["T01", "T02", "T03"]

    for personal_text in ["Lena", "Hoffmann", "Markus", "Weber", "lena.hoffmann@example.com"]:
        assert personal_text not in turn_text

    assert "[interviewee]" in turn_text
    assert "[name]" in turn_text
    assert "[email]" in turn_text
    # the first name in a question, the client's full name, and the e-mail address
    assert interview.redaction_count == 3



def test_phone_numbers_are_scrubbed_but_amounts_and_dates_are_kept():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = (fakes.SAMPLE_DIRECTORY / "interview_04.txt").read_text(encoding = "utf-8")

    interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = "interview_04.txt")
    turn_text = collect_turn_text(interview = interview)

    assert "[phone]" in turn_text
    assert "0000000" not in turn_text
    assert "around six thousand euros" in turn_text

    scrubbed_text, redaction_count = transcript_parser.scrub_text(
        text = "On 2026-11-17 I had 4,000 euros open for 74 days.",
        interviewee_name_patterns = [],
        other_name_patterns = []
    )
    assert scrubbed_text == "On 2026-11-17 I had 4,000 euros open for 74 days."
    assert redaction_count == 0



def test_every_sample_interview_parses():

    transcript_parser = transcripts.TranscriptParser()

    interviews = transcript_parser.load_directory(directory_path = str(fakes.SAMPLE_DIRECTORY))

    assert [interview.interview_identifier for interview in interviews] == [f"{number:02d}" for number in range(1, 11)]
    for interview in interviews:
        speaker_roles = {turn.speaker_role for turn in interview.turns}
        assert speaker_roles == {"interviewer", "interviewee"}
        assert len(interview.turns) >= 10



def test_continuation_lines_join_the_previous_turn():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = build_transcript(
        body_lines = [
            "Interviewer: How do you send invoices?",
            "Ada: I use a template.",
            "It takes twenty minutes.",
            "Note: this line has an unknown label and also continues the answer.",
            "Interviewer: Thank you, Ada."
        ]
    )

    interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = "test")

    assert len(interview.turns) == 3
    assert interview.turns[1].text == "I use a template. It takes twenty minutes. Note: this line has an unknown label and also continues the answer."
    assert interview.turns[2].text == "Thank you, [interviewee]."



def test_other_listed_names_are_removed():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = build_transcript(
        body_lines = [
            "Interviewer: Who was the client?",
            "Ada: Grace Hopper ran the project, and Grace paid late. Mail me at ada@example.org or call 0151 2345 6789."
        ]
    )

    interview = transcript_parser.parse_text(transcript_text = transcript_text, source_name = "test")

    assert interview.turns[1].text == "[name] ran the project, and [name] paid late. Mail me at [email] or call [phone]."
    assert interview.redaction_count == 4



def test_missing_separator_raises_a_clear_error():

    transcript_parser = transcripts.TranscriptParser()

    with pytest.raises(ValueError, match = "no '---' line"):
        transcript_parser.parse_text(transcript_text = "Interview: 1\nSegment: Tester\nInterviewer: Hello?", source_name = "broken.txt")



def test_missing_segment_raises_a_clear_error():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = build_transcript(body_lines = ["Interviewer: Hello?", "Ada: Hi."], header_lines = ["Interview: 1", "Interviewee: Ada Example"])

    with pytest.raises(ValueError, match = "Segment"):
        transcript_parser.parse_text(transcript_text = transcript_text, source_name = "broken.txt")



def test_transcript_without_turns_raises_a_clear_error():

    transcript_parser = transcripts.TranscriptParser()
    transcript_text = build_transcript(body_lines = ["Just some notes without speaker labels."])

    with pytest.raises(ValueError, match = "no speaker turns"):
        transcript_parser.parse_text(transcript_text = transcript_text, source_name = "notes.txt")
