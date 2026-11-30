"""
The evidence broken down by customer group.

Founders need to know which group of customers has a problem, not only that
somebody has it. This module counts, for every customer group, who backs and
who contradicts each theme, how many commitments and compliments each group
gave, and where the evidence is too thin to say anything. Everything here is
counted from the verified evidence; no language model is involved.
"""

import collections
from typing import Dict, List, Optional, Set

from evidence_ledger import schemas



class SegmentAnalyser:

    def __init__(self, segment_parameters: Optional[dict] = None):
        """
        Initialise the analyser with its default thresholds and any overrides.

        Parameters
        ----------
        segment_parameters : dict, optional
            Overrides for the thresholds behind the suggestions.
        """

        self.__initialize_variables()
        self.update_segment_parameters(segment_parameters)


    def __initialize_variables(self):

        self.segment_parameters = {
            "minimum_interviews_per_segment": 3,
            "minimum_counter_interviewees_for_pattern": 2,
            "maximum_suggestions": 6
        }


    def update_segment_parameters(self, segment_parameters: dict):

        if segment_parameters:
            self.segment_parameters.update(segment_parameters)


    def analyse(
            self,
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: Optional[List[schemas.ReviewedTheme]] = None
    ) -> schemas.SegmentAnalysis:
        """
        Break the evidence down by customer group and suggest whom to interview next.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis.
        reviewed_themes : list of ReviewedTheme, optional
            The themes after the founder's review. Rejected and merged themes
            are left out, and themes marked as needing more evidence get their
            own suggestions. If omitted, every theme is used.

        Returns
        -------
        SegmentAnalysis
            The summary of each group, the theme-by-group counts, the
            suggestions and the commitments and compliments.
        """

        if reviewed_themes is None:
            reviewed_themes = [schemas.ReviewedTheme(theme = theme) for theme in analysis_result.themes]
        active_themes = [reviewed_theme for reviewed_theme in reviewed_themes if reviewed_theme.is_active]

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        verified_evidence = [evidence_item for evidence_item in analysis_result.evidence if evidence_item.is_verified]

        interviewees_by_segment: Dict[str, Set[str]] = collections.defaultdict(set)
        for interview in analysis_result.interviews:
            interviewees_by_segment[interview.segment].add(interview.interviewee_label)
        segments = sorted(interviewees_by_segment)

        summaries = [
            self.__summarise_segment(
                segment = segment,
                interview_count = len(interviewees_by_segment[segment]),
                segment_evidence = [evidence_item for evidence_item in verified_evidence if evidence_item.segment == segment]
            )
            for segment in segments
        ]

        cells = []
        for reviewed_theme in active_themes:
            theme = reviewed_theme.theme
            backing_labels = self.__interviewees_by_segment(identifiers = theme.evidence_identifiers, evidence_by_identifier = evidence_by_identifier)
            counter_labels = self.__interviewees_by_segment(
                identifiers = [counter_link.evidence_identifier for counter_link in theme.counter_evidence],
                evidence_by_identifier = evidence_by_identifier
            )
            for segment in segments:
                cells.append(
                    schemas.ThemeSegmentCell(
                        theme_identifier = theme.theme_identifier,
                        segment = segment,
                        backing_interviewee_count = len(backing_labels.get(segment, set())),
                        counter_interviewee_count = len(counter_labels.get(segment, set())),
                        segment_interviewee_count = len(interviewees_by_segment[segment])
                    )
                )

        suggestions = self.__suggest_interviews(
            summaries = summaries,
            cells = cells,
            reviewed_themes = active_themes
        )

        return schemas.SegmentAnalysis(
            summaries = summaries,
            cells = cells,
            suggestions = suggestions[:self.segment_parameters["maximum_suggestions"]],
            commitment_identifiers = [evidence_item.evidence_identifier for evidence_item in verified_evidence if evidence_item.kind == "commitment"],
            compliment_identifiers = [evidence_item.evidence_identifier for evidence_item in verified_evidence if evidence_item.kind == "compliment"]
        )


    def __summarise_segment(
            self,
            segment: str,
            interview_count: int,
            segment_evidence: List[schemas.EvidenceItem]
    ) -> schemas.SegmentSummary:

        problem_evidence = [evidence_item for evidence_item in segment_evidence if evidence_item.kind in schemas.PROBLEM_KINDS]
        behaviour_count = sum(evidence_item.signal == "behaviour" for evidence_item in problem_evidence)

        return schemas.SegmentSummary(
            segment = segment,
            interview_count = interview_count,
            pain_quote_count = sum(evidence_item.kind == "pain" for evidence_item in segment_evidence),
            behaviour_share = round(behaviour_count / len(problem_evidence), 3) if problem_evidence else 0.0,
            commitment_count = sum(evidence_item.kind == "commitment" for evidence_item in segment_evidence),
            compliment_count = sum(evidence_item.kind == "compliment" for evidence_item in segment_evidence),
            non_problem_count = sum(evidence_item.kind == "non_problem" for evidence_item in segment_evidence)
        )


    def __interviewees_by_segment(
            self,
            identifiers: List[str],
            evidence_by_identifier: Dict[str, schemas.EvidenceItem]
    ) -> Dict[str, Set[str]]:

        interviewees: Dict[str, Set[str]] = collections.defaultdict(set)
        for identifier in identifiers:
            evidence_item = evidence_by_identifier.get(identifier)
            if evidence_item is not None:
                interviewees[evidence_item.segment].add(evidence_item.interviewee_label)

        return interviewees


    def __suggest_interviews(
            self,
            summaries: List[schemas.SegmentSummary],
            cells: List[schemas.ThemeSegmentCell],
            reviewed_themes: List[schemas.ReviewedTheme]
    ) -> List[schemas.InterviewSuggestion]:

        parameters = self.segment_parameters
        suggestions = []
        cells_by_theme: Dict[str, List[schemas.ThemeSegmentCell]] = collections.defaultdict(list)
        for cell in cells:
            cells_by_theme[cell.theme_identifier].append(cell)

        # first, groups too small to say anything about
        for summary in summaries:
            missing_count = parameters["minimum_interviews_per_segment"] - summary.interview_count
            if missing_count > 0:
                suggestions.append(
                    schemas.InterviewSuggestion(
                        segment = summary.segment,
                        text = (
                            f"Only {summary.interview_count} interview{'s' if summary.interview_count != 1 else ''} with {summary.segment}. "
                            f"Talk to at least {missing_count} more before drawing conclusions about this group."
                        )
                    )
                )

        for reviewed_theme in reviewed_themes:
            theme = reviewed_theme.theme
            theme_cells = cells_by_theme[theme.theme_identifier]
            backing_segments = [cell.segment for cell in theme_cells if cell.backing_interviewee_count]
            unheard_segments = [cell.segment for cell in theme_cells if not cell.backing_interviewee_count and not cell.counter_interviewee_count]
            larger_other_segments = [
                cell.segment
                for cell in theme_cells
                if cell.segment not in backing_segments and cell.segment_interviewee_count >= 2
            ]

            # then, themes the founder wants more evidence on: who has not said anything about them yet
            is_needing_evidence = reviewed_theme.decision is not None and reviewed_theme.decision.decision == "needs_more_evidence"
            if is_needing_evidence and unheard_segments:
                suggestions.append(
                    schemas.InterviewSuggestion(
                        theme_identifier = theme.theme_identifier,
                        text = f"{theme.theme_identifier} ({theme.title}): nobody from {self.__join_names(unheard_segments)} said anything about it yet. Ask them in the next round."
                    )
                )

            # themes that rest on one group only
            if len(backing_segments) == 1 and larger_other_segments:
                suggestions.append(
                    schemas.InterviewSuggestion(
                        segment = backing_segments[0],
                        theme_identifier = theme.theme_identifier,
                        text = (
                            f"{theme.theme_identifier} ({theme.title}) rests on {backing_segments[0]} only. "
                            f"Check whether {self.__join_names(larger_other_segments)} have the same problem."
                        )
                    )
                )

            # evidence against a theme that comes mostly from one group
            counter_cells = sorted(theme_cells, key = lambda cell: -cell.counter_interviewee_count)
            total_counter_count = sum(cell.counter_interviewee_count for cell in theme_cells)
            if counter_cells and counter_cells[0].counter_interviewee_count >= parameters["minimum_counter_interviewees_for_pattern"]:
                if counter_cells[0].counter_interviewee_count * 2 > total_counter_count:
                    suggestions.append(
                        schemas.InterviewSuggestion(
                            segment = counter_cells[0].segment,
                            theme_identifier = theme.theme_identifier,
                            text = (
                                f"Most of the evidence against {theme.theme_identifier} ({theme.title}) comes from {counter_cells[0].segment}. "
                                "They may solve this already, or they may not be the right customers for it."
                            )
                        )
                    )

        return suggestions


    def __join_names(self, names: List[str]) -> str:

        if len(names) <= 1:
            return "".join(names)

        return ", ".join(names[:-1]) + " and " + names[-1]
