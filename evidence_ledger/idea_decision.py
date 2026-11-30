"""
The founder's decision on the idea itself (human checkpoint 3).

After deciding on every theme and seeing the beliefs compared with the
evidence, the founder decides what to do next. The agent does not recommend an
option. For each possible next step it lists the evidence that speaks for it
and the evidence that speaks against it, all counted from the verified
evidence, the founder's theme decisions and the belief checks, so that the
founder weighs the same facts for every option and writes down why they chose.
"""

from typing import Dict, List, Optional

from evidence_ledger import schemas


OPTION_TEXTS = {
    "continue": (
        "Continue with the current idea",
        "Keep the problem and the customers you started with, and move on to testing a solution."
    ),
    "narrow_segment": (
        "Focus on one customer group",
        "Keep the problem, but concentrate on the group where the evidence is strongest."
    ),
    "change_problem": (
        "Change the problem you focus on",
        "Make a different finding from the interviews the core of the idea."
    ),
    "more_interviews": (
        "Run another round of interviews first",
        "Collect more evidence on the open questions before deciding."
    ),
    "stop": (
        "Stop pursuing this idea",
        "Drop the idea and take what you learned elsewhere."
    )
}



class DecisionOptionBuilder:

    def __init__(self, decision_parameters: Optional[dict] = None):
        """
        Initialise the builder with its default thresholds and any overrides.

        Parameters
        ----------
        decision_parameters : dict, optional
            Overrides for the thresholds behind the evidence lines.
        """

        self.__initialize_variables()
        self.update_decision_parameters(decision_parameters)


    def __initialize_variables(self):

        self.decision_parameters = {
            "minimum_interviews_for_focus": 2,
            "maximum_candidates": 3
        }


    def update_decision_parameters(self, decision_parameters: dict):

        if decision_parameters:
            self.decision_parameters.update(decision_parameters)


    def build_options(
            self,
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: List[schemas.ReviewedTheme],
            belief_checks: List[schemas.BeliefCheck],
            segment_analysis: schemas.SegmentAnalysis
    ) -> List[schemas.DecisionOption]:
        """
        List the possible next steps with the evidence for and against each.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis.
        reviewed_themes : list of ReviewedTheme
            The themes with the founder's decisions applied.
        belief_checks : list of BeliefCheck
            The comparison of each belief with the evidence.
        segment_analysis : SegmentAnalysis
            The evidence broken down by customer group.

        Returns
        -------
        list of DecisionOption
            The five options, always in the same order, so that the order
            itself does not suggest an answer.
        """

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        accepted_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) == "accept"]
        solid_accepted_themes = [
            reviewed_theme
            for reviewed_theme in accepted_themes
            if reviewed_theme.theme.assessment is not None and reviewed_theme.theme.assessment.strength != "weak"
        ]
        open_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) == "needs_more_evidence"]

        commitment_labels = {evidence_by_identifier[identifier].interviewee_label for identifier in segment_analysis.commitment_identifiers if identifier in evidence_by_identifier}
        compliment_count = len(segment_analysis.compliment_identifiers)
        non_problem_labels = {
            evidence_item.interviewee_label
            for evidence_item in analysis_result.evidence
            if evidence_item.is_verified and evidence_item.kind == "non_problem"
        }

        checks_by_verdict: Dict[str, List[schemas.BeliefCheck]] = {}
        for belief_check in belief_checks:
            checks_by_verdict.setdefault(belief_check.verdict, []).append(belief_check)

        facts = {
            "accepted_themes": accepted_themes,
            "solid_accepted_themes": solid_accepted_themes,
            "open_themes": open_themes,
            "commitment_labels": commitment_labels,
            "compliment_count": compliment_count,
            "non_problem_labels": non_problem_labels,
            "checks_by_verdict": checks_by_verdict,
            "belief_checks": belief_checks
        }

        return [
            self.__build_continue_option(facts = facts),
            self.__build_narrow_option(facts = facts, segment_analysis = segment_analysis, analysis_result = analysis_result),
            self.__build_change_option(facts = facts, analysis_result = analysis_result),
            self.__build_more_interviews_option(facts = facts, segment_analysis = segment_analysis),
            self.__build_stop_option(facts = facts)
        ]


    def __build_continue_option(self, facts: dict) -> schemas.DecisionOption:

        evidence_for = [
            f"{belief_check.belief_identifier} is supported: \"{belief_check.belief_text}\""
            for belief_check in facts["checks_by_verdict"].get("supported", [])
        ]
        if facts["solid_accepted_themes"]:
            evidence_for.append(f"You accepted {self.__count_text(len(facts['solid_accepted_themes']), 'theme')} with strong or moderate evidence.")
        if facts["commitment_labels"]:
            evidence_for.append(f"{self.__count_text(len(facts['commitment_labels']), 'interviewee')} made a real commitment, such as a follow-up, an introduction or a document.")

        evidence_against = [
            f"{belief_check.belief_identifier} is contradicted: \"{belief_check.belief_text}\""
            for belief_check in facts["checks_by_verdict"].get("contradicted", [])
        ]
        evidence_against += [
            f"{belief_check.belief_identifier} has evidence on both sides: \"{belief_check.belief_text}\""
            for belief_check in facts["checks_by_verdict"].get("mixed", [])
        ]
        if facts["non_problem_labels"]:
            evidence_against.append(f"{self.__count_text(len(facts['non_problem_labels']), 'interviewee')} said a problem you asked about does not affect them much.")
        if not facts["commitment_labels"]:
            evidence_against.append("Nobody has committed time, an introduction or money yet.")
        if facts["compliment_count"]:
            evidence_against.append(
                f"{self.__count_text(facts['compliment_count'], 'compliment')} or promise{'s' if facts['compliment_count'] != 1 else ''} about the future. "
                "These do not show that people will buy."
            )

        return self.__build_option(kind = "continue", evidence_for = evidence_for, evidence_against = evidence_against)


    def __build_narrow_option(
            self,
            facts: dict,
            segment_analysis: schemas.SegmentAnalysis,
            analysis_result: schemas.AnalysisResult
    ) -> schemas.DecisionOption:

        accepted_identifiers = {reviewed_theme.theme.theme_identifier for reviewed_theme in facts["accepted_themes"]}
        summary_by_segment = {summary.segment: summary for summary in segment_analysis.summaries}

        # a group scores by how many of its interviewees back accepted themes, plus its commitments
        segment_scores = {}
        backed_theme_counts = {}
        for cell in segment_analysis.cells:
            if cell.theme_identifier not in accepted_identifiers or not cell.segment_interviewee_count:
                continue
            segment_scores[cell.segment] = segment_scores.get(cell.segment, 0.0) + cell.backing_interviewee_count / cell.segment_interviewee_count
            backed_theme_counts[cell.segment] = backed_theme_counts.get(cell.segment, 0) + (1 if cell.backing_interviewee_count else 0)

        for segment, summary in summary_by_segment.items():
            segment_scores[segment] = segment_scores.get(segment, 0.0) + summary.commitment_count

        eligible_segments = [
            segment
            for segment in sorted(segment_scores, key = lambda segment: -segment_scores[segment])
            if summary_by_segment[segment].interview_count >= self.decision_parameters["minimum_interviews_for_focus"] and segment_scores[segment] > 0
        ]
        candidate_segments = eligible_segments[:self.decision_parameters["maximum_candidates"]]

        evidence_for = []
        evidence_against = []
        for segment in candidate_segments:
            summary = summary_by_segment[segment]
            evidence_for.append(
                f"{segment} ({self.__count_text(summary.interview_count, 'interview')}): back {backed_theme_counts.get(segment, 0)} of "
                f"{len(accepted_identifiers)} accepted themes, with {self.__count_text(summary.commitment_count, 'commitment')}."
            )
            if summary.interview_count < 4:
                evidence_against.append(f"{self.__count_text(summary.interview_count, 'interview')} with {segment} is a small base for a focus.")

        if not candidate_segments:
            evidence_against.append(
                f"No customer group has at least {self.decision_parameters['minimum_interviews_for_focus']} interviews and backs an accepted theme."
            )
        if len(segment_analysis.summaries) <= 1:
            evidence_against.append("All interviews come from one group, so there is nothing to narrow down.")

        return self.__build_option(
            kind = "narrow_segment",
            evidence_for = evidence_for,
            evidence_against = evidence_against,
            candidate_segments = candidate_segments
        )


    def __build_change_option(self, facts: dict, analysis_result: schemas.AnalysisResult) -> schemas.DecisionOption:

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        belief_theme_identifiers = {
            identifier
            for belief_check in facts["belief_checks"]
            for identifier in belief_check.supporting_theme_identifiers
        }

        # a finding none of the beliefs predicted is a candidate; a theme of "not a problem for me" statements is not a problem to solve
        candidate_themes = [
            reviewed_theme
            for reviewed_theme in facts["solid_accepted_themes"]
            if reviewed_theme.theme.theme_identifier not in belief_theme_identifiers
            and not all(
                evidence_by_identifier[identifier].kind == "non_problem"
                for identifier in reviewed_theme.theme.evidence_identifiers
                if identifier in evidence_by_identifier
            )
        ][:self.decision_parameters["maximum_candidates"]]

        evidence_for = []
        for reviewed_theme in candidate_themes:
            theme_assessment = reviewed_theme.theme.assessment
            evidence_for.append(
                f"{reviewed_theme.theme.theme_identifier} ({reviewed_theme.theme.title}): {theme_assessment.strength} evidence from "
                f"{theme_assessment.interviewee_count} of {theme_assessment.total_interviewee_count} interviewees, and none of your beliefs predicted it."
            )

        evidence_against = []
        if candidate_themes:
            evidence_against.append("A new problem means new beliefs to test: your questions so far were not written for it.")
        else:
            evidence_against.append("No accepted theme with strong or moderate evidence points to a different problem.")

        return self.__build_option(
            kind = "change_problem",
            evidence_for = evidence_for,
            evidence_against = evidence_against,
            candidate_theme_identifiers = [reviewed_theme.theme.theme_identifier for reviewed_theme in candidate_themes]
        )


    def __build_more_interviews_option(self, facts: dict, segment_analysis: schemas.SegmentAnalysis) -> schemas.DecisionOption:

        evidence_for = []
        if facts["open_themes"]:
            evidence_for.append(f"You marked {self.__count_text(len(facts['open_themes']), 'theme')} as needing more evidence.")
        unsettled_checks = facts["checks_by_verdict"].get("unclear", []) + facts["checks_by_verdict"].get("no_evidence", [])
        evidence_for += [f"{belief_check.belief_identifier} is not settled yet: \"{belief_check.belief_text}\"" for belief_check in unsettled_checks]
        thin_segments = [suggestion.segment for suggestion in segment_analysis.suggestions if suggestion.segment and suggestion.text.startswith("Only ")]
        if thin_segments:
            joined_segments = thin_segments[0] if len(thin_segments) == 1 else ", ".join(thin_segments[:-1]) + " and " + thin_segments[-1]
            evidence_for.append(f"Too few interviews with {joined_segments} to say anything about them.")

        evidence_against = ["Another round delays the decision. It is worth it only if the open questions could change what you do next."]
        if not evidence_for:
            evidence_against.append("Every theme has a decision and every belief has an answer from the evidence.")

        return self.__build_option(kind = "more_interviews", evidence_for = evidence_for, evidence_against = evidence_against)


    def __build_stop_option(self, facts: dict) -> schemas.DecisionOption:

        evidence_for = [
            f"{belief_check.belief_identifier} is contradicted: \"{belief_check.belief_text}\""
            for belief_check in facts["checks_by_verdict"].get("contradicted", [])
        ]
        if facts["non_problem_labels"]:
            evidence_for.append(f"{self.__count_text(len(facts['non_problem_labels']), 'interviewee')} said a problem you asked about does not affect them much.")
        if not facts["commitment_labels"]:
            evidence_for.append("Nobody has committed time, an introduction or money yet.")

        evidence_against = []
        if facts["solid_accepted_themes"]:
            titles = "; ".join(reviewed_theme.theme.title for reviewed_theme in facts["solid_accepted_themes"][:3])
            evidence_against.append(f"{self.__count_text(len(facts['solid_accepted_themes']), 'accepted theme')} still point{'s' if len(facts['solid_accepted_themes']) == 1 else ''} to real problems: {titles}.")
        if facts["commitment_labels"]:
            evidence_against.append(f"{self.__count_text(len(facts['commitment_labels']), 'interviewee')} made a real commitment.")

        return self.__build_option(kind = "stop", evidence_for = evidence_for, evidence_against = evidence_against)


    def __build_option(
            self,
            kind: str,
            evidence_for: List[str],
            evidence_against: List[str],
            candidate_segments: Optional[List[str]] = None,
            candidate_theme_identifiers: Optional[List[str]] = None
    ) -> schemas.DecisionOption:

        title, description = OPTION_TEXTS[kind]
        return schemas.DecisionOption(
            kind = kind,
            title = title,
            description = description,
            evidence_for = evidence_for or ["Nothing in the evidence speaks for this option."],
            evidence_against = evidence_against or ["Nothing in the evidence speaks against this option."],
            candidate_segments = candidate_segments or [],
            candidate_theme_identifiers = candidate_theme_identifiers or []
        )


    def __decision_of(self, reviewed_theme: schemas.ReviewedTheme) -> Optional[str]:

        return reviewed_theme.decision.decision if reviewed_theme.decision is not None else None


    def __count_text(self, count: int, noun: str) -> str:

        return f"{count} {noun}" + ("" if count == 1 else "s")



def build_idea_decision(
        option: schemas.DecisionOption,
        reason: str,
        decided_at: str,
        focus_segment: Optional[str] = None,
        focus_theme: Optional[schemas.Theme] = None
) -> schemas.IdeaDecision:
    """
    Record the founder's decision on the idea.

    Parameters
    ----------
    option : DecisionOption
        The option the founder chose.
    reason : str
        The founder's own explanation.
    decided_at : str
        The time of the decision.
    focus_segment : str, optional
        The customer group to focus on, for that option.
    focus_theme : Theme, optional
        The theme that becomes the new problem, for that option.

    Returns
    -------
    IdeaDecision
        The decision as it appears in the report.

    Raises
    ------
    ValueError
        If the reason is empty.
    """

    if not reason.strip():
        raise ValueError("Write down why you chose this option.")

    return schemas.IdeaDecision(
        kind = option.kind,
        title = option.title,
        focus_segment = focus_segment if option.kind == "narrow_segment" else None,
        focus_theme_identifier = focus_theme.theme_identifier if option.kind == "change_problem" and focus_theme is not None else None,
        focus_theme_title = focus_theme.title if option.kind == "change_problem" and focus_theme is not None else None,
        reason = reason.strip(),
        decided_at = decided_at
    )
