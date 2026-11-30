"""
Data structures shared by the Evidence Ledger pipeline.

The models fall into two groups. The first group describes what a language
model is asked to return at each step; every reply is validated against these
models before any of it is used. The second group describes the records that
the pipeline builds deterministically from those replies, such as verified
evidence, assessed themes and the founder's decisions.
"""

from typing import Dict, List, Literal, Optional

import pydantic


SpeakerRole = Literal["interviewer", "interviewee"]
EvidenceKind = Literal["pain", "workaround", "need", "spending", "non_problem", "commitment", "compliment"]
NON_PROBLEM_ALIASES = {"no_problem", "not_a_problem", "nonproblem", "non_issue", "not_an_issue"}
COMMITMENT_ALIASES = {"commitments", "commit"}
COMPLIMENT_ALIASES = {"compliments", "praise", "promise", "future_promise"}
EvidenceSignal = Literal["behaviour", "opinion"]
VerificationStatus = Literal["exact", "near_exact", "interviewer_words", "not_found", "too_short"]
ThemeStrength = Literal["strong", "moderate", "weak"]
DecisionKind = Literal["accept", "reject", "needs_more_evidence", "merge"]
BeliefVerdict = Literal["supported", "contradicted", "mixed", "unclear", "no_evidence"]
InterviewerIssue = Literal["leading", "hypothetical", "pitch"]
PlannedQuestionIssue = Literal["none", "leading", "hypothetical", "pitch", "double", "closed", "vague"]
QuestionTopic = Literal["past_behaviour", "current_practice", "spending", "context", "opinion", "future", "other"]
QuestionSeverity = Literal["fix", "consider", "fine"]
IdeaDecisionKind = Literal["continue", "narrow_segment", "change_problem", "more_interviews", "stop"]

VERIFIED_STATUSES = ("exact", "near_exact")
PROBLEM_KINDS = ("pain", "workaround", "need", "spending", "non_problem")
INTEREST_KINDS = ("commitment", "compliment")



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
            elif value in COMMITMENT_ALIASES:
                value = "commitment"
            elif value in COMPLIMENT_ALIASES:
                value = "compliment"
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



def normalise_choice(value, allowed_values: tuple, default_value: str):
    """
    Map a label from a language model onto one of the allowed values, or onto a default.

    Models sometimes vary the case or spelling of a label, or invent a new
    one. A known label is normalised; an unknown label falls back to the
    default, so that one odd label does not invalidate a whole reply.
    """

    if not isinstance(value, str):
        return default_value

    normalised_value = value.strip().lower().replace("behavior", "behaviour").replace("-", "_").replace(" ", "_")
    return normalised_value if normalised_value in allowed_values else default_value



class LeadingQuestionFlag(pydantic.BaseModel):

    question_identifier: str
    reason: str
    neutral_rewrite: str
    issue: InterviewerIssue = "leading"


    @pydantic.field_validator("issue", mode = "before")
    @classmethod
    def normalise_issue(cls, value):
        """
        Accept the issue label regardless of case, and treat unknown labels as leading.
        """

        return normalise_choice(value = value, allowed_values = ("leading", "hypothetical", "pitch"), default_value = "leading")



class LeadingQuestionReply(pydantic.BaseModel):

    leading_questions: List[LeadingQuestionFlag]



class PlannedQuestionAssessment(pydantic.BaseModel):

    question_number: int
    issue: PlannedQuestionIssue
    topic: QuestionTopic
    reason: str = ""
    neutral_rewrite: str = ""
    belief_identifiers: List[str] = pydantic.Field(default_factory = list)


    @pydantic.field_validator("issue", mode = "before")
    @classmethod
    def normalise_issue(cls, value):
        """
        Accept the issue label regardless of case, and treat unknown labels as vague.
        """

        return normalise_choice(
            value = value,
            allowed_values = ("none", "leading", "hypothetical", "pitch", "double", "closed", "vague"),
            default_value = "vague"
        )


    @pydantic.field_validator("topic", mode = "before")
    @classmethod
    def normalise_topic(cls, value):
        """
        Accept the topic label regardless of case, and treat unknown labels as other.
        """

        return normalise_choice(
            value = value,
            allowed_values = ("past_behaviour", "current_practice", "spending", "context", "opinion", "future", "other"),
            default_value = "other"
        )



class BeliefQuestionSuggestion(pydantic.BaseModel):

    belief_identifier: str
    question: str



class QuestionReviewReply(pydantic.BaseModel):

    questions: List[PlannedQuestionAssessment]
    belief_questions: List[BeliefQuestionSuggestion] = pydantic.Field(default_factory = list)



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
    issue: InterviewerIssue = "leading"



