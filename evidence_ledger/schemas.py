"""
Data structures shared by the Evidence Ledger pipeline.

The models fall into two groups. The first group describes what a language
model is asked to return at each step; every reply is validated against these
models before any of it is used. The second group describes the records that
the pipeline builds deterministically from those replies, such as verified
evidence, assessed themes and the founder's decisions.
"""

from typing import List, Literal, Optional

import pydantic


SpeakerRole = Literal["interviewer", "interviewee"]
EvidenceKind = Literal["pain", "workaround", "need", "spending", "non_problem"]
NON_PROBLEM_ALIASES = {"no_problem", "not_a_problem", "nonproblem", "non_issue", "not_an_issue"}
EvidenceSignal = Literal["behaviour", "opinion"]
VerificationStatus = Literal["exact", "near_exact", "interviewer_words", "not_found", "too_short"]
ThemeStrength = Literal["strong", "moderate", "weak"]
DecisionKind = Literal["accept", "reject", "needs_more_evidence", "merge"]
BeliefVerdict = Literal["supported", "contradicted", "mixed", "unclear", "no_evidence"]

VERIFIED_STATUSES = ("exact", "near_exact")



# Records built from the transcripts.

class InterviewTurn(pydantic.BaseModel):
    """
    One speaker turn of an interview after personal data has been removed.
    """

    turn_identifier: str
    speaker_role: SpeakerRole
    text: str



class Interview(pydantic.BaseModel):
    """
    A parsed and scrubbed interview, ready to be shown to a language model.
    """

    interview_identifier: str
    interviewee_label: str
    role: str
    segment: str
    experience: str
    location: str
    interview_date: str
    source_name: str
    turns: List[InterviewTurn]
    redaction_count: int = 0



# Replies expected from the language model.

class ExtractedEvidence(pydantic.BaseModel):
    """
    One piece of evidence as proposed by the extraction step.
    """

    kind: EvidenceKind
    signal: EvidenceSignal
    summary: str
    quote: str
    turn_identifier: str


    @pydantic.field_validator("kind", "signal", mode = "before")
    @classmethod
    def normalise_label(cls, value):
        """
        Accept labels regardless of case or American spelling.
        """

        if isinstance(value, str):
            value = value.strip().lower().replace("behavior", "behaviour").replace("-", "_").replace(" ", "_")
            if value in NON_PROBLEM_ALIASES:
                value = "non_problem"
        return value


    @pydantic.field_validator("turn_identifier", mode = "before")
    @classmethod
    def normalise_turn_identifier(cls, value):
        """
        Accept turn identifiers with or without their square brackets.
        """

        if isinstance(value, str):
            value = value.strip().strip("[]").upper()
        return value



class ExtractionReply(pydantic.BaseModel):

    items: List[ExtractedEvidence]



class ProposedTheme(pydantic.BaseModel):

    title: str
    description: str
    evidence_identifiers: List[str]



class GroupingReply(pydantic.BaseModel):

    themes: List[ProposedTheme]



class ThemeAssignment(pydantic.BaseModel):

    evidence_identifier: str
    theme_identifier: str



class RegroupingReply(pydantic.BaseModel):

    assignments: List[ThemeAssignment] = pydantic.Field(default_factory = list)
    new_themes: List[ProposedTheme] = pydantic.Field(default_factory = list)



class LeadingQuestionFlag(pydantic.BaseModel):

    question_identifier: str
    reason: str
    neutral_rewrite: str



class LeadingQuestionReply(pydantic.BaseModel):

    leading_questions: List[LeadingQuestionFlag]



class CounterEvidenceLink(pydantic.BaseModel):

    evidence_identifier: str
    reason: str



class ThemeCounterEvidence(pydantic.BaseModel):

    theme_identifier: str
    counter_evidence: List[CounterEvidenceLink]



class CounterEvidenceReply(pydantic.BaseModel):

    themes: List[ThemeCounterEvidence]



class BeliefMapping(pydantic.BaseModel):

    belief_identifier: str
    supporting_theme_identifiers: List[str]
    contradicting_theme_identifiers: List[str]
    explanation: str



