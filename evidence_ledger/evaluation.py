"""
Scoring a run against the test cases planted in the synthetic sample.

We wrote the ten sample interviews ourselves, so we know what is in them:
which interviewer questions lead, which statements are commitments or only
compliments, who says the problem does not affect them, where the interviewer
pitches, which personal details must disappear, and which deeper cause the
themes should find. This module compares a run with that known answer, so
that the agent's reliability is measured rather than claimed. It reports the
misses and the extra flags as well as the hits.
"""

import json
import pathlib
import re
from typing import Dict, List, Optional

from evidence_ledger import interview_quality
from evidence_ledger import schemas


CATEGORY_LABELS = {
    "interviewer_turns": "Leading, hypothetical or pitching interviewer turns",
    "early_pitch": "Interviews where the idea was pitched early",
    "commitment": "Commitments",
    "compliment": "Compliments and promises",
    "non_problem": "\"Not a problem for me\" statements",
    "personal_data": "Personal details removed before any model step",
    "deeper_cause": "The deeper cause behind late payments",
    "beliefs": "Belief verdicts",
    "planned_questions": "Flawed planned questions (question check)"
}



def load_planted_cases(planted_cases_path: str) -> dict:
    """
    Load the planted test cases from their JSON file.
    """

    return json.loads(pathlib.Path(planted_cases_path).read_text(encoding = "utf-8"))



