"""
Tests of the question check before the interviews.
"""

from evidence_ledger import interview_quality
from evidence_ledger import language_model
from evidence_ledger import question_review
from evidence_ledger import schemas
from tests import fakes


SAMPLE_QUESTIONS = [
    "Tell me about the last time a client paid you late.",
    "Wouldn't it be great if reminders went out automatically?",
    "How much would you pay for a tool that chases invoices for you?",
    "Do you find chasing payments stressful?",
    "Is invoicing a big problem for you and how do you solve it?",
    "What tools do you pay for in your business today, and why?"
]



class KeylessClient:
    """
    A client that behaves like the real one without an API key.
    """

    def __init__(self):

        self.trace = []


    def complete_json(self, step_name: str, system_prompt: str, user_prompt: str, reply_model: type):

        raise language_model.ApiKeyError("No API key is set.")



def build_beliefs():

    return [
        schemas.Belief(belief_identifier = "B1", text = "Chasing late payments is the biggest pain.", recorded_at = "2026-11-30 10:00:00 UTC"),
        schemas.Belief(belief_identifier = "B2", text = "Freelancers would pay for reminders.", recorded_at = "2026-11-30 10:00:00 UTC"),
        schemas.Belief(belief_identifier = "B3", text = "Existing tools are too complicated.", recorded_at = "2026-11-30 10:00:00 UTC")
    ]



def test_pasted_guides_are_split_into_questions_without_their_numbering():

    pasted_text = "1. Tell me about your week.\n\n2) What do you use today?\n- How much does it cost?\nQ4: Who decides?\n• Anything else?"

    assert question_review.split_question_text(question_text = pasted_text) == [
        "Tell me about your week.",
        "What do you use today?",
        "How much does it cost?",
        "Who decides?",
        "Anything else?"
    ]



def test_the_built_in_rules_name_each_kind_of_problem():

    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[0])[0] == "none"
    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[1])[0] == "leading"
    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[2])[0] == "hypothetical"
    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[3])[0] == "closed"
    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[4])[0] == "double"
    assert interview_quality.review_planned_question(question_text = SAMPLE_QUESTIONS[5])[0] == "none"
    assert interview_quality.review_planned_question(question_text = "We're building an app for this. What do you think?")[0] == "pitch"



def test_a_follow_up_about_the_same_event_is_not_a_second_question():

    same_story_questions = [
        "When did you last lose a client, and what happened?",
        "Think of the last invoice that was paid late. When was it, and what did you do?",
        "Tell me about the last time a client paid late and what you did about it."
    ]
    for question_text in same_story_questions:
        assert interview_quality.review_planned_question(question_text = question_text)[0] == "none", question_text

    # a second question about something else is still flagged
    assert interview_quality.review_planned_question(question_text = "What do you use today and what does it cost?")[0] == "double"
    assert interview_quality.review_planned_question(question_text = "When did you last lose a client, and how do you find new ones?")[0] == "double"



def test_the_model_review_is_combined_with_the_rules():

    question_reviewer = question_review.QuestionReviewer(language_model_client = fakes.FakeLanguageModelClient())

    question_check = question_reviewer.review_questions(question_texts = SAMPLE_QUESTIONS, beliefs = build_beliefs())
    reviewed = {reviewed_question.question_number: reviewed_question for reviewed_question in question_check.questions}

    assert [reviewed_question.question_number for reviewed_question in question_check.questions] == [1, 2, 3, 4, 5, 6]
    assert reviewed[1].severity == "fine" and reviewed[1].neutral_rewrite == ""
    assert reviewed[2].issue == "leading" and reviewed[2].severity == "fix" and reviewed[2].detected_by == "both"
    assert reviewed[3].issue == "hypothetical" and reviewed[3].neutral_rewrite == "What did you do the last time this happened?"

    # the fake model calls the double question fine; the rules keep the flag
    assert reviewed[5].issue == "double" and reviewed[5].detected_by == "pattern"
    assert reviewed[5].neutral_rewrite == interview_quality.GENERIC_NEUTRAL_REWRITE

    # labels in other spellings are normalised
    assert reviewed[6].topic == "current_practice"



def test_beliefs_without_a_sound_question_get_a_suggestion():

    question_reviewer = question_review.QuestionReviewer(language_model_client = fakes.FakeLanguageModelClient())

    question_check = question_reviewer.review_questions(question_texts = SAMPLE_QUESTIONS, beliefs = build_beliefs())
    suggested_beliefs = [suggestion.belief_identifier for suggestion in question_check.untested_belief_suggestions]

    assert question_check.tested_belief_identifiers == ["B1"]
    assert suggested_beliefs == ["B2", "B3"]

    # the hypothetical suggestion the fake adds for B2 is screened out
    assert all(not suggestion.question.lower().startswith("would you") for suggestion in question_check.untested_belief_suggestions)
    assert any("dropped for being leading or hypothetical" in note for note in question_check.notes)



def test_missing_topics_and_long_guides_are_pointed_out():

    question_reviewer = question_review.QuestionReviewer(
        language_model_client = KeylessClient(),
        review_parameters = {"recommended_maximum_questions": 3}
    )

    question_check = question_reviewer.review_questions(
        question_texts = ["Do you like your job?", "What do you think about invoices?", "Is it hard?", "Would you use an app?"]
    )

    assert "past_behaviour" in question_check.missing_topics
    assert any("built-in rules only" in note for note in question_check.notes)
    assert any("shorter list" in note for note in question_check.notes)
    assert question_check.questions[3].issue == "hypothetical"
    assert question_check.trace == []
