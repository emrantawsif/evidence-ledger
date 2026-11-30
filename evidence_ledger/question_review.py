"""
The question check before the interviews.

A founder pastes the questions they plan to ask. A language model judges each
question and says which beliefs it would test, and the built-in rules always
run as well, so that obvious mistakes are caught even when the model misses
them or is unavailable. Coverage of the topics that matter most in customer
discovery, past behaviour, current practice and spending, is counted from the
results.
"""

import re
from typing import Dict, List, Optional, Tuple

from evidence_ledger import interview_quality
from evidence_ledger import language_model
from evidence_ledger import prompts
from evidence_ledger import schemas


QUESTION_PREFIX_PATTERN = re.compile(r"^\s*(?:[-*•]|\(?\d{1,2}[.)]|q\d{1,2}[.:)]?)\s*", flags = re.IGNORECASE)
TOPIC_LABELS = {
    "past_behaviour": "specific past events",
    "current_practice": "what they do today",
    "spending": "money or time they spend now",
    "context": "their work and situation",
    "opinion": "views and feelings",
    "future": "predictions and hypotheticals",
    "other": "other"
}
RULE_ISSUES_ALWAYS_KEPT = ("leading", "hypothetical", "pitch", "double")



def split_question_text(question_text: str) -> List[str]:
    """
    Split pasted text into separate questions, one per non-empty line.

    Numbering and bullet marks at the start of a line, such as "1." or "-", are
    removed, because founders often paste a numbered interview guide.

    Parameters
    ----------
    question_text : str
        The pasted text.

    Returns
    -------
    list of str
        The questions, in order.
    """

    questions = []
    for line in question_text.replace("\r\n", "\n").split("\n"):
        question = QUESTION_PREFIX_PATTERN.sub("", line).strip()
        if question:
            questions.append(question)

    return questions



