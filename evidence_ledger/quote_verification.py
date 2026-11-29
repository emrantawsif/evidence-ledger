"""
Deterministic verification of quotes against the interview transcripts.

A language model can misquote, merge turns or attribute the interviewer's words
to the interviewee. Every quote is therefore checked against the scrubbed
transcript before it may count as evidence.
"""

import difflib
import re
import unicodedata
from typing import List, Optional, Tuple

from evidence_ledger import schemas



def normalise_text(text: str) -> str:
    """
    Reduce text to lower-case words so that punctuation and spacing differences do not matter.

    Parameters
    ----------
    text : str
        The text to normalise.

    Returns
    -------
    str
        The words of the text, lower-cased and separated by single spaces.
    """

    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("’", "").replace("‘", "").replace("'", "")
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()



class QuoteVerifier:

    def __init__(self, verification_parameters: Optional[dict] = None):
        """
        Initialise the verifier with its default thresholds and any overrides.

        Parameters
        ----------
        verification_parameters : dict, optional
            Overrides for the default verification thresholds.
        """

        self.__initialize_variables()
        self.update_verification_parameters(verification_parameters)


    def __initialize_variables(self):

        self.verification_parameters = {
            "near_exact_coverage_threshold": 0.9,
            "minimum_quote_characters": 15,
            "minimum_matching_block_characters": 4,
            "ellipsis_markers": ["...", "…"]
        }


    def update_verification_parameters(self, verification_parameters: dict):

        if verification_parameters:
            self.verification_parameters.update(verification_parameters)


    def verify_quote(
            self,
            quote: str,
            interview: schemas.Interview,
            cited_turn_identifier: Optional[str] = None
    ) -> Tuple[schemas.VerificationStatus, Optional[str]]:
        """
        Classify a quote by where, and how closely, it appears in an interview.

        The interviewee's turns are searched first, starting with the turn the
        language model cited. Only if the quote is not there are the
        interviewer's turns searched, because a quote found only in a question
        shows words put into the interviewee's mouth.

        Parameters
        ----------
        quote : str
            The quote proposed by the language model.
        interview : Interview
            The scrubbed interview the quote should come from.
        cited_turn_identifier : str, optional
            The turn the language model said the quote comes from.

        Returns
        -------
        tuple of (str, str or None)
            The verification status, and the identifier of the turn that
            contains the quote, or ``None`` if it was not found.
        """

        quote_fragments = self.__split_into_fragments(quote = quote)
        joined_quote = " ".join(quote_fragments)

        if len(joined_quote) < self.verification_parameters["minimum_quote_characters"]:
            return "too_short", None

        interviewee_turns = [turn for turn in interview.turns if turn.speaker_role == "interviewee"]
        interviewer_turns = [turn for turn in interview.turns if turn.speaker_role == "interviewer"]

        # the cited turn is tried first so that a repeated phrase is attributed to it
        interviewee_turns.sort(key = lambda turn: turn.turn_identifier != cited_turn_identifier)

        for turn in interviewee_turns:
            if self.__contains_fragments_in_order(text = normalise_text(turn.text), fragments = quote_fragments):
                return "exact", turn.turn_identifier

        for turn in interviewee_turns:
            if self.__calculate_coverage(quote = joined_quote, text = normalise_text(turn.text)) >= self.verification_parameters["near_exact_coverage_threshold"]:
                return "near_exact", turn.turn_identifier

        for turn in interviewer_turns:
            normalised_turn_text = normalise_text(turn.text)
            is_contained = self.__contains_fragments_in_order(text = normalised_turn_text, fragments = quote_fragments)
            is_close = self.__calculate_coverage(quote = joined_quote, text = normalised_turn_text) >= self.verification_parameters["near_exact_coverage_threshold"]
            if is_contained or is_close:
                return "interviewer_words", turn.turn_identifier

        return "not_found", None


    def __split_into_fragments(self, quote: str) -> List[str]:

        fragment_texts = [quote]
        for ellipsis_marker in self.verification_parameters["ellipsis_markers"]:
            fragment_texts = [part for fragment_text in fragment_texts for part in fragment_text.split(ellipsis_marker)]

        normalised_fragments = [normalise_text(fragment_text) for fragment_text in fragment_texts]
        return [fragment for fragment in normalised_fragments if fragment]


    def __contains_fragments_in_order(self, text: str, fragments: List[str]) -> bool:

        search_start = 0
        for fragment in fragments:
            fragment_position = text.find(fragment, search_start)
            if fragment_position < 0:
                return False
            search_start = fragment_position + len(fragment)

        return True


    def __calculate_coverage(self, quote: str, text: str) -> float:

        if not quote or not text:
            return 0.0

        sequence_matcher = difflib.SequenceMatcher(None, quote, text, autojunk = False)
        matched_characters = sum(
            matching_block.size
            for matching_block in sequence_matcher.get_matching_blocks()
            if matching_block.size >= self.verification_parameters["minimum_matching_block_characters"]
        )

        return matched_characters / len(quote)