class InterviewFeedback(pydantic.BaseModel):
    """
    Figures about how one interview was conducted, for the interviewer's own learning.
    """

    interview_identifier: str
    segment: str
    interviewer_word_count: int
    interviewee_word_count: int
    interviewer_share: float
    question_count: int
    leading_count: int
    hypothetical_count: int
    pitch_turn_identifiers: List[str]
    early_pitch_turn_identifier: Optional[str] = None
    long_statement_count: int
    notes: List[str]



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



# Records for the uploaded transcripts.

class ConversationDraft(pydantic.BaseModel):
    """
    One uploaded transcript before the founder has said who is who.

    A transcript in Evidence Ledger's own format is parsed straight away and
    carries its ``interview``. Any other transcript carries its speaker turns,
    and becomes an interview once the founder names the interviewer and the
    customer group.
    """

    file_name: str
    interview: Optional[Interview] = None
    utterances: List[List[str]] = pydantic.Field(default_factory = list)
    speaker_turn_counts: Dict[str, int] = pydantic.Field(default_factory = dict)
    guessed_interviewer: Optional[str] = None
    detected_format: str = ""
    character_count: int = 0



# Records for the question check before the interviews.

class ReviewedQuestion(pydantic.BaseModel):
    """
    One planned interview question with the outcome of the check.
    """

    question_number: int
    question_text: str
    issue: PlannedQuestionIssue
    severity: QuestionSeverity
    topic: QuestionTopic
    reason: str
    neutral_rewrite: str
    belief_identifiers: List[str] = pydantic.Field(default_factory = list)
    detected_by: Literal["language_model", "pattern", "both", "none"] = "none"



class QuestionReview(pydantic.BaseModel):
    """
    The check of a founder's planned interview questions.
    """

    questions: List[ReviewedQuestion]
    topic_counts: Dict[str, int]
    missing_topics: List[str]
    untested_belief_suggestions: List[BeliefQuestionSuggestion]
    tested_belief_identifiers: List[str]
    notes: List[str]
    trace: List[TraceEntry]



# Records for the results by customer group.

class SegmentSummary(pydantic.BaseModel):
    """
    What one customer group said, in figures.
    """

    segment: str
    interview_count: int
    pain_quote_count: int
    behaviour_share: float
    commitment_count: int
    compliment_count: int
    non_problem_count: int



class ThemeSegmentCell(pydantic.BaseModel):
    """
    How many interviewees of one customer group back, or contradict, one theme.
    """

    theme_identifier: str
    segment: str
    backing_interviewee_count: int
    counter_interviewee_count: int
    segment_interviewee_count: int



class InterviewSuggestion(pydantic.BaseModel):
    """
    A suggestion about whom to interview next, with the reason behind it.
    """

    segment: Optional[str] = None
    theme_identifier: Optional[str] = None
    text: str



class SegmentAnalysis(pydantic.BaseModel):
    """
    The evidence broken down by customer group, with suggestions for the next round.
    """

    summaries: List[SegmentSummary]
    cells: List[ThemeSegmentCell]
    suggestions: List[InterviewSuggestion]
    commitment_identifiers: List[str]
    compliment_identifiers: List[str]



# Records for scoring a run against the test cases planted in the sample.

class PlantedCaseScore(pydantic.BaseModel):
    """
    How many of one kind of planted test case a run found, with the misses and extra flags.
    """

    category: str
    label: str
    planted_count: int
    found_count: int
    missed: List[str] = pydantic.Field(default_factory = list)
    extra: List[str] = pydantic.Field(default_factory = list)
    borderline: List[str] = pydantic.Field(default_factory = list)



class PlantedCaseReport(pydantic.BaseModel):
    """
    The score of a run against every planted test case.
    """

    scores: List[PlantedCaseScore]
    planted_count: int
    found_count: int
    extra_count: int



# Records for the founder's decision on the idea (human checkpoint 3).

class DecisionOption(pydantic.BaseModel):
    """
    One possible next step, with the evidence that speaks for and against it.
    """

    kind: IdeaDecisionKind
    title: str
    description: str
    evidence_for: List[str]
    evidence_against: List[str]
    candidate_segments: List[str] = pydantic.Field(default_factory = list)
    candidate_theme_identifiers: List[str] = pydantic.Field(default_factory = list)



class IdeaDecision(pydantic.BaseModel):
    """
    The founder's decision on what to do next, and why.
    """

    kind: IdeaDecisionKind
    title: str
    focus_segment: Optional[str] = None
    focus_theme_identifier: Optional[str] = None
    focus_theme_title: Optional[str] = None
    reason: str
    decided_at: str
