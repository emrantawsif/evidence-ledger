"""
Tests of reading transcripts in the formats founders actually have: caption
files from Zoom, Teams and Google Meet, Otter exports, Word documents and plain
"Name: text" lines.
"""

import io
import zipfile

import pytest

from evidence_ledger import transcripts


ZOOM_CAPTIONS = """WEBVTT

1
00:00:01.000 --> 00:00:04.000
Emran Hoque: Could you tell me about the last time a client paid late?

2
00:00:05.000 --> 00:00:09.000
Lena Hoffmann: Sure. The last big one was a rebrand.

3
00:00:09.500 --> 00:00:12.000
It took eleven weeks to get paid.

4
00:00:13.000 --> 00:00:15.000
Emran Hoque: What did you do?
"""

TEAMS_CAPTIONS = """WEBVTT
Kind: captions
Language: en

00:00:00.000 --> 00:00:03.000
<v Emran Hoque>How do you send invoices today?</v>

00:00:03.500 --> 00:00:07.000
<v Lena Hoffmann>I use a spreadsheet and a calendar reminder.</v>
"""

SUBRIP_CAPTIONS = """1
00:00:01,000 --> 00:00:04,000
Interviewer: How do you track payments?

2
00:00:04,500 --> 00:00:08,000
Speaker 2: In a notebook, every Monday morning.
"""

OLD_TEAMS_CAPTIONS = """0:0:0.0 --> 0:0:5.120
Emran Hoque
How do you send invoices?

0:0:5.500 --> 0:0:9.0
Lena Hoffmann
I use a template in Google Docs.
"""

OTTER_EXPORT = """Emran Hoque  0:03
How do you keep track of who owes you money?

Lena Hoffmann  0:10
A spreadsheet. One column for the invoice date.
And I colour the row red when we meet at 10:30 on Mondays.

Emran Hoque  1:02
What happened next?
"""

COLON_TRANSCRIPT_WITH_TIMES = """[00:00:01] Emran: Hi Lena, thanks for joining.
[00:00:05] Lena: Happy to help.
00:00:09
Emran: What happened with the last invoice?
Lena: It was paid eleven weeks late.
The client said it was with accounting.
"""



def build_word_document(paragraph_texts):

    paragraphs = "".join(
        f"<w:p><w:r><w:t xml:space=\"preserve\">{paragraph_text}</w:t></w:r></w:p>"
        for paragraph_text in paragraph_texts
    )
    document_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
        f"<w:body>{paragraphs}</w:body></w:document>"
    )

    document_buffer = io.BytesIO()
    with zipfile.ZipFile(document_buffer, "w") as document_archive:
        document_archive.writestr("word/document.xml", document_xml)

    return document_buffer.getvalue()



def test_zoom_captions_are_read_with_continued_cues_joined():

    utterances, detected_format = transcripts.ConversationReader().read_utterances(transcript_text = ZOOM_CAPTIONS)

    assert "caption" in detected_format
    assert utterances == [
        ("Emran Hoque", "Could you tell me about the last time a client paid late?"),
        ("Lena Hoffmann", "Sure. The last big one was a rebrand. It took eleven weeks to get paid."),
        ("Emran Hoque", "What did you do?")
    ]



def test_teams_voice_tags_are_read_and_the_header_is_skipped():

    utterances, _ = transcripts.ConversationReader().read_utterances(transcript_text = TEAMS_CAPTIONS)

    assert utterances == [
        ("Emran Hoque", "How do you send invoices today?"),
        ("Lena Hoffmann", "I use a spreadsheet and a calendar reminder.")
    ]



def test_subrip_captions_and_generic_speaker_labels_are_read():

    utterances, _ = transcripts.ConversationReader().read_utterances(transcript_text = SUBRIP_CAPTIONS)

    assert utterances == [("Interviewer", "How do you track payments?"), ("Speaker 2", "In a notebook, every Monday morning.")]



def test_older_teams_captions_with_the_name_on_its_own_line_are_read():

    utterances, _ = transcripts.ConversationReader().read_utterances(transcript_text = OLD_TEAMS_CAPTIONS)

    assert utterances == [("Emran Hoque", "How do you send invoices?"), ("Lena Hoffmann", "I use a template in Google Docs.")]



def test_otter_exports_are_read_and_a_time_inside_a_sentence_is_not_a_speaker():

    utterances, detected_format = transcripts.ConversationReader().read_utterances(transcript_text = OTTER_EXPORT)

    assert "Otter" in detected_format
    assert [speaker_name for speaker_name, _ in utterances] == ["Emran Hoque", "Lena Hoffmann", "Emran Hoque"]
    assert utterances[1][1].endswith("when we meet at 10:30 on Mondays.")



def test_colon_transcripts_with_time_stamps_are_read():

    utterances, detected_format = transcripts.ConversationReader().read_utterances(transcript_text = COLON_TRANSCRIPT_WITH_TIMES)

    assert detected_format == "speaker name and colon"
    assert utterances == [
        ("Emran", "Hi Lena, thanks for joining."),
        ("Lena", "Happy to help."),
        ("Emran", "What happened with the last invoice?"),
        ("Lena", "It was paid eleven weeks late. The client said it was with accounting.")
    ]



