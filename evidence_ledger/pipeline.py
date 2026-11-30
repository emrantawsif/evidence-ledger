"""
The Evidence Ledger pipeline: from scrubbed interviews to themes the founder reviews.

Each language-model step is followed by deterministic checks, and each step
has a fallback, so that one failed call degrades the analysis visibly rather
than stopping it. Every degradation is recorded in ``analysis_notes`` and shown
to the founder.
"""

import datetime
from typing import Callable, Dict, List, Optional, Tuple

from evidence_ledger import assessment
from evidence_ledger import interview_quality
from evidence_ledger import language_model
from evidence_ledger import prompts
from evidence_ledger import quote_verification
from evidence_ledger import schemas


def current_timestamp() -> str:
    """
    Return the current UTC time as an ISO 8601 string with seconds.
    """

    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec = "seconds")



MODEL_TEXT_REPLACEMENTS = {"‐": "-", "‑": "-", " ": " ", " ": " "}
NON_PROBLEM_REASON = "The interviewee says this is not a problem for them."



def normalise_identifier(identifier: str) -> str:
    """
    Normalise an identifier returned by a language model, such as ``[e007]``.
    """

    return identifier.strip().strip("[]").strip().upper()



def normalise_model_text(text: str) -> str:
    """
    Replace typographic characters some models emit, such as non-breaking hyphens, with plain ones.
    """

    for original_character, replacement_character in MODEL_TEXT_REPLACEMENTS.items():
        text = text.replace(original_character, replacement_character)

    return text.strip()



def finish_sentence(text: str) -> str:
    """
    Normalise model text and make sure it ends like a sentence, so that it reads well when followed by more text.
    """

    text = normalise_model_text(text)
    if text and text[-1] not in ".!?…":
        text += "."

    return text



