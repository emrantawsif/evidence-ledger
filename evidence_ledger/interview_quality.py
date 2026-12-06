"""
Rule-based checks of how interviews are asked and conducted.

The question rules serve three purposes. They are the fallback when the
language model's question review is unavailable, they check the founder's
planned questions before the interviews, and they screen the questions the
agent itself suggests, so that the agent does not commit the mistakes it warns
the founder about. The interview figures, such as how much of the talking the
interviewer did, are counted directly from the transcripts.
"""

import re
from typing import Dict, List, Optional, Tuple

from evidence_ledger import schemas


GENERIC_NEUTRAL_REWRITE = "Tell me about the last time this happened. What did you do?"

# each rule names the issue it detects; the order matters, because the first matching rule wins
LEADING_QUESTION_RULES = [
    (re.compile(r"^\s*(so\s+)?(wouldn't|won't|don't|doesn't|isn't|aren't|didn't|can't|couldn't|shouldn't)\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for.", "leading"),
    (re.compile(r"\b(right|correct|true)\s*\?\s*$", flags = re.IGNORECASE), "Asks the interviewee to confirm the interviewer's view.", "leading"),
    (re.compile(r"\bdon't you (think|agree|feel)\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for.", "leading"),
    (re.compile(r"\bwould you (use|pay|buy|like|want|try|switch|sign up)\b", flags = re.IGNORECASE), "Asks for a prediction about future behaviour.", "hypothetical"),
    (re.compile(r"\bhow much would you (pay|spend)\b", flags = re.IGNORECASE), "Asks for a hypothetical price instead of real spending.", "hypothetical"),
    (re.compile(r"^\s*if (there|we|i|you) (were|was|had|built|made|offered)\b", flags = re.IGNORECASE), "Asks the interviewee to imagine a product.", "hypothetical"),
    (re.compile(r"\bwouldn't it be\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for.", "leading")
]

PITCH_RULE = (
    re.compile(
        r"\b(we('re| are)|i('m| am)) (building|developing|making|working on|creating)\b|\b(our|my) (tool|app|product|platform|startup|solution)\b",
        flags = re.IGNORECASE
    ),
    "Describes the founder's own idea instead of asking about the interviewee's experience.",
    "pitch"
)

# follow-ups about the same event are left out on purpose: "and why?", "and what happened?" and "and what did you do?"
# ask for the rest of one story, as in "When did you last lose a client, and what happened?", not for a second answer
DOUBLE_QUESTION_PATTERN = re.compile(
    r"\?.*\?|\b(and|or) (?!what (happened|did you do|you did)\b)(how|what|when|where|who|do|does|did|would|will|can|is|are)\b",
    flags = re.IGNORECASE
)
# prompts such as "Tell me about..." are questions in all but punctuation
QUESTION_PROMPT_PATTERN = re.compile(
    r"^\s*(tell me|walk me through|talk me through|take me through|describe|explain)\b",
    flags = re.IGNORECASE
)
CLOSED_QUESTION_PATTERN = re.compile(
    r"^\s*(do|does|did|is|are|was|were|have|has|had|can|could|will|should)\s+(you|they|it|your|this|that|there|anyone|clients)\b",
    flags = re.IGNORECASE
)

TOPIC_RULES = [
    ("future", re.compile(r"\b(would you|will you|if you|imagine|in the future|if there (were|was))\b", flags = re.IGNORECASE)),
    ("past_behaviour", re.compile(r"\b(last time|tell me about|walk me through|what happened|recent|when did|how did|the last)\b", flags = re.IGNORECASE)),
    ("spending", re.compile(r"\b(pay|paid|spend|spent|cost|price|budget|money|fee|subscription)\b", flags = re.IGNORECASE)),
    ("current_practice", re.compile(r"\b(today|currently|at the moment|right now|how do you|what do you use|who does|keep track)\b", flags = re.IGNORECASE)),
    ("opinion", re.compile(r"\b(do you think|what do you think|how do you feel|do you like|important to you|stressful|find)\b", flags = re.IGNORECASE))
]

ISSUE_SEVERITIES = {
    "leading": "fix",
    "hypothetical": "fix",
    "pitch": "fix",
    "double": "fix",
    "closed": "consider",
    "vague": "consider",
    "none": "fine"
}



def find_question_issue(question_text: str) -> Optional[Tuple[str, str]]:
    """
    Return the issue and reason if a question is leading, hypothetical or a pitch.

    Parameters
    ----------
    question_text : str
        The question or statement to check.

    Returns
    -------
    tuple of (str, str) or None
        The issue (``"leading"``, ``"hypothetical"`` or ``"pitch"``) and a
        short reason, or ``None`` if no rule matches.
    """

    for question_pattern, reason, issue in LEADING_QUESTION_RULES + [PITCH_RULE]:
        if question_pattern.search(question_text):
            return issue, reason

    return None



def find_leading_question_reason(question_text: str) -> Optional[str]:
    """
    Return why a question is leading, hypothetical or a pitch, or ``None`` if it looks neutral.

    Parameters
    ----------
    question_text : str
        The question to check.

    Returns
    -------
    str or None
        A short reason, or ``None`` if no rule matches.
    """

    question_issue = find_question_issue(question_text = question_text)
    return question_issue[1] if question_issue is not None else None



def review_planned_question(question_text: str) -> Tuple[str, str]:
    """
    Check one planned interview question with the built-in rules.

    Leading, hypothetical and pitching questions are checked first, then
    questions that ask two things at once, then closed questions that invite a
    plain yes or no.

    Parameters
    ----------
    question_text : str
        The planned question.

    Returns
    -------
    tuple of (str, str)
        The issue, ``"none"`` if no rule matches, and a short reason.
    """

    question_issue = find_question_issue(question_text = question_text)
    if question_issue is not None:
        return question_issue

    if DOUBLE_QUESTION_PATTERN.search(question_text):
        return "double", "Asks two things at once; the answer usually covers only one."

    if CLOSED_QUESTION_PATTERN.search(question_text):
        return "closed", "Invites a yes or no; asking how or what teaches more."

    return "none", ""



def classify_question_topic(question_text: str) -> str:
    """
    Return what a question asks about, by the built-in rules.

    Parameters
    ----------
    question_text : str
        The question.

    Returns
    -------
    str
        One of the question topics, such as ``"past_behaviour"``, or ``"other"``.
    """

    for topic, topic_pattern in TOPIC_RULES:
        if topic_pattern.search(question_text):
            return topic

    return "other"



def screen_questions(question_texts: List[str]) -> Tuple[List[str], List[str]]:
    """
    Split questions into neutral ones and ones that break interviewing good practice.

    Parameters
    ----------
    question_texts : list of str
        The questions to screen.

    Returns
    -------
    tuple of (list of str, list of str)
        The neutral questions and the rejected questions.
    """

    neutral_questions = []
    rejected_questions = []
    for question_text in question_texts:
        if find_leading_question_reason(question_text = question_text) is None:
            neutral_questions.append(question_text)
        else:
            rejected_questions.append(question_text)

    return neutral_questions, rejected_questions



def count_words(text: str) -> int:
    """
    Count the words in a piece of text.
    """

    return len(text.split())



def measure_interviews(
        interviews: List[schemas.Interview],
        leading_questions: List[schemas.LeadingQuestion],
        feedback_parameters: Optional[dict] = None
) -> List[schemas.InterviewFeedback]:
    """
    Count how each interview was conducted, for the interviewer's own learning.

    The figures are counted from the transcripts, not judged by a model: the
    interviewer's share of the words, the number of questions, the leading,
    hypothetical and pitching turns found by the question review, and long
    statements by the interviewer.

    Parameters
    ----------
    interviews : list of Interview
        The scrubbed interviews.
    leading_questions : list of LeadingQuestion
        The interviewer turns flagged by the question review.
    feedback_parameters : dict, optional
        Overrides for the thresholds behind the notes.

    Returns
    -------
    list of InterviewFeedback
        One entry per interview, in the order given.
    """

    parameters = {
        "high_interviewer_share": 0.35,
        "long_statement_words": 60,
        "early_pitch_fraction": 0.5
    }
    parameters.update(feedback_parameters or {})

    flags_by_turn: Dict[Tuple[str, str], schemas.LeadingQuestion] = {
        (leading_question.interview_identifier, leading_question.turn_identifier): leading_question
        for leading_question in leading_questions
    }

    interview_feedback = []
    for interview in interviews:
        interviewer_turns = [turn for turn in interview.turns if turn.speaker_role == "interviewer"]
        interviewer_word_count = sum(count_words(text = turn.text) for turn in interviewer_turns)
        interviewee_word_count = sum(count_words(text = turn.text) for turn in interview.turns if turn.speaker_role == "interviewee")
        total_word_count = interviewer_word_count + interviewee_word_count
        interviewer_share = interviewer_word_count / total_word_count if total_word_count else 0.0

        interview_flags = [
            flags_by_turn[(interview.interview_identifier, turn.turn_identifier)]
            for turn in interviewer_turns
            if (interview.interview_identifier, turn.turn_identifier) in flags_by_turn
        ]
        leading_count = sum(flag.issue == "leading" for flag in interview_flags)
        hypothetical_count = sum(flag.issue == "hypothetical" for flag in interview_flags)
        pitch_turn_identifiers = [flag.turn_identifier for flag in interview_flags if flag.issue == "pitch"]

        turn_positions = {turn.turn_identifier: turn_index for turn_index, turn in enumerate(interview.turns)}
        early_pitch_turn_identifier = next(
            (
                turn_identifier
                for turn_identifier in pitch_turn_identifiers
                if turn_positions.get(turn_identifier, len(interview.turns)) < parameters["early_pitch_fraction"] * len(interview.turns)
            ),
            None
        )
        long_statement_count = sum(count_words(text = turn.text) > parameters["long_statement_words"] for turn in interviewer_turns)
        question_count = sum("?" in turn.text or bool(QUESTION_PROMPT_PATTERN.search(turn.text)) for turn in interviewer_turns)

        notes = []
        if interviewer_share > parameters["high_interviewer_share"]:
            notes.append(f"The interviewer spoke {interviewer_share:.0%} of the words. Interviewees say more when the interviewer says less.")
        if early_pitch_turn_identifier is not None:
            notes.append(
                f"The idea was described at turn {early_pitch_turn_identifier}, in the first half of the interview, "
                "before the interviewee had said much about their own experience."
            )
        if long_statement_count:
            notes.append(f"{long_statement_count} interviewer turn{'s' if long_statement_count != 1 else ''} ran over {parameters['long_statement_words']} words.")

        interview_feedback.append(
            schemas.InterviewFeedback(
                interview_identifier = interview.interview_identifier,
                segment = interview.segment,
                interviewer_word_count = interviewer_word_count,
                interviewee_word_count = interviewee_word_count,
                interviewer_share = round(interviewer_share, 3),
                question_count = question_count,
                leading_count = leading_count,
                hypothetical_count = hypothetical_count,
                pitch_turn_identifiers = pitch_turn_identifiers,
                early_pitch_turn_identifier = early_pitch_turn_identifier,
                long_statement_count = long_statement_count,
                notes = notes
            )
        )

    return interview_feedback