class BeliefMappingReply(pydantic.BaseModel):

    beliefs: List[BeliefMapping]



class SuggestedQuestion(pydantic.BaseModel):

    target_identifier: str
    question: str



class NextQuestionsReply(pydantic.BaseModel):

    questions: List[SuggestedQuestion]



# Records built deterministically by the pipeline.

class EvidenceItem(pydantic.BaseModel):
    """
    A piece of evidence together with the outcome of its quote verification.
    """

    evidence_identifier: str
    interview_identifier: str
    interviewee_label: str
    segment: str
    kind: EvidenceKind
    signal: EvidenceSignal
    summary: str
    quote: str
    turn_identifier: str
    verification_status: VerificationStatus
    is_answer_to_leading_question: bool = False


    @property
    def is_verified(self) -> bool:
        """
        Return whether the quote was found in the interviewee's own words.
        """

        return self.verification_status in VERIFIED_STATUSES



class LeadingQuestion(pydantic.BaseModel):
    """
    An interviewer question flagged as leading, hypothetical or pitching.
    """

    question_identifier: str
    interview_identifier: str
    turn_identifier: str
    question_text: str
    reason: str
    neutral_rewrite: str
    detected_by: Literal["language_model", "pattern"] = "language_model"



class ThemeAssessment(pydantic.BaseModel):
    """
    The transparent, rule-based strength assessment of a theme.
    """

    strength: ThemeStrength
    interviewee_count: int
    total_interviewee_count: int
    segment_names: List[str]
    behaviour_share: float
    led_share: float
    counter_evidence_count: int
    counter_interviewee_count: int
    reasons: List[str]
    flags: List[str]



class Theme(pydantic.BaseModel):
    """
    A group of verified evidence items, with its counter-evidence and assessment.
    """

    theme_identifier: str
    title: str
    description: str
    evidence_identifiers: List[str]
    counter_evidence: List[CounterEvidenceLink] = pydantic.Field(default_factory = list)
    assessment: Optional[ThemeAssessment] = None



class TraceEntry(pydantic.BaseModel):
    """
    One language-model call, recorded for the AI Disclosure Statement.
    """

    step_name: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    seconds: float
    attempt_count: int
    is_cache_hit: bool
    is_successful: bool = True
    rate_limit_wait_seconds: float = 0.0
    invalid_reply_count: int = 0
    failure_reason: str = ""



class AnalysisResult(pydantic.BaseModel):
    """
    Everything the analysis produces before the founder reviews it.
    """

    interviews: List[Interview]
    evidence: List[EvidenceItem]
    themes: List[Theme]
    ungrouped_evidence_identifiers: List[str]
    leading_questions: List[LeadingQuestion]
    analysis_notes: List[str]
    trace: List[TraceEntry]
    started_at: str
    finished_at: str



class Belief(pydantic.BaseModel):
    """
    A belief the founder records before seeing any analysis.
    """

    belief_identifier: str
    text: str
    recorded_at: str



class FounderDecision(pydantic.BaseModel):
    """
    The founder's decision about one theme at the second checkpoint.
    """

    theme_identifier: str
    decision: DecisionKind
    merge_target_identifier: Optional[str] = None
    edited_title: Optional[str] = None
    note: str = ""
    decided_at: str



class ReviewedTheme(pydantic.BaseModel):
    """
    A theme after the founder's decisions have been applied, including merges.
    """

    theme: Theme
    decision: Optional[FounderDecision] = None
    merged_theme_identifiers: List[str] = pydantic.Field(default_factory = list)


    @property
    def is_active(self) -> bool:
        """
        Return whether the theme still counts after the founder's review.
        """

        return self.decision is None or self.decision.decision not in ("reject", "merge")



class BeliefCheck(pydantic.BaseModel):
    """
    A comparison between one recorded belief and the evidence.
    """

    belief_identifier: str
    belief_text: str
    recorded_at: str
    supporting_theme_identifiers: List[str]
    contradicting_theme_identifiers: List[str]
    supporting_interviewee_count: int
    contradicting_interviewee_count: int
    verdict: BeliefVerdict
    explanation: str
