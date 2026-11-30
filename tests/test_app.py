"""
Tests of the Streamlit app with Streamlit's headless app tester and the fake model.
"""

import pathlib

import pytest
from streamlit.testing.v1 import AppTest

from evidence_ledger import app_support


APP_PATH = pathlib.Path(__file__).resolve().parent.parent / "app.py"

ZOOM_CAPTIONS = """WEBVTT

1
00:00:01.000 --> 00:00:04.000
Emran Hoque: How do you keep track of unpaid invoices today?

2
00:00:05.000 --> 00:00:09.000
Lena Hoffmann: A spreadsheet. I colour the row red when a client is late.

3
00:00:10.000 --> 00:00:12.000
Emran Hoque: What happened the last time?
"""


@pytest.fixture()
def app_test(monkeypatch):

    monkeypatch.setenv(app_support.FAKE_MODEL_VARIABLE, "1")
    return AppTest.from_file(str(APP_PATH), default_timeout = 60)



def test_the_app_starts_with_the_sample_interviews_and_a_locked_analysis(app_test):

    app_test.run()

    assert not app_test.exception
    assert len(app_test.session_state["interviews"]) == 10
    assert app_test.button(key = "run_analysis").disabled
    assert app_test.button(key = "record_beliefs").disabled



def test_the_full_flow_produces_a_report_built_from_the_founders_decisions(app_test):

    app_test.run()
    app_test.button(key = "use_sample_beliefs").click().run()
    assert app_test.text_input(key = "belief_1").value.startswith("Freelancers")

    app_test.button(key = "record_beliefs").click().run()
    assert len(app_test.session_state["beliefs"]) == 3
    assert app_test.text_input(key = "belief_1").disabled

    app_test.button(key = "run_analysis").click().run()
    assert not app_test.exception
    analysis_result = app_test.session_state["analysis_result"]
    assert analysis_result is not None and analysis_result.themes

    # the comparison stays locked until every theme has a decision
    assert app_test.button(key = "compare_beliefs").disabled

    first_theme, second_theme = analysis_result.themes[:2]
    for theme in analysis_result.themes:
        app_test.radio(key = f"decision_{theme.theme_identifier}").set_value("Accept").run()
    app_test.radio(key = f"decision_{second_theme.theme_identifier}").set_value("Reject").run()
    app_test.text_input(key = f"note_{first_theme.theme_identifier}").input("Matches what I heard.").run()

    # the overview counts the decisions and shows each one next to its theme, and each card shows its decision
    theme_count = len(analysis_result.themes)
    assert any(progress_bar.proto.text == f"Decided {theme_count} of {theme_count} themes" for progress_bar in app_test.get("progress"))
    overview_html = next(markdown_element.value for markdown_element in app_test.markdown if markdown_element.value.startswith("<table class=\"el-overview\">"))
    overview_rows = overview_html.split("<tr>")[2:]
    assert "el-pill-accept" in overview_rows[0] and "el-pill-reject" in overview_rows[1]
    assert overview_html.count("el-pill-accept") == theme_count - 1
    assert "el-pill-open" not in overview_html
    assert any(markdown_element.value.endswith("Rejected]") for markdown_element in app_test.markdown)

    app_test.button(key = "compare_beliefs").click().run()
    assert not app_test.exception
    assert len(app_test.session_state["comparison"]["belief_checks"]) == 3

    # the report stays locked until the founder decides what to do next, with a reason
    assert app_test.button(key = "build_report").disabled
    app_test.radio(key = "idea_option").set_value("Focus on one customer group").run()
    assert app_test.button(key = "record_idea_decision").disabled
    assert any(
        markdown_element.value.startswith("**Focus on one customer group**") and "Your choice" in markdown_element.value
        for markdown_element in app_test.markdown
    )
    app_test.text_area(key = "idea_reason").input("Designers describe the problem in the most detail.").run()
    app_test.button(key = "record_idea_decision").click().run()
    assert app_test.session_state["chosen_idea_decision"].kind == "narrow_segment"

    app_test.button(key = "build_report").click().run()

    assert not app_test.exception
    report_outputs = app_test.session_state["report_outputs"]
    report_markdown = report_outputs["report_markdown"]
    decision_section = report_markdown.split("## 1.")[1].split("## 2.")[0]
    accepted_section = report_markdown.split("## 3.")[1].split("## 4.")[0]
    rejected_section = report_markdown.split("## 6.")[1].split("## 7.")[0]
    assert "Focus on one customer group" in decision_section
    assert "Designers describe the problem in the most detail." in decision_section
    assert first_theme.title in accepted_section
    assert "Matches what I heard." in accepted_section
    assert second_theme.title in rejected_section
    assert report_outputs["summary_html"].startswith("<!doctype html>")
    assert report_outputs["quotes_csv"].startswith("evidence_id,")

    # the one-page summary is shown as the page that will be printed
    summary_frames = app_test.get("iframe")
    assert len(summary_frames) == 1
    assert summary_frames[0].proto.srcdoc == report_outputs["summary_html"]



def test_the_sample_run_is_scored_against_its_planted_test_cases(app_test):

    app_test.run()
    app_test.button(key = "use_sample_beliefs").click().run()
    app_test.button(key = "record_beliefs").click().run()
    app_test.button(key = "run_analysis").click().run()

    assert not app_test.exception
    assert any("planted test cases" in markdown_element.value for markdown_element in app_test.markdown)



