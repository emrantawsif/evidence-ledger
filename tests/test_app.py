"""
Tests of the Streamlit app with Streamlit's headless app tester and the fake model.
"""

import pathlib

import pytest
from streamlit.testing.v1 import AppTest

from evidence_ledger import app_support


APP_PATH = pathlib.Path(__file__).resolve().parent.parent / "app.py"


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

    # the report stays locked until every theme has a decision
    assert app_test.button(key = "build_report").disabled

    first_theme, second_theme = analysis_result.themes[:2]
    for theme in analysis_result.themes:
        app_test.radio(key = f"decision_{theme.theme_identifier}").set_value("Accept").run()
    app_test.radio(key = f"decision_{second_theme.theme_identifier}").set_value("Reject").run()
    app_test.text_input(key = f"note_{first_theme.theme_identifier}").input("Matches what I heard.").run()

    app_test.button(key = "build_report").click().run()

    assert not app_test.exception
    report_markdown = app_test.session_state["report_markdown"]
    accepted_section = report_markdown.split("## 2.")[1].split("## 3.")[0]
    rejected_section = report_markdown.split("## 5.")[1].split("## 6.")[0]
    assert first_theme.title in accepted_section
    assert "Matches what I heard." in accepted_section
    assert second_theme.title in rejected_section
    assert len(app_test.session_state["belief_checks"]) == 3



def test_uploaded_transcripts_are_parsed_with_readable_errors():

    good_transcript = "Interview: 7\nInterviewee: Ada Example\nSegment: Tester\n---\nInterviewer: Hello?\nAda: I use a spreadsheet for this every week.\n"
    broken_transcript = "Interview: 8\nSegment: Tester\nno separator here"

    interviews, errors = app_support.parse_uploaded_transcripts(
        uploaded_transcripts = [
            ("good.txt", good_transcript.encode("utf-8")),
            ("broken.txt", broken_transcript.encode("utf-8")),
            ("duplicate.txt", good_transcript.encode("utf-8")),
            ("binary.txt", b"\xff\xfe\x00\x81")
        ]
    )

    assert [interview.interview_identifier for interview in interviews] == ["7"]
    assert len(errors) == 3
    assert any("broken.txt" in error for error in errors)
    assert any("already used" in error for error in errors)
    assert any("not UTF-8" in error for error in errors)



def test_only_the_synthetic_sample_may_be_cached_on_disk():

    sample_parameters = app_support.add_privacy_settings(client_parameters = {"primary_model": "model"}, loaded_source = "sample")
    upload_parameters = app_support.add_privacy_settings(client_parameters = {"primary_model": "model"}, loaded_source = "upload")

    assert sample_parameters["is_cache_write_enabled"] is True
    assert upload_parameters["is_cache_write_enabled"] is False
    assert upload_parameters["primary_model"] == "model"



def test_markdown_special_characters_are_escaped():

    assert app_support.escape_markdown("Paid $120 *late* [twice]") == "Paid \\$120 \\*late\\* \\[twice\\]"