def test_a_label_heard_only_once_beside_two_regular_speakers_is_put_back_into_the_text():

    transcript_text = "\n".join(
        [
            "Ana: How do you invoice?",
            "Ben: With a template.",
            "Ana: How long does it take?",
            "Ben: About twenty minutes.",
            "Note: the client never replied to my reminder.",
            "Ana: What did you do then?",
            "Ben: I called them."
        ]
    )

    utterances, _ = transcripts.ConversationReader().read_utterances(transcript_text = transcript_text)

    assert {speaker_name for speaker_name, _ in utterances} == {"Ana", "Ben"}
    assert "Note: the client never replied to my reminder." in utterances[3][1]



def test_word_documents_are_read_paragraph_by_paragraph():

    document_bytes = build_word_document(
        ["Emran Hoque  0:03", "How do you keep track of payments?", "Lena Hoffmann  0:09", "In a spreadsheet."]
    )

    conversation_reader = transcripts.ConversationReader()
    transcript_text = conversation_reader.read_text(file_name = "interview.docx", file_bytes = document_bytes)
    utterances, _ = conversation_reader.read_utterances(transcript_text = transcript_text)

    assert utterances == [("Emran Hoque", "How do you keep track of payments?"), ("Lena Hoffmann", "In a spreadsheet.")]



def test_unreadable_files_raise_a_readable_error():

    conversation_reader = transcripts.ConversationReader()

    with pytest.raises(ValueError, match = "not a Word document"):
        conversation_reader.read_text(file_name = "broken.docx", file_bytes = b"not a zip file")

    assert conversation_reader.read_text(file_name = "old.txt", file_bytes = "Jürgen: Grüß Gott".encode("cp1252")) == "Jürgen: Grüß Gott"



def test_the_speaker_who_asks_the_most_questions_is_guessed_as_the_interviewer():

    utterances = [
        ("Lena Hoffmann", "Hi, nice to meet you?"),
        ("Emran Hoque", "How do you invoice?"),
        ("Lena Hoffmann", "With a spreadsheet."),
        ("Emran Hoque", "And when was the last late payment?")
    ]

    assert transcripts.ConversationReader().guess_interviewer(utterances = utterances) == "Emran Hoque"
    assert transcripts.ConversationReader().guess_interviewer(utterances = []) is None



def test_speaker_turns_become_a_scrubbed_interview():

    utterances = [
        ("Emran Hoque", "Thanks Lena. How do you invoice?"),
        ("Lena Hoffmann", "Emran, I use a spreadsheet. Markus from accounting checks it, mail me at lena@example.com."),
        ("Emran Hoque", "What did you do last time?")
    ]

    interview = transcripts.TranscriptParser().build_interview(
        utterances = utterances,
        interview_identifier = "03",
        interviewer_names = ["Emran Hoque"],
        segment = "Designer",
        source_name = "zoom.vtt",
        role = "Brand designer",
        other_names = ["Markus"]
    )

    assert [turn.speaker_role for turn in interview.turns] == ["interviewer", "interviewee", "interviewer"]
    assert interview.turns[0].text == "Thanks [interviewee]. How do you invoice?"
    assert interview.turns[1].text == "[interviewer], I use a spreadsheet. [name] from accounting checks it, mail me at [email]."
    assert interview.segment == "Designer"
    assert interview.interviewee_label == "Interviewee 03"
    assert interview.redaction_count == 4



def test_generic_speaker_labels_are_not_scrubbed_as_names():

    interview = transcripts.TranscriptParser().build_interview(
        utterances = [("Speaker 1", "What does a speaker at your events cost?"), ("Speaker 2", "A good speaker costs a lot.")],
        interview_identifier = "04",
        interviewer_names = ["Speaker 1"],
        segment = "Event planner",
        source_name = "captions.srt"
    )

    assert interview.turns[1].text == "A good speaker costs a lot."



@pytest.mark.parametrize(
    "interviewer_names, segment, expected_message",
    [
        (["Emran"], "", "customer group is missing"),
        (["Nobody"], "Designer", "none of the speakers"),
        (["Emran", "Lena"], "Designer", "every speaker")
    ]
)
def test_an_incomplete_speaker_mapping_raises_a_readable_error(interviewer_names, segment, expected_message):

    with pytest.raises(ValueError, match = expected_message):
        transcripts.TranscriptParser().build_interview(
            utterances = [("Emran", "How do you invoice?"), ("Lena", "With a template.")],
            interview_identifier = "05",
            interviewer_names = interviewer_names,
            segment = segment,
            source_name = "file.txt"
        )



def test_the_own_format_is_recognised_by_its_header():

    assert transcripts.is_own_format(transcript_text = "Interview: 01\nSegment: Designer\n---\nInterviewer: Hi")
    assert not transcripts.is_own_format(transcript_text = "Emran: Hi\n---\nLena: Hello")
    assert not transcripts.is_own_format(transcript_text = ZOOM_CAPTIONS)