class PlantedCaseEvaluator:

    def __init__(self, planted_cases: dict):
        """
        Initialise the evaluator with the known answer.

        Parameters
        ----------
        planted_cases : dict
            The planted test cases, as stored in ``planted_cases.json``.
        """

        self.planted_cases = planted_cases


    def evaluate(
            self,
            analysis_result: schemas.AnalysisResult,
            belief_checks: Optional[List[schemas.BeliefCheck]] = None,
            question_check: Optional[schemas.QuestionReview] = None
    ) -> schemas.PlantedCaseReport:
        """
        Score a run against every planted test case.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis of the sample interviews.
        belief_checks : list of BeliefCheck, optional
            The comparison of the sample founder's beliefs with the evidence.
        question_check : QuestionReview, optional
            The check of the sample founder's planned questions.

        Returns
        -------
        PlantedCaseReport
            One score per kind of test case, and the totals.
        """

        scores = [
            self.__score_interviewer_turns(analysis_result = analysis_result),
            self.__score_early_pitch(analysis_result = analysis_result)
        ]
        for evidence_kind in ("commitment", "compliment", "non_problem"):
            scores.append(self.__score_evidence(analysis_result = analysis_result, evidence_kind = evidence_kind))
        scores.append(self.__score_personal_data(analysis_result = analysis_result))
        scores.append(self.__score_deeper_cause(analysis_result = analysis_result))
        if belief_checks:
            scores.append(self.__score_beliefs(belief_checks = belief_checks))
        if question_check is not None:
            scores.append(self.__score_planned_questions(question_check = question_check))

        return schemas.PlantedCaseReport(
            scores = scores,
            planted_count = sum(score.planted_count for score in scores),
            found_count = sum(score.found_count for score in scores),
            extra_count = sum(len(score.extra) for score in scores)
        )


    def __score_interviewer_turns(self, analysis_result: schemas.AnalysisResult) -> schemas.PlantedCaseScore:

        planted_turns = {case["turn"]: case for case in self.planted_cases["interviewer_turns"]["flag"]}
        borderline_turns = set(self.planted_cases["interviewer_turns"].get("borderline", []))
        flagged_turns = {leading_question.question_identifier: leading_question for leading_question in analysis_result.leading_questions}

        return schemas.PlantedCaseScore(
            category = "interviewer_turns",
            label = CATEGORY_LABELS["interviewer_turns"],
            planted_count = len(planted_turns),
            found_count = sum(turn in flagged_turns for turn in planted_turns),
            missed = [f"{turn}: \"{case['text']}\"" for turn, case in planted_turns.items() if turn not in flagged_turns],
            extra = [
                f"{turn}: \"{flagged_turns[turn].question_text}\""
                for turn in sorted(flagged_turns)
                if turn not in planted_turns and turn not in borderline_turns
            ],
            borderline = [f"{turn}: \"{flagged_turns[turn].question_text}\"" for turn in sorted(flagged_turns) if turn in borderline_turns]
        )


    def __score_early_pitch(self, analysis_result: schemas.AnalysisResult) -> schemas.PlantedCaseScore:

        interview_feedback = interview_quality.measure_interviews(interviews = analysis_result.interviews, leading_questions = analysis_result.leading_questions)
        early_pitch_interviews = {feedback.interview_identifier for feedback in interview_feedback if feedback.early_pitch_turn_identifier}
        planted_interviews = set(self.planted_cases["early_pitch_interviews"])

        return schemas.PlantedCaseScore(
            category = "early_pitch",
            label = CATEGORY_LABELS["early_pitch"],
            planted_count = len(planted_interviews),
            found_count = len(planted_interviews & early_pitch_interviews),
            missed = [f"Interview {identifier}" for identifier in sorted(planted_interviews - early_pitch_interviews)],
            extra = [f"Interview {identifier}" for identifier in sorted(early_pitch_interviews - planted_interviews)]
        )


    def __score_evidence(self, analysis_result: schemas.AnalysisResult, evidence_kind: str) -> schemas.PlantedCaseScore:

        planted_cases = [case for case in self.planted_cases["evidence"] if case["kind"] == evidence_kind]
        kind_items = [evidence_item for evidence_item in analysis_result.evidence if evidence_item.is_verified and evidence_item.kind == evidence_kind]

        matched_identifiers = set()
        missed = []
        for case in planted_cases:
            matching_items = [
                evidence_item
                for evidence_item in kind_items
                if evidence_item.interview_identifier == case["interview"] and case["phrase"].lower() in evidence_item.quote.lower()
            ]
            if matching_items:
                matched_identifiers.update(evidence_item.evidence_identifier for evidence_item in matching_items)
            else:
                missed.append(f"Interview {case['interview']}: {case['label']}")

        return schemas.PlantedCaseScore(
            category = evidence_kind,
            label = CATEGORY_LABELS[evidence_kind],
            planted_count = len(planted_cases),
            found_count = len(planted_cases) - len(missed),
            missed = missed,
            # items of this kind that match no planted case are listed for a human to judge; they are not necessarily wrong
            extra = [
                f"Interview {evidence_item.interview_identifier}: \"{evidence_item.quote}\""
                for evidence_item in kind_items
                if evidence_item.evidence_identifier not in matched_identifiers
            ]
        )


    def __score_personal_data(self, analysis_result: schemas.AnalysisResult) -> schemas.PlantedCaseScore:

        turn_text = "\n".join(turn.text for interview in analysis_result.interviews for turn in interview.turns)
        missed = []
        for personal_text in self.planted_cases["personal_data"]:
            if "@" in personal_text or any(character.isdigit() for character in personal_text):
                # addresses and numbers are checked as written
                leaked_parts = [personal_text] if personal_text in turn_text else []
            else:
                leaked_parts = [
                    name_part
                    for name_part in personal_text.split()
                    if len(name_part) >= 3 and re.search(rf"\b{re.escape(name_part)}\b", turn_text, flags = re.IGNORECASE)
                ]
            if leaked_parts:
                missed.append(f"{personal_text}: still in the text ({', '.join(leaked_parts)})")

        return schemas.PlantedCaseScore(
            category = "personal_data",
            label = CATEGORY_LABELS["personal_data"],
            planted_count = len(self.planted_cases["personal_data"]),
            found_count = len(self.planted_cases["personal_data"]) - len(missed),
            missed = missed
        )


    def __score_deeper_cause(self, analysis_result: schemas.AnalysisResult) -> schemas.PlantedCaseScore:

        deeper_cause = self.planted_cases["deeper_cause"]
        matching_themes = [
            theme
            for theme in analysis_result.themes
            if any(keyword in f"{theme.title} {theme.description}".lower() for keyword in deeper_cause["keywords"])
            and theme.assessment is not None
            and theme.assessment.interviewee_count >= deeper_cause["minimum_interviewees"]
        ]

        return schemas.PlantedCaseScore(
            category = "deeper_cause",
            label = CATEGORY_LABELS["deeper_cause"],
            planted_count = 1,
            found_count = 1 if matching_themes else 0,
            missed = [] if matching_themes else [f"No theme with at least {deeper_cause['minimum_interviewees']} interviewees about {deeper_cause['label']}"]
        )


    def __score_beliefs(self, belief_checks: List[schemas.BeliefCheck]) -> schemas.PlantedCaseScore:

        expectations: Dict[str, dict] = self.planted_cases["beliefs"]
        verdict_by_belief = {belief_check.belief_identifier: belief_check.verdict for belief_check in belief_checks}
        missed = [
            f"{belief_identifier}: expected {' or '.join(expectation['expected'])}, got {verdict_by_belief.get(belief_identifier, 'nothing')} ({expectation['label']})"
            for belief_identifier, expectation in expectations.items()
            if verdict_by_belief.get(belief_identifier) not in expectation["expected"]
        ]

        return schemas.PlantedCaseScore(
            category = "beliefs",
            label = CATEGORY_LABELS["beliefs"],
            planted_count = len(expectations),
            found_count = len(expectations) - len(missed),
            missed = missed
        )


    def __score_planned_questions(self, question_check: schemas.QuestionReview) -> schemas.PlantedCaseScore:

        planned = self.planted_cases["planned_questions"]
        question_by_number = {reviewed_question.question_number: reviewed_question for reviewed_question in question_check.questions}
        flagged_numbers = {number for number, reviewed_question in question_by_number.items() if reviewed_question.severity != "fine"}
        planted_numbers = [case["number"] for case in planned["flag"]]

        return schemas.PlantedCaseScore(
            category = "planned_questions",
            label = CATEGORY_LABELS["planned_questions"],
            planted_count = len(planted_numbers),
            found_count = sum(number in flagged_numbers for number in planted_numbers),
            missed = [f"Question {number}: \"{question_by_number[number].question_text}\"" for number in planted_numbers if number not in flagged_numbers and number in question_by_number],
            extra = [f"Question {number}: \"{question_by_number[number].question_text}\"" for number in planned["fine"] if number in flagged_numbers],
            borderline = [f"Question {number}: \"{question_by_number[number].question_text}\"" for number in planned.get("borderline", []) if number in flagged_numbers]
        )
