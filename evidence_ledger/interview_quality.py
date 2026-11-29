"""
Rule-based checks for leading and hypothetical interview questions.

These patterns serve two purposes. They are the fallback when the language
model's question review is unavailable, and they screen the questions the
agent itself suggests for the next interview round, so that the agent does not
commit the mistakes it warns the founder about.
"""

import re
from typing import List, Optional, Tuple


GENERIC_NEUTRAL_REWRITE = "Tell me about the last time this happened. What did you do?"

LEADING_QUESTION_RULES = [
    (re.compile(r"^\s*(so\s+)?(wouldn't|won't|don't|doesn't|isn't|aren't|didn't|can't|couldn't|shouldn't)\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for."),
    (re.compile(r"\b(right|correct|true)\s*\?\s*$", flags = re.IGNORECASE), "Asks the interviewee to confirm the interviewer's view."),
    (re.compile(r"\bdon't you (think|agree|feel)\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for."),
    (re.compile(r"\bwould you (use|pay|buy|like|want|try|switch|sign up)\b", flags = re.IGNORECASE), "Asks for a prediction about future behaviour."),
    (re.compile(r"\bhow much would you (pay|spend)\b", flags = re.IGNORECASE), "Asks for a hypothetical price instead of real spending."),
    (re.compile(r"^\s*if (there|we|i|you) (were|was|had|built|made|offered)\b", flags = re.IGNORECASE), "Asks the interviewee to imagine a product."),
    (re.compile(r"\bwouldn't it be\b", flags = re.IGNORECASE), "Suggests the answer the interviewer hopes for.")
]



def find_leading_question_reason(question_text: str) -> Optional[str]:
    """
    Return why a question is leading or hypothetical, or ``None`` if it looks neutral.

    Parameters
    ----------
    question_text : str
        The question to check.

    Returns
    -------
    str or None
        A short reason, or ``None`` if no rule matches.
    """

    for question_pattern, reason in LEADING_QUESTION_RULES:
        if question_pattern.search(question_text):
            return reason

    return None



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