def test_a_pasted_transcript_becomes_an_interview_once_mapped(app_test):

    app_test.run()
    app_test.radio(key = "interview_source").set_value("Upload my own transcripts").run()
    app_test.text_area(key = "pasted_transcript").input(
        "Emran: How do you keep track of unpaid invoices today?\n"
        "Lena: A spreadsheet. I colour the row red when a client is late.\n"
        "Emran: What happened the last time?"
    ).run()

    assert app_test.session_state["interviews"] is None
    assert app_test.multiselect(key = "map_interviewers::Pasted transcript").value == ["Emran"]

    app_test.text_input(key = "map_segment::Pasted transcript").input("Designers").run()

    assert not app_test.exception
    interviews = app_test.session_state["interviews"]
    assert len(interviews) == 1 and interviews[0].segment == "Designers"
    assert interviews[0].turns[1].text == "A spreadsheet. I colour the row red when a client is late."



def test_a_changed_theme_decision_asks_for_a_new_comparison(app_test):

    app_test.run()
    app_test.button(key = "use_sample_beliefs").click().run()
    app_test.button(key = "record_beliefs").click().run()
    app_test.button(key = "run_analysis").click().run()
    analysis_result = app_test.session_state["analysis_result"]
    for theme in analysis_result.themes:
        app_test.radio(key = f"decision_{theme.theme_identifier}").set_value("Accept").run()
    app_test.button(key = "compare_beliefs").click().run()

    app_test.radio(key = f"decision_{analysis_result.themes[0].theme_identifier}").set_value("Reject").run()

    assert any("Compare again" in warning.value for warning in app_test.warning)



def test_the_question_check_flags_questions_and_suggests_a_revised_list(app_test):

    app_test.run()
    app_test.segmented_control(key = "app_mode").set_value("Prepare interviews").run()
    app_test.button(key = "use_sample_questions").click().run()
    assert app_test.text_area(key = "prepare_questions").value.startswith("Tell me about the last time")

    app_test.button(key = "check_questions").click().run()

    assert not app_test.exception
    question_check = app_test.session_state["question_check"]
    assert len(question_check.questions) == 10
    assert any(reviewed_question.severity == "fix" for reviewed_question in question_check.questions)
    assert any("Tell me about the last time a client paid you late." in code_block.value for code_block in app_test.code)

    # the questions to fix are listed first, and the questions that look fine are folded away
    severity_counts = {severity: sum(1 for reviewed_question in question_check.questions if reviewed_question.severity == severity) for severity in ("fix", "consider", "fine")}
    subheader_texts = [subheader.value for subheader in app_test.subheader]
    assert f"To fix ({severity_counts['fix']})" in subheader_texts
    if severity_counts["consider"]:
        assert subheader_texts.index(f"To fix ({severity_counts['fix']})") < subheader_texts.index(f"To consider ({severity_counts['consider']})")
    if severity_counts["fine"]:
        assert any(expander.label == f"Questions that look fine ({severity_counts['fine']})" for expander in app_test.expander)



def test_uploaded_transcripts_of_any_format_become_interviews_once_mapped():

    own_format = "Interview: 7\nInterviewee: Ada Example\nSegment: Testers\n---\nInterviewer: Hello?\nAda: I use a spreadsheet for this every week.\n"
    broken_word_document = b"not a zip archive"
    one_speaker = "Lena: I talk alone here.\nLena: Still alone."

    drafts, read_errors = app_support.prepare_uploaded_transcripts(
        uploaded_transcripts = [
            ("own.txt", own_format.encode("utf-8")),
            ("zoom.vtt", ZOOM_CAPTIONS.encode("utf-8")),
            ("broken.docx", broken_word_document),
            ("alone.txt", one_speaker.encode("utf-8")),
            ("duplicate.txt", own_format.encode("utf-8"))
        ]
    )

    assert [draft.file_name for draft in drafts] == ["own.txt", "zoom.vtt"]
    assert drafts[1].guessed_interviewer == "Emran Hoque"
    assert len(read_errors) == 3
    assert any("broken.docx" in error for error in read_errors)
    assert any("fewer than two speakers" in error for error in read_errors)
    assert any("already used" in error for error in read_errors)

    interviews, mapping_errors = app_support.build_uploaded_interviews(drafts = drafts, speaker_mappings = {})
    assert [interview.interview_identifier for interview in interviews] == ["7"]
    assert any("customer group is missing" in error for error in mapping_errors)

    interviews, mapping_errors = app_support.build_uploaded_interviews(
        drafts = drafts,
        speaker_mappings = {"zoom.vtt": {"interviewer_names": ["Emran Hoque"], "segment": "Designers", "role": "Brand designer"}}
    )
    assert mapping_errors == []
    assert [interview.interview_identifier for interview in interviews] == ["01", "7"]
    assert interviews[0].segment == "Designers"
    assert [turn.speaker_role for turn in interviews[0].turns] == ["interviewer", "interviewee", "interviewer"]



def test_only_the_synthetic_sample_may_be_cached_on_disk():

    sample_parameters = app_support.add_privacy_settings(client_parameters = {"primary_model": "model"}, loaded_source = "sample")
    upload_parameters = app_support.add_privacy_settings(client_parameters = {"primary_model": "model"}, loaded_source = "upload")

    assert sample_parameters["is_cache_write_enabled"] is True
    assert upload_parameters["is_cache_write_enabled"] is False
    assert upload_parameters["primary_model"] == "model"



def test_markdown_special_characters_are_escaped():

    assert app_support.escape_markdown("Paid $120 *late* [twice]") == "Paid \\$120 \\*late\\* \\[twice\\]"