class EvidenceLedgerPipeline:

    def __init__(
            self,
            language_model_client: language_model.LanguageModelClient,
            pipeline_parameters: Optional[dict] = None
    ):
        """
        Initialise the pipeline around a language-model client.

        Parameters
        ----------
        language_model_client : LanguageModelClient
            The client used for every language-model step.
        pipeline_parameters : dict, optional
            Overrides for the default limits, and nested
            ``verification_parameters`` and ``assessment_parameters``.
        """

        self.language_model_client = language_model_client

        self.__initialize_variables()
        self.update_pipeline_parameters(pipeline_parameters)


    def __initialize_variables(self):

        self.pipeline_parameters = {
            "maximum_evidence_items_per_interview": 12,
            "maximum_transcript_characters_per_call": 12_000,
            "minimum_evidence_items_per_part": 3,
            "minimum_theme_count": 3,
            "maximum_theme_count": 8,
            "maximum_ungrouped_share": 0.1,
            "quotes_per_theme_in_belief_check": 3,
            "maximum_next_questions": 10,
            "verification_parameters": {},
            "assessment_parameters": {}
        }
        self.quote_verifier = None
        self.theme_assessor = None


    def update_pipeline_parameters(self, pipeline_parameters: dict):

        if pipeline_parameters:
            self.pipeline_parameters.update(pipeline_parameters)

        self.quote_verifier = quote_verification.QuoteVerifier(verification_parameters = self.pipeline_parameters["verification_parameters"])
        self.theme_assessor = assessment.ThemeAssessor(assessment_parameters = self.pipeline_parameters["assessment_parameters"])


    def analyse_interviews(
            self,
            interviews: List[schemas.Interview],
            progress_callback: Optional[Callable[[str, float], None]] = None
    ) -> schemas.AnalysisResult:
        """
        Run every analysis step that comes before the founder's review.

        Parameters
        ----------
        interviews : list of Interview
            The scrubbed interviews.
        progress_callback : callable, optional
            Called with a message and a fraction between 0 and 1 as the steps run.

        Returns
        -------
        AnalysisResult
            The evidence, themes, leading questions, notes and call trace.

        Raises
        ------
        ValueError
            If no interviews are given.
        ApiKeyError
            If a live call is needed but no valid API key is configured.
        """

        if not interviews:
            raise ValueError("At least one interview is needed for an analysis.")

        report_progress = progress_callback or (lambda message, fraction: None)
        started_at = current_timestamp()
        trace_start = len(self.language_model_client.trace)
        analysis_notes = []
        step_count = len(interviews) + 3

        evidence = []
        for interview_index, interview in enumerate(interviews):
            report_progress(f"Extracting evidence from interview {interview.interview_identifier}", interview_index / step_count)
            evidence.extend(
                self.__extract_interview_evidence(
                    interview = interview,
                    first_number = len(evidence) + 1,
                    analysis_notes = analysis_notes
                )
            )
        self.__reclassify_guesses_as_compliments(evidence = evidence, analysis_notes = analysis_notes)

        report_progress("Checking the interviewer's questions for bias", len(interviews) / step_count)
        leading_questions = self.__find_leading_questions(interviews = interviews, analysis_notes = analysis_notes)
        self.__mark_answers_to_leading_questions(evidence = evidence, leading_questions = leading_questions, interviews = interviews)

        verified_evidence = [evidence_item for evidence_item in evidence if evidence_item.is_verified]
        unverified_count = len(evidence) - len(verified_evidence)
        if unverified_count:
            analysis_notes.append(
                f"{unverified_count} of {len(evidence)} proposed quotes could not be found in the interviewees' own words "
                "and are excluded from the themes."
            )

        # commitments and compliments are about the founder's idea, not about the customers' problems, so they stay out of the themes
        problem_evidence = [evidence_item for evidence_item in verified_evidence if evidence_item.kind in schemas.PROBLEM_KINDS]

        report_progress("Grouping the verified evidence into themes", (len(interviews) + 1) / step_count)
        themes, ungrouped_evidence_identifiers = self.__group_evidence(verified_evidence = problem_evidence, analysis_notes = analysis_notes)

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in evidence}
        self.__separate_non_problems(themes = themes, evidence_by_identifier = evidence_by_identifier, analysis_notes = analysis_notes)

        report_progress("Looking for counter-evidence", (len(interviews) + 2) / step_count)
        self.__attach_counter_evidence(themes = themes, verified_evidence = problem_evidence, analysis_notes = analysis_notes)

        total_interviewee_count = len({interview.interviewee_label for interview in interviews})
        total_segment_count = len({interview.segment for interview in interviews})
        for theme in themes:
            theme.assessment = self.theme_assessor.assess_theme(
                theme = theme,
                evidence_by_identifier = evidence_by_identifier,
                total_interviewee_count = total_interviewee_count,
                total_segment_count = total_segment_count
            )

        # the strongest, broadest themes come first and are numbered accordingly
        themes.sort(key = lambda theme: (assessment.STRENGTH_ORDER[theme.assessment.strength], -theme.assessment.interviewee_count))
        for theme_index, theme in enumerate(themes):
            theme.theme_identifier = f"THEME-{theme_index + 1}"

        report_progress("Analysis complete", 1.0)

        return schemas.AnalysisResult(
            interviews = interviews,
            evidence = evidence,
            themes = themes,
            ungrouped_evidence_identifiers = ungrouped_evidence_identifiers,
            leading_questions = leading_questions,
            analysis_notes = analysis_notes,
            trace = list(self.language_model_client.trace[trace_start:]),
            started_at = started_at,
            finished_at = current_timestamp()
        )


    def build_reviewed_themes(
            self,
            analysis_result: schemas.AnalysisResult,
            decisions: Optional[Dict[str, schemas.FounderDecision]] = None
    ) -> List[schemas.ReviewedTheme]:
        """
        Apply the founder's decisions to the themes, including edits and merges.

        A merged theme hands its evidence and counter-evidence to its target,
        and the target is assessed again, because a merge changes how broad the
        evidence is.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis the founder reviewed.
        decisions : dict of str to FounderDecision, optional
            The decisions keyed by theme identifier. Themes without a decision
            stay undecided.

        Returns
        -------
        list of ReviewedTheme
            Every theme with its decision, in the analysis order.
        """

        decisions = decisions or {}
        reviewed_themes = {
            theme.theme_identifier: schemas.ReviewedTheme(
                theme = theme.model_copy(deep = True),
                decision = decisions.get(theme.theme_identifier)
            )
            for theme in analysis_result.themes
        }

        for theme_identifier, reviewed_theme in reviewed_themes.items():
            decision = reviewed_theme.decision
            if decision is None or decision.decision != "merge":
                continue

            target_theme = reviewed_themes.get(decision.merge_target_identifier or "")
            if target_theme is None or target_theme is reviewed_theme:
                # a merge without a valid target is treated as undecided rather than lost
                reviewed_theme.decision = None
                continue

            for identifier in reviewed_theme.theme.evidence_identifiers:
                if identifier not in target_theme.theme.evidence_identifiers:
                    target_theme.theme.evidence_identifiers.append(identifier)

            known_counter_identifiers = {counter_link.evidence_identifier for counter_link in target_theme.theme.counter_evidence}
            for counter_link in reviewed_theme.theme.counter_evidence:
                is_new_counter = counter_link.evidence_identifier not in known_counter_identifiers
                is_outside_target = counter_link.evidence_identifier not in target_theme.theme.evidence_identifiers
                if is_new_counter and is_outside_target:
                    target_theme.theme.counter_evidence.append(counter_link)

            target_theme.merged_theme_identifiers.append(theme_identifier)

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        total_interviewee_count = len({interview.interviewee_label for interview in analysis_result.interviews})
        total_segment_count = len({interview.segment for interview in analysis_result.interviews})

        for reviewed_theme in reviewed_themes.values():
            if reviewed_theme.decision is not None and reviewed_theme.decision.edited_title:
                reviewed_theme.theme.title = reviewed_theme.decision.edited_title.strip()

            # evidence that now sits inside the theme can no longer count against it
            reviewed_theme.theme.counter_evidence = [
                counter_link
                for counter_link in reviewed_theme.theme.counter_evidence
                if counter_link.evidence_identifier not in reviewed_theme.theme.evidence_identifiers
            ]

            if reviewed_theme.merged_theme_identifiers:
                reviewed_theme.theme.assessment = self.theme_assessor.assess_theme(
                    theme = reviewed_theme.theme,
                    evidence_by_identifier = evidence_by_identifier,
                    total_interviewee_count = total_interviewee_count,
                    total_segment_count = total_segment_count
                )

        return list(reviewed_themes.values())


    def check_beliefs(
            self,
            beliefs: List[schemas.Belief],
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: Optional[List[schemas.ReviewedTheme]] = None
    ) -> List[schemas.BeliefCheck]:
        """
        Compare the founder's recorded beliefs with the themes.

        The language model only maps beliefs to themes. The verdict is decided
        by a rule on the strength of the supporting and contradicting themes.

        Parameters
        ----------
        beliefs : list of Belief
            The beliefs recorded at the first checkpoint.
        analysis_result : AnalysisResult
            The analysis.
        reviewed_themes : list of ReviewedTheme, optional
            The themes after the founder's review. Rejected and merged themes
            are left out. If omitted, every theme is used.

        Returns
        -------
        list of BeliefCheck
            One check per belief, in the order the beliefs were given.
        """

        if not beliefs:
            return []

        if reviewed_themes is None:
            candidate_themes = list(analysis_result.themes)
        else:
            candidate_themes = [reviewed_theme.theme for reviewed_theme in reviewed_themes if reviewed_theme.is_active]

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        theme_by_identifier = {theme.theme_identifier: theme for theme in candidate_themes}

        mapping_by_belief = {}
        failure_description = ""
        if candidate_themes:
            try:
                belief_reply = self.language_model_client.complete_json(
                    step_name = "belief_check",
                    reply_model = schemas.BeliefMappingReply,
                    **prompts.build_belief_mapping_prompts(
                        beliefs = beliefs,
                        themes = candidate_themes,
                        evidence_by_identifier = evidence_by_identifier,
                        quotes_per_theme = self.pipeline_parameters["quotes_per_theme_in_belief_check"]
                    )
                )
                mapping_by_belief = {normalise_identifier(belief_mapping.belief_identifier): belief_mapping for belief_mapping in belief_reply.beliefs}
            except language_model.ApiKeyError:
                raise
            except language_model.LanguageModelError as error:
                failure_description = f" The comparison step failed ({error})."

        belief_checks = []
        for belief in beliefs:
            belief_mapping = mapping_by_belief.get(normalise_identifier(belief.belief_identifier))

            if belief_mapping is None:
                belief_checks.append(
                    schemas.BeliefCheck(
                        belief_identifier = belief.belief_identifier,
                        belief_text = belief.text,
                        recorded_at = belief.recorded_at,
                        supporting_theme_identifiers = [],
                        contradicting_theme_identifiers = [],
                        supporting_interviewee_count = 0,
                        contradicting_interviewee_count = 0,
                        verdict = "unclear",
                        explanation = "This belief could not be compared with the themes." + failure_description
                    )
                )
                continue

            supporting_identifiers = [normalise_identifier(identifier) for identifier in belief_mapping.supporting_theme_identifiers]
            contradicting_identifiers = [normalise_identifier(identifier) for identifier in belief_mapping.contradicting_theme_identifiers]

            # a theme named on both sides is ambiguous, so it counts on neither
            ambiguous_identifiers = set(supporting_identifiers) & set(contradicting_identifiers)
            supporting_themes = self.__select_themes(identifiers = supporting_identifiers, theme_by_identifier = theme_by_identifier, excluded_identifiers = ambiguous_identifiers)
            contradicting_themes = self.__select_themes(identifiers = contradicting_identifiers, theme_by_identifier = theme_by_identifier, excluded_identifiers = ambiguous_identifiers)

            belief_checks.append(
                schemas.BeliefCheck(
                    belief_identifier = belief.belief_identifier,
                    belief_text = belief.text,
                    recorded_at = belief.recorded_at,
                    supporting_theme_identifiers = [theme.theme_identifier for theme in supporting_themes],
                    contradicting_theme_identifiers = [theme.theme_identifier for theme in contradicting_themes],
                    supporting_interviewee_count = self.__count_interviewees(themes = supporting_themes, evidence_by_identifier = evidence_by_identifier),
                    contradicting_interviewee_count = self.__count_interviewees(themes = contradicting_themes, evidence_by_identifier = evidence_by_identifier),
                    verdict = self.__decide_belief_verdict(supporting_themes = supporting_themes, contradicting_themes = contradicting_themes),
                    explanation = finish_sentence(belief_mapping.explanation)
                )
            )

        return belief_checks


    def suggest_next_questions(
            self,
            reviewed_themes: List[schemas.ReviewedTheme],
            belief_checks: List[schemas.BeliefCheck]
    ) -> Tuple[List[schemas.SuggestedQuestion], List[str]]:
        """
        Suggest neutral questions for the next interview round.

        Questions are requested for themes the founder marked as needing more
        evidence and for beliefs the evidence does not settle. Every suggestion
        is screened with the same rules used on the founder's own questions.

        Parameters
        ----------
        reviewed_themes : list of ReviewedTheme
            The themes after the founder's review.
        belief_checks : list of BeliefCheck
            The belief checks.

        Returns
        -------
        tuple of (list of SuggestedQuestion, list of str)
            The neutral suggestions, and notes about anything left out.
        """

        target_lines = [
            f"{reviewed_theme.theme.theme_identifier}: {reviewed_theme.theme.title}. {reviewed_theme.theme.description} (the founder wants more evidence)"
            for reviewed_theme in reviewed_themes
            if reviewed_theme.decision is not None and reviewed_theme.decision.decision == "needs_more_evidence"
        ]
        target_lines += [
            f"{belief_check.belief_identifier}: {belief_check.belief_text} (the evidence so far: {belief_check.verdict.replace('_', ' ')})"
            for belief_check in belief_checks
            if belief_check.verdict != "supported"
        ]

        if not target_lines:
            return [], []

        try:
            questions_reply = self.language_model_client.complete_json(
                step_name = "next_questions",
                reply_model = schemas.NextQuestionsReply,
                **prompts.build_next_questions_prompts(target_lines = target_lines)
            )
        except language_model.ApiKeyError:
            raise
        except language_model.LanguageModelError as error:
            return [], [f"No questions could be suggested for the next round ({error})."]

        suggestions = []
        rejected_count = 0
        for suggested_question in questions_reply.questions[:self.pipeline_parameters["maximum_next_questions"]]:
            if interview_quality.find_leading_question_reason(question_text = suggested_question.question) is not None:
                rejected_count += 1
                continue
            suggestions.append(
                schemas.SuggestedQuestion(
                    target_identifier = normalise_identifier(suggested_question.target_identifier),
                    question = normalise_model_text(suggested_question.question)
                )
            )

        notes = []
        if rejected_count:
            notes.append(f"{rejected_count} suggested question{'s were' if rejected_count != 1 else ' was'} dropped for being leading or hypothetical.")

        return suggestions, notes


    def __extract_interview_evidence(
            self,
            interview: schemas.Interview,
            first_number: int,
            analysis_notes: List[str]
    ) -> List[schemas.EvidenceItem]:

        maximum_items = self.pipeline_parameters["maximum_evidence_items_per_interview"]
        turn_parts = self.__split_long_interview(interview = interview)
        total_characters = sum(len(turn.text) for turn in interview.turns) or 1

        extracted_items = []
        failed_part_count = 0
        last_error = None
        for part_index, part_turns in enumerate(turn_parts):
            is_split = len(turn_parts) > 1
            part_characters = sum(len(turn.text) for turn in part_turns)

            # each part of a long interview gets a share of the item limit in proportion to its length
            part_maximum_items = maximum_items if not is_split else max(
                self.pipeline_parameters["minimum_evidence_items_per_part"],
                round(maximum_items * part_characters / total_characters)
            )

            try:
                extraction_reply = self.language_model_client.complete_json(
                    step_name = f"extraction:{interview.interview_identifier}" + (f":part{part_index + 1}" if is_split else ""),
                    reply_model = schemas.ExtractionReply,
                    **prompts.build_extraction_prompts(
                        interview = interview,
                        maximum_items = part_maximum_items,
                        turns = part_turns if is_split else None,
                        part_description = f"part {part_index + 1} of {len(turn_parts)}" if is_split else ""
                    )
                )
            except language_model.ApiKeyError:
                raise
            except language_model.LanguageModelError as error:
                failed_part_count += 1
                last_error = error
                continue

            extracted_items.extend(extraction_reply.items[:part_maximum_items])

        if failed_part_count == len(turn_parts):
            analysis_notes.append(f"Interview {interview.interview_identifier} was left out because no evidence could be extracted ({last_error}).")
            return []
        if failed_part_count:
            analysis_notes.append(
                f"Interview {interview.interview_identifier} was read in {len(turn_parts)} parts because it is long, "
                f"and {failed_part_count} part{'s' if failed_part_count != 1 else ''} could not be read ({last_error})."
            )
        elif len(turn_parts) > 1:
            analysis_notes.append(
                f"Interview {interview.interview_identifier} was read in {len(turn_parts)} parts, "
                "so that each request fits the free tier's limits."
            )

        evidence_items = []
        for extracted_evidence in extracted_items:
            verification_status, matched_turn_identifier = self.quote_verifier.verify_quote(
                quote = extracted_evidence.quote,
                interview = interview,
                cited_turn_identifier = extracted_evidence.turn_identifier
            )
            evidence_items.append(
                schemas.EvidenceItem(
                    evidence_identifier = f"E{first_number + len(evidence_items):03d}",
                    interview_identifier = interview.interview_identifier,
                    interviewee_label = interview.interviewee_label,
                    segment = interview.segment,
                    kind = extracted_evidence.kind,
                    signal = extracted_evidence.signal,
                    summary = normalise_model_text(extracted_evidence.summary),
                    quote = normalise_model_text(extracted_evidence.quote),
                    turn_identifier = matched_turn_identifier or extracted_evidence.turn_identifier,
                    verification_status = verification_status
                )
            )

        return evidence_items


    def __reclassify_guesses_as_compliments(
            self,
            evidence: List[schemas.EvidenceItem],
            analysis_notes: List[str]
    ):

        # money actually spent and commitments actually made are behaviour by definition; labelled as opinions, they are guesses or promises
        reclassified_count = 0
        for evidence_item in evidence:
            if evidence_item.kind in ("spending", "commitment") and evidence_item.signal == "opinion":
                evidence_item.kind = "compliment"
                reclassified_count += 1

        if reclassified_count == 1:
            analysis_notes.append("1 statement about paying or helping was a guess or a promise rather than something that happened, so it counts as a compliment.")
        elif reclassified_count > 1:
            analysis_notes.append(
                f"{reclassified_count} statements about paying or helping were guesses or promises rather than something that happened, "
                "so they count as compliments."
            )


    def __split_long_interview(self, interview: schemas.Interview) -> List[List[schemas.InterviewTurn]]:

        maximum_characters = self.pipeline_parameters["maximum_transcript_characters_per_call"]
        if sum(len(turn.text) for turn in interview.turns) <= maximum_characters:
            return [list(interview.turns)]

        # parts end at turn boundaries, so that no quote is cut in two
        turn_parts = []
        current_part = []
        current_characters = 0
        for turn in interview.turns:
            if current_part and current_characters + len(turn.text) > maximum_characters:
                turn_parts.append(current_part)
                current_part = []
                current_characters = 0
            current_part.append(turn)
            current_characters += len(turn.text)

        if current_part:
            turn_parts.append(current_part)

        return turn_parts


    def __find_leading_questions(
            self,
            interviews: List[schemas.Interview],
            analysis_notes: List[str]
    ) -> List[schemas.LeadingQuestion]:

        interviewer_turns = {
            normalise_identifier(f"{interview.interview_identifier}-{turn.turn_identifier}"): (interview, turn)
            for interview in interviews
            for turn in interview.turns
            if turn.speaker_role == "interviewer"
        }

        flags = []
        try:
            question_reply = self.language_model_client.complete_json(
                step_name = "leading_questions",
                reply_model = schemas.LeadingQuestionReply,
                **prompts.build_leading_question_prompts(interviews = interviews)
            )
            flags = [(question_flag, "language_model") for question_flag in question_reply.leading_questions]
        except language_model.ApiKeyError:
            raise
        except language_model.LanguageModelError:
            analysis_notes.append("The language-model review of the interviewer's questions failed, so only the rule-based checks were used.")

        # the rule-based checks always run as well, so that obvious cases are never missed
        for question_identifier, (interview, turn) in interviewer_turns.items():
            pattern_issue = interview_quality.find_question_issue(question_text = turn.text)
            if pattern_issue is not None:
                issue, pattern_reason = pattern_issue
                flags.append(
                    (
                        schemas.LeadingQuestionFlag(
                            question_identifier = question_identifier,
                            reason = pattern_reason,
                            neutral_rewrite = interview_quality.GENERIC_NEUTRAL_REWRITE,
                            issue = issue
                        ),
                        "pattern"
                    )
                )

        leading_questions = []
        seen_identifiers = set()
        for question_flag, detected_by in flags:
            question_identifier = normalise_identifier(question_flag.question_identifier)
            if question_identifier not in interviewer_turns or question_identifier in seen_identifiers:
                continue

            seen_identifiers.add(question_identifier)
            interview, turn = interviewer_turns[question_identifier]
            leading_questions.append(
                schemas.LeadingQuestion(
                    question_identifier = question_identifier,
                    interview_identifier = interview.interview_identifier,
                    turn_identifier = turn.turn_identifier,
                    question_text = turn.text,
                    reason = finish_sentence(question_flag.reason),
                    neutral_rewrite = normalise_model_text(question_flag.neutral_rewrite),
                    detected_by = detected_by,
                    issue = question_flag.issue
                )
            )

        leading_questions.sort(key = lambda leading_question: leading_question.question_identifier)
        return leading_questions


    def __mark_answers_to_leading_questions(
            self,
            evidence: List[schemas.EvidenceItem],
            leading_questions: List[schemas.LeadingQuestion],
            interviews: List[schemas.Interview]
    ):

        flagged_turns = {(leading_question.interview_identifier, leading_question.turn_identifier) for leading_question in leading_questions}

        answer_turns = set()
        for interview in interviews:
            for turn_index, turn in enumerate(interview.turns):
                if (interview.interview_identifier, turn.turn_identifier) not in flagged_turns:
                    continue

                # the answer is every interviewee turn up to the next question
                for following_turn in interview.turns[turn_index + 1:]:
                    if following_turn.speaker_role != "interviewee":
                        break
                    answer_turns.add((interview.interview_identifier, following_turn.turn_identifier))

        for evidence_item in evidence:
            if (evidence_item.interview_identifier, evidence_item.turn_identifier) in answer_turns:
                evidence_item.is_answer_to_leading_question = True


    def __group_evidence(
            self,
            verified_evidence: List[schemas.EvidenceItem],
            analysis_notes: List[str]
    ) -> Tuple[List[schemas.Theme], List[str]]:

        if not verified_evidence:
            analysis_notes.append("No verified evidence was available, so no themes could be formed.")
            return [], []

        try:
            grouping_reply = self.language_model_client.complete_json(
                step_name = "grouping",
                reply_model = schemas.GroupingReply,
                **prompts.build_grouping_prompts(
                    evidence_items = verified_evidence,
                    minimum_themes = self.pipeline_parameters["minimum_theme_count"],
                    maximum_themes = self.pipeline_parameters["maximum_theme_count"]
                )
            )
            proposed_themes = grouping_reply.themes
        except language_model.ApiKeyError:
            raise
        except language_model.LanguageModelError:
            analysis_notes.append("The theme step failed, so the evidence was grouped by kind (pain, workaround, need, spending, not a problem) instead.")
            proposed_themes = self.__group_by_kind(verified_evidence = verified_evidence)

        themes, ungrouped_identifiers = self.__validate_grouping(proposed_themes = proposed_themes, verified_evidence = verified_evidence, analysis_notes = analysis_notes)

        # weaker models sometimes leave many items out; one repair call places them before the founder sees the themes
        is_repair_needed = len(ungrouped_identifiers) > self.pipeline_parameters["maximum_ungrouped_share"] * len(verified_evidence)
        if themes and is_repair_needed:
            themes, ungrouped_identifiers = self.__regroup_left_out_evidence(
                themes = themes,
                left_out_identifiers = ungrouped_identifiers,
                verified_evidence = verified_evidence,
                analysis_notes = analysis_notes
            )

        if ungrouped_identifiers:
            analysis_notes.append(f"{len(ungrouped_identifiers)} verified items are in no theme; they are listed separately.")

        return themes, ungrouped_identifiers


    def __regroup_left_out_evidence(
            self,
            themes: List[schemas.Theme],
            left_out_identifiers: List[str],
            verified_evidence: List[schemas.EvidenceItem],
            analysis_notes: List[str]
    ) -> Tuple[List[schemas.Theme], List[str]]:

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in verified_evidence}

        try:
            regrouping_reply = self.language_model_client.complete_json(
                step_name = "regrouping",
                reply_model = schemas.RegroupingReply,
                **prompts.build_regrouping_prompts(
                    themes = themes,
                    left_out_items = [evidence_by_identifier[identifier] for identifier in left_out_identifiers]
                )
            )
        except language_model.LanguageModelError:
            # the repair is optional, including when no API key is set: the items then stay visible as ungrouped
            analysis_notes.append(f"The grouping step left {len(left_out_identifiers)} items out, and the repair step could not run.")
            return themes, left_out_identifiers

        theme_by_identifier = {theme.theme_identifier: theme for theme in themes}
        remaining_identifiers = set(left_out_identifiers)
        placed_count = 0

        for theme_assignment in regrouping_reply.assignments:
            identifier = normalise_identifier(theme_assignment.evidence_identifier)
            theme = theme_by_identifier.get(normalise_identifier(theme_assignment.theme_identifier))
            if theme is None or identifier not in remaining_identifiers:
                continue
            theme.evidence_identifiers.append(identifier)
            remaining_identifiers.discard(identifier)
            placed_count += 1

        for proposed_theme in regrouping_reply.new_themes:
            if len(themes) >= self.pipeline_parameters["maximum_theme_count"]:
                break
            valid_identifiers = [
                identifier
                for identifier in dict.fromkeys(normalise_identifier(raw_identifier) for raw_identifier in proposed_theme.evidence_identifiers)
                if identifier in remaining_identifiers
            ]
            if not valid_identifiers:
                continue
            remaining_identifiers.difference_update(valid_identifiers)
            placed_count += len(valid_identifiers)
            themes.append(
                schemas.Theme(
                    theme_identifier = f"THEME-{len(themes) + 1}",
                    title = normalise_model_text(proposed_theme.title) or "Untitled theme",
                    description = normalise_model_text(proposed_theme.description),
                    evidence_identifiers = valid_identifiers
                )
            )

        analysis_notes.append(f"The grouping step left {len(left_out_identifiers)} items out; a repair step placed {placed_count} of them.")
        return themes, [identifier for identifier in left_out_identifiers if identifier in remaining_identifiers]


    def __separate_non_problems(
            self,
            themes: List[schemas.Theme],
            evidence_by_identifier: Dict[str, schemas.EvidenceItem],
            analysis_notes: List[str]
    ):

        for theme in themes:
            non_problem_identifiers = [
                identifier
                for identifier in theme.evidence_identifiers
                if evidence_by_identifier[identifier].kind == "non_problem"
            ]

            # a theme made only of "not a problem" statements is a finding of its own and stays intact
            if not non_problem_identifiers or len(non_problem_identifiers) == len(theme.evidence_identifiers):
                continue

            theme.evidence_identifiers = [identifier for identifier in theme.evidence_identifiers if identifier not in non_problem_identifiers]
            theme.counter_evidence.extend(
                schemas.CounterEvidenceLink(evidence_identifier = identifier, reason = NON_PROBLEM_REASON)
                for identifier in non_problem_identifiers
            )
            analysis_notes.append(
                f"Moved {len(non_problem_identifiers)} \"not a problem for me\" statement{'s' if len(non_problem_identifiers) != 1 else ''} "
                f"out of the theme \"{theme.title}\" and into its counter-evidence."
            )


    def __group_by_kind(self, verified_evidence: List[schemas.EvidenceItem]) -> List[schemas.ProposedTheme]:

        kind_titles = {
            "pain": "Problems interviewees described",
            "workaround": "What interviewees do today",
            "need": "What interviewees want",
            "spending": "What interviewees already spend",
            "non_problem": "Problems that do not affect some interviewees"
        }

        proposed_themes = []
        for kind, title in kind_titles.items():
            identifiers = [evidence_item.evidence_identifier for evidence_item in verified_evidence if evidence_item.kind == kind]
            if identifiers:
                proposed_themes.append(
                    schemas.ProposedTheme(
                        title = title,
                        description = "Grouped by kind of evidence because the theme step was unavailable.",
                        evidence_identifiers = identifiers
                    )
                )

        return proposed_themes


    def __validate_grouping(
            self,
            proposed_themes: List[schemas.ProposedTheme],
            verified_evidence: List[schemas.EvidenceItem],
            analysis_notes: List[str]
    ) -> Tuple[List[schemas.Theme], List[str]]:

        verified_identifiers = [evidence_item.evidence_identifier for evidence_item in verified_evidence]
        verified_identifier_set = set(verified_identifiers)
        maximum_theme_count = self.pipeline_parameters["maximum_theme_count"]

        assigned_identifiers = set()
        themes = []
        for proposed_theme in proposed_themes:
            title = normalise_model_text(proposed_theme.title) or "Untitled theme"
            valid_identifiers = []

            for raw_identifier in proposed_theme.evidence_identifiers:
                identifier = normalise_identifier(raw_identifier)
                if identifier not in verified_identifier_set:
                    analysis_notes.append(f"Ignored the unknown evidence identifier {identifier} in the theme \"{title}\".")
                    continue
                if identifier in assigned_identifiers:
                    analysis_notes.append(f"{identifier} was placed in more than one theme and was kept in the first one.")
                    continue
                if identifier not in valid_identifiers:
                    valid_identifiers.append(identifier)

            if not valid_identifiers:
                analysis_notes.append(f"Dropped the theme \"{title}\" because none of its evidence identifiers were valid.")
                continue

            if len(themes) >= maximum_theme_count:
                analysis_notes.append(f"Dropped the theme \"{title}\" because the limit is {maximum_theme_count} themes; its evidence is listed as ungrouped.")
                continue

            assigned_identifiers.update(valid_identifiers)
            themes.append(
                schemas.Theme(
                    theme_identifier = f"THEME-{len(themes) + 1}",
                    title = title,
                    description = normalise_model_text(proposed_theme.description),
                    evidence_identifiers = valid_identifiers
                )
            )

        ungrouped_identifiers = [identifier for identifier in verified_identifiers if identifier not in assigned_identifiers]
        return themes, ungrouped_identifiers


    def __attach_counter_evidence(
            self,
            themes: List[schemas.Theme],
            verified_evidence: List[schemas.EvidenceItem],
            analysis_notes: List[str]
    ):

        if not themes:
            return

        try:
            counter_reply = self.language_model_client.complete_json(
                step_name = "counter_evidence",
                reply_model = schemas.CounterEvidenceReply,
                **prompts.build_counter_evidence_prompts(themes = themes, evidence_items = verified_evidence)
            )
        except language_model.ApiKeyError:
            raise
        except language_model.LanguageModelError:
            analysis_notes.append(
                "The counter-evidence search failed, so no counter-evidence is shown. "
                "Treat every theme as unchallenged rather than confirmed."
            )
            return

        theme_by_identifier = {theme.theme_identifier: theme for theme in themes}
        verified_identifier_set = {evidence_item.evidence_identifier for evidence_item in verified_evidence}

        for theme_counter_evidence in counter_reply.themes:
            theme = theme_by_identifier.get(normalise_identifier(theme_counter_evidence.theme_identifier))
            if theme is None:
                continue

            own_identifiers = set(theme.evidence_identifiers)
            linked_identifiers = {counter_link.evidence_identifier for counter_link in theme.counter_evidence}

            for counter_link in theme_counter_evidence.counter_evidence:
                identifier = normalise_identifier(counter_link.evidence_identifier)
                is_usable = identifier in verified_identifier_set and identifier not in own_identifiers and identifier not in linked_identifiers
                if not is_usable:
                    continue

                linked_identifiers.add(identifier)
                theme.counter_evidence.append(schemas.CounterEvidenceLink(evidence_identifier = identifier, reason = finish_sentence(counter_link.reason)))


    def __select_themes(
            self,
            identifiers: List[str],
            theme_by_identifier: Dict[str, schemas.Theme],
            excluded_identifiers: set
    ) -> List[schemas.Theme]:

        selected_themes = []
        for identifier in identifiers:
            theme = theme_by_identifier.get(identifier)
            if theme is not None and identifier not in excluded_identifiers and theme not in selected_themes:
                selected_themes.append(theme)

        return selected_themes


    def __count_interviewees(
            self,
            themes: List[schemas.Theme],
            evidence_by_identifier: Dict[str, schemas.EvidenceItem]
    ) -> int:

        interviewee_labels = {
            evidence_by_identifier[identifier].interviewee_label
            for theme in themes
            for identifier in theme.evidence_identifiers
            if identifier in evidence_by_identifier
        }

        return len(interviewee_labels)


    def __decide_belief_verdict(
            self,
            supporting_themes: List[schemas.Theme],
            contradicting_themes: List[schemas.Theme]
    ) -> schemas.BeliefVerdict:

        if not supporting_themes and not contradicting_themes:
            return "no_evidence"

        # weak themes are shown to the founder but cannot settle a belief on their own
        has_solid_support = any(theme.assessment is not None and theme.assessment.strength != "weak" for theme in supporting_themes)
        has_solid_contradiction = any(theme.assessment is not None and theme.assessment.strength != "weak" for theme in contradicting_themes)

        if has_solid_support and has_solid_contradiction:
            return "mixed"
        if has_solid_support:
            return "supported"
        if has_solid_contradiction:
            return "contradicted"

        return "unclear"