class QuestionReviewer:

    def __init__(
            self,
            language_model_client,
            review_parameters: Optional[dict] = None
    ):
        """
        Initialise the reviewer around a language-model client.

        Parameters
        ----------
        language_model_client : LanguageModelClient
            The client used for the language-model review.
        review_parameters : dict, optional
            Overrides for the default limits and the topics a guide should cover.
        """

        self.language_model_client = language_model_client

        self.__initialize_variables()
        self.update_review_parameters(review_parameters)


    def __initialize_variables(self):

        self.review_parameters = {
            "maximum_questions": 30,
            "recommended_maximum_questions": 15,
            "required_topics": ["past_behaviour", "current_practice", "spending"]
        }


    def update_review_parameters(self, review_parameters: dict):

        if review_parameters:
            self.review_parameters.update(review_parameters)


    def review_questions(
            self,
            question_texts: List[str],
            beliefs: Optional[List[schemas.Belief]] = None
    ) -> schemas.QuestionReview:
        """
        Check planned interview questions and the beliefs they would test.

        Parameters
        ----------
        question_texts : list of str
            The planned questions, in order.
        beliefs : list of Belief, optional
            The founder's beliefs, so that untested beliefs can be pointed out.

        Returns
        -------
        QuestionReview
            Every question with its issue, severity, topic and rewrite, the
            topics the guide does not cover, the beliefs no question tests with
            a suggested question for each, notes and the call trace.

        Raises
        ------
        ValueError
            If no question is given.
        """

        beliefs = beliefs or []
        question_texts = [question_text.strip() for question_text in question_texts if question_text and question_text.strip()]
        if not question_texts:
            raise ValueError("At least one question is needed for the check.")

        notes = []
        maximum_questions = self.review_parameters["maximum_questions"]
        if len(question_texts) > maximum_questions:
            notes.append(f"Only the first {maximum_questions} questions were checked.")
            question_texts = question_texts[:maximum_questions]

        trace_start = len(self.language_model_client.trace)
        model_assessments, belief_suggestions = self.__ask_language_model(question_texts = question_texts, beliefs = beliefs, notes = notes)

        reviewed_questions = [
            self.__combine_assessments(
                question_number = question_number,
                question_text = question_text,
                model_assessment = model_assessments.get(question_number)
            )
            for question_number, question_text in enumerate(question_texts, start = 1)
        ]

        topic_counts = {topic: 0 for topic in TOPIC_LABELS}
        for reviewed_question in reviewed_questions:
            topic_counts[reviewed_question.topic] += 1
        missing_topics = [topic for topic in self.review_parameters["required_topics"] if topic_counts.get(topic, 0) == 0]

        # a question with a serious issue would test a belief unfairly, so only sound questions count as testing one
        known_belief_identifiers = [belief.belief_identifier for belief in beliefs]
        tested_belief_identifiers = sorted(
            {
                belief_identifier
                for reviewed_question in reviewed_questions
                if reviewed_question.severity != "fix"
                for belief_identifier in reviewed_question.belief_identifiers
                if belief_identifier in known_belief_identifiers
            },
            key = known_belief_identifiers.index
        )
        untested_belief_suggestions = [
            suggestion
            for suggestion in belief_suggestions
            if suggestion.belief_identifier in known_belief_identifiers and suggestion.belief_identifier not in tested_belief_identifiers
        ]

        if len(question_texts) > self.review_parameters["recommended_maximum_questions"]:
            notes.append(
                f"The guide has {len(question_texts)} questions. A shorter list leaves more time for follow-up questions, "
                "which is where most of the learning happens."
            )

        return schemas.QuestionReview(
            questions = reviewed_questions,
            topic_counts = topic_counts,
            missing_topics = missing_topics,
            untested_belief_suggestions = untested_belief_suggestions,
            tested_belief_identifiers = tested_belief_identifiers,
            notes = notes,
            trace = list(self.language_model_client.trace[trace_start:])
        )


    def __ask_language_model(
            self,
            question_texts: List[str],
            beliefs: List[schemas.Belief],
            notes: List[str]
    ) -> Tuple[Dict[int, schemas.PlannedQuestionAssessment], List[schemas.BeliefQuestionSuggestion]]:

        try:
            review_reply = self.language_model_client.complete_json(
                step_name = "question_check",
                reply_model = schemas.QuestionReviewReply,
                **prompts.build_question_review_prompts(question_texts = question_texts, beliefs = beliefs)
            )
        except language_model.ApiKeyError:
            notes.append("Checked with the built-in rules only, because no API key is set. The rules catch common mistakes but cannot say which beliefs a question tests.")
            return {}, []
        except language_model.LanguageModelError as error:
            notes.append(f"Checked with the built-in rules only, because the language-model check failed ({error}).")
            return {}, []

        model_assessments = {
            model_assessment.question_number: model_assessment
            for model_assessment in review_reply.questions
            if 1 <= model_assessment.question_number <= len(question_texts)
        }

        # a suggested question must pass the same rules as the founder's own
        belief_suggestions = []
        rejected_count = 0
        for belief_suggestion in review_reply.belief_questions:
            suggested_question = belief_suggestion.question.strip()
            if not suggested_question:
                continue
            if interview_quality.find_leading_question_reason(question_text = suggested_question) is not None:
                rejected_count += 1
                continue
            belief_suggestions.append(
                schemas.BeliefQuestionSuggestion(
                    belief_identifier = belief_suggestion.belief_identifier.strip().strip("[]").upper(),
                    question = suggested_question
                )
            )

        if rejected_count:
            notes.append(f"{rejected_count} suggested question{'s were' if rejected_count != 1 else ' was'} dropped for being leading or hypothetical.")

        return model_assessments, belief_suggestions


    def __combine_assessments(
            self,
            question_number: int,
            question_text: str,
            model_assessment: Optional[schemas.PlannedQuestionAssessment]
    ) -> schemas.ReviewedQuestion:

        rule_issue, rule_reason = interview_quality.review_planned_question(question_text = question_text)
        rule_topic = interview_quality.classify_question_topic(question_text = question_text)

        if model_assessment is None:
            issue, reason, rewrite, topic, belief_identifiers = rule_issue, rule_reason, "", rule_topic, []
            detected_by = "pattern" if rule_issue != "none" else "none"
        else:
            issue = model_assessment.issue
            reason = model_assessment.reason.strip()
            rewrite = model_assessment.neutral_rewrite.strip()
            topic = model_assessment.topic
            belief_identifiers = [identifier.strip().strip("[]").upper() for identifier in model_assessment.belief_identifiers]
            detected_by = "language_model" if issue != "none" else "none"

            # the rules catch obvious mistakes the model may let through
            if issue == "none" and rule_issue in RULE_ISSUES_ALWAYS_KEPT:
                issue, reason, detected_by = rule_issue, rule_reason, "pattern"
            elif issue != "none" and rule_issue == issue:
                detected_by = "both"

        severity = interview_quality.ISSUE_SEVERITIES[issue]

        # a rewrite that is itself leading or hypothetical would teach the wrong lesson
        if rewrite and interview_quality.find_leading_question_reason(question_text = rewrite) is not None:
            rewrite = ""
        if severity == "fix" and not rewrite:
            rewrite = interview_quality.GENERIC_NEUTRAL_REWRITE
        if issue == "none":
            reason, rewrite = "", ""

        return schemas.ReviewedQuestion(
            question_number = question_number,
            question_text = question_text,
            issue = issue,
            severity = severity,
            topic = topic,
            reason = reason if not reason or reason[-1] in ".!?" else reason + ".",
            neutral_rewrite = rewrite,
            belief_identifiers = belief_identifiers,
            detected_by = detected_by
        )
