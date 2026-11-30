"""
The founder's report: what was decided, on what evidence, and what is still open.

Only themes the founder accepted are presented as insights. Everything the
agent proposed but the founder did not accept stays visibly separate, so that
the report never passes an AI suggestion off as a validated finding.
"""

import collections
from typing import Dict, List, Optional

from evidence_ledger import schemas


VERDICT_LABELS = {
    "supported": "Supported by the evidence",
    "contradicted": "Contradicted by the evidence",
    "mixed": "Evidence on both sides",
    "unclear": "Unclear: only weak evidence either way",
    "no_evidence": "Not addressed in the interviews"
}
STRENGTH_LABELS = {"strong": "Strong", "moderate": "Moderate", "weak": "Weak"}
DECISION_LABELS = {
    "accept": "Accepted",
    "reject": "Rejected",
    "needs_more_evidence": "Needs more evidence",
    "merge": "Merged"
}



class ReportBuilder:

    def __init__(self, report_parameters: Optional[dict] = None):
        """
        Initialise the report builder with its default parameters and any overrides.

        Parameters
        ----------
        report_parameters : dict, optional
            Overrides for the default number of quotes and the report title.
        """

        self.__initialize_variables()
        self.update_report_parameters(report_parameters)


    def __initialize_variables(self):

        self.report_parameters = {
            "title": "Evidence Ledger report",
            "quotes_per_theme": 4,
            "counter_quotes_per_theme": 5
        }


    def update_report_parameters(self, report_parameters: dict):

        if report_parameters:
            self.report_parameters.update(report_parameters)


    def build_markdown(
            self,
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: List[schemas.ReviewedTheme],
            beliefs: List[schemas.Belief],
            belief_checks: List[schemas.BeliefCheck],
            next_questions: List[schemas.SuggestedQuestion],
            generated_at: str,
            extra_notes: Optional[List[str]] = None,
            segment_analysis: Optional[schemas.SegmentAnalysis] = None,
            interview_feedback: Optional[List[schemas.InterviewFeedback]] = None,
            idea_decision: Optional[schemas.IdeaDecision] = None,
            decision_options: Optional[List[schemas.DecisionOption]] = None
    ) -> str:
        """
        Build the founder's report as Markdown.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis the founder reviewed.
        reviewed_themes : list of ReviewedTheme
            The themes with the founder's decisions applied.
        beliefs : list of Belief
            The beliefs recorded before the analysis.
        belief_checks : list of BeliefCheck
            The comparison of each belief with the reviewed themes.
        next_questions : list of SuggestedQuestion
            Neutral questions for the next interview round.
        generated_at : str
            The time the report was generated.
        extra_notes : list of str, optional
            Notes from steps that ran after the analysis.
        segment_analysis : SegmentAnalysis, optional
            The evidence broken down by customer group.
        interview_feedback : list of InterviewFeedback, optional
            The figures about how each interview was conducted.
        idea_decision : IdeaDecision, optional
            The founder's decision on the idea, from the third checkpoint.
        decision_options : list of DecisionOption, optional
            The options the founder weighed, so that the report can show the
            evidence behind the chosen one.

        Returns
        -------
        str
            The report in Markdown.
        """

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}

        sections = [
            self.__build_header(analysis_result = analysis_result, generated_at = generated_at),
            self.__build_decision_section(idea_decision = idea_decision, decision_options = decision_options or []),
            self.__build_belief_section(beliefs = beliefs, belief_checks = belief_checks),
            self.__build_theme_section(
                heading = "3. Insights you accepted",
                empty_text = "You have not accepted any theme yet.",
                reviewed_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) == "accept"],
                evidence_by_identifier = evidence_by_identifier,
                is_detailed = True
            ),
            self.__build_theme_section(
                heading = "4. Themes that need more evidence",
                empty_text = "No theme is marked as needing more evidence.",
                reviewed_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) == "needs_more_evidence"],
                evidence_by_identifier = evidence_by_identifier,
                is_detailed = True
            ),
            self.__build_theme_section(
                heading = "5. Themes you have not decided on",
                empty_text = "Every theme has a decision.",
                reviewed_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) is None],
                evidence_by_identifier = evidence_by_identifier,
                is_detailed = False
            ),
            self.__build_theme_section(
                heading = "6. Themes you rejected or merged",
                empty_text = "No theme was rejected or merged.",
                reviewed_themes = [reviewed_theme for reviewed_theme in reviewed_themes if self.__decision_of(reviewed_theme) in ("reject", "merge")],
                evidence_by_identifier = evidence_by_identifier,
                is_detailed = False
            ),
            self.__build_segment_section(segment_analysis = segment_analysis, reviewed_themes = reviewed_themes),
            self.__build_interest_section(segment_analysis = segment_analysis, evidence_by_identifier = evidence_by_identifier),
            self.__build_interview_quality_section(analysis_result = analysis_result, interview_feedback = interview_feedback or []),
            self.__build_next_questions_section(next_questions = next_questions),
            self.__build_method_section(analysis_result = analysis_result, reviewed_themes = reviewed_themes, extra_notes = extra_notes or [])
        ]

        return "\n\n".join(section.strip() for section in sections if section.strip()) + "\n"


    def __build_header(self, analysis_result: schemas.AnalysisResult, generated_at: str) -> str:

        segment_counts = collections.Counter(interview.segment for interview in analysis_result.interviews)
        segment_text = ", ".join(f"{segment} ({count})" for segment, count in sorted(segment_counts.items()))

        return (
            f"# {self.report_parameters['title']}\n\n"
            f"Generated {generated_at} from {len(analysis_result.interviews)} interviews: {segment_text}.\n\n"
            "**How to read this report.** The agent pulled quotes from the interviews, checked each one against the transcripts, "
            "grouped them into themes and looked for quotes that contradict each theme. The founder made every decision in this report, "
            "on each theme and on what to do next. Only accepted themes count as insights."
        )


    def __build_decision_section(
            self,
            idea_decision: Optional[schemas.IdeaDecision],
            decision_options: List[schemas.DecisionOption]
    ) -> str:

        lines = ["## 1. What you decided to do next"]
        if idea_decision is None:
            lines.append("You have not recorded a decision on the idea yet.")
            return "\n\n".join(lines)

        focus_text = ""
        if idea_decision.focus_segment:
            focus_text = f" Focus: {idea_decision.focus_segment}."
        elif idea_decision.focus_theme_identifier:
            focus_text = f" New focus: {idea_decision.focus_theme_identifier}, {idea_decision.focus_theme_title}."

        lines.append(f"**{idea_decision.title}.**{focus_text} Decided {idea_decision.decided_at}.")
        lines.append(f"Your reason: {idea_decision.reason}")

        chosen_option = next((option for option in decision_options if option.kind == idea_decision.kind), None)
        if chosen_option is not None:
            lines.append(
                "**The evidence you saw for this option**\n\n" + "\n".join(f"- {line}" for line in chosen_option.evidence_for)
                + "\n\n**The evidence you saw against it**\n\n" + "\n".join(f"- {line}" for line in chosen_option.evidence_against)
            )

        return "\n\n".join(lines)


    def __build_belief_section(self, beliefs: List[schemas.Belief], belief_checks: List[schemas.BeliefCheck]) -> str:

        lines = ["## 2. Your beliefs, recorded before the analysis"]
        if not beliefs:
            lines.append("No beliefs were recorded before the analysis.")
            return "\n\n".join(lines)

        check_by_identifier = {belief_check.belief_identifier: belief_check for belief_check in belief_checks}
        for belief in beliefs:
            belief_check = check_by_identifier.get(belief.belief_identifier)
            lines.append(f"**{belief.belief_identifier}: \"{belief.text}\"** (recorded {belief.recorded_at})")

            if belief_check is None:
                lines.append("Not compared with the evidence.")
                continue

            evidence_lines = [
                f"- **{VERDICT_LABELS[belief_check.verdict]}.** {belief_check.explanation}",
                f"- For: {self.__format_identifiers(belief_check.supporting_theme_identifiers)} "
                f"({belief_check.supporting_interviewee_count} interviewees).",
                f"- Against: {self.__format_identifiers(belief_check.contradicting_theme_identifiers)} "
                f"({belief_check.contradicting_interviewee_count} interviewees)."
            ]
            lines.append("\n".join(evidence_lines))

        return "\n\n".join(lines)


    def __build_theme_section(
            self,
            heading: str,
            empty_text: str,
            reviewed_themes: List[schemas.ReviewedTheme],
            evidence_by_identifier: Dict[str, schemas.EvidenceItem],
            is_detailed: bool
    ) -> str:

        lines = [f"## {heading}"]
        if not reviewed_themes:
            lines.append(empty_text)
            return "\n\n".join(lines)

        for reviewed_theme in reviewed_themes:
            lines.append(self.__format_theme(reviewed_theme = reviewed_theme, evidence_by_identifier = evidence_by_identifier, is_detailed = is_detailed))

        return "\n\n".join(lines)


    def __format_theme(
            self,
            reviewed_theme: schemas.ReviewedTheme,
            evidence_by_identifier: Dict[str, schemas.EvidenceItem],
            is_detailed: bool
    ) -> str:

        theme = reviewed_theme.theme
        theme_assessment = theme.assessment
        strength_text = STRENGTH_LABELS[theme_assessment.strength] if theme_assessment else "Not assessed"

        lines = [f"### {theme.theme_identifier}: {theme.title}", f"{theme.description} **Evidence: {strength_text}.**"]

        decision = reviewed_theme.decision
        if decision is not None:
            decision_text = DECISION_LABELS[decision.decision]
            if decision.decision == "merge" and decision.merge_target_identifier:
                decision_text += f" into {decision.merge_target_identifier}"
            note_text = f" Your note: {decision.note.strip()}" if decision.note.strip() else ""
            lines.append(f"*Your decision: {decision_text} ({decision.decided_at}).{note_text}*")
        if reviewed_theme.merged_theme_identifiers:
            lines.append(f"*Includes the evidence of {self.__format_identifiers(reviewed_theme.merged_theme_identifiers)}.*")

        if not is_detailed:
            return "\n\n".join(lines)

        if theme_assessment:
            lines.append("\n".join(f"- {reason}" for reason in theme_assessment.reasons + [f"Warning: {flag}" for flag in theme_assessment.flags]))

        quote_lines = [
            self.__format_quote(evidence_item = evidence_by_identifier[identifier])
            for identifier in theme.evidence_identifiers[:self.report_parameters["quotes_per_theme"]]
            if identifier in evidence_by_identifier
        ]
        if quote_lines:
            lines.append("**What interviewees said**\n\n" + "\n".join(quote_lines))

        counter_lines = [
            self.__format_quote(evidence_item = evidence_by_identifier[counter_link.evidence_identifier], reason = counter_link.reason)
            for counter_link in theme.counter_evidence[:self.report_parameters["counter_quotes_per_theme"]]
            if counter_link.evidence_identifier in evidence_by_identifier
        ]
        if counter_lines:
            lines.append("**What points the other way**\n\n" + "\n".join(counter_lines))

        return "\n\n".join(lines)


    def __format_quote(self, evidence_item: schemas.EvidenceItem, reason: Optional[str] = None) -> str:

        details = [evidence_item.interviewee_label, evidence_item.segment, evidence_item.signal]
        if evidence_item.is_answer_to_leading_question:
            details.append("answer to a leading question")
        reason_text = f" Why it counts against: {reason}" if reason else ""

        return f"- \"{evidence_item.quote}\" ({', '.join(details)}){reason_text}"


    def __build_segment_section(
            self,
            segment_analysis: Optional[schemas.SegmentAnalysis],
            reviewed_themes: List[schemas.ReviewedTheme]
    ) -> str:

        lines = ["## 7. Results by customer group"]
        if segment_analysis is None or not segment_analysis.summaries:
            lines.append("Not broken down by customer group.")
            return "\n\n".join(lines)

        summaries = segment_analysis.summaries
        lines.append(
            "Each cell counts the interviewees in that group who back the theme, and how many point the other way. "
            "The number after each group's name is how many people from that group were interviewed."
        )

        title_by_identifier = {reviewed_theme.theme.theme_identifier: reviewed_theme.theme.title for reviewed_theme in reviewed_themes}
        cells_by_theme = collections.defaultdict(dict)
        for cell in segment_analysis.cells:
            cells_by_theme[cell.theme_identifier][cell.segment] = cell

        header_line = "| Theme | " + " | ".join(f"{summary.segment} ({summary.interview_count})" for summary in summaries) + " |"
        divider_line = "|---|" + "---|" * len(summaries)
        table_lines = [header_line, divider_line]
        for theme_identifier, theme_cells in cells_by_theme.items():
            cell_texts = []
            for summary in summaries:
                cell = theme_cells.get(summary.segment)
                if cell is None:
                    cell_texts.append("")
                    continue
                cell_text = str(cell.backing_interviewee_count)
                if cell.counter_interviewee_count:
                    cell_text += f", {cell.counter_interviewee_count} against"
                cell_texts.append(cell_text)
            table_lines.append(f"| {theme_identifier}: {title_by_identifier.get(theme_identifier, '')} | " + " | ".join(cell_texts) + " |")
        lines.append("\n".join(table_lines))

        summary_lines = [
            "| Customer group | Interviews | Pain quotes | Past behaviour | Commitments | Compliments | Not a problem for them |",
            "|---|---|---|---|---|---|---|"
        ]
        summary_lines += [
            f"| {summary.segment} | {summary.interview_count} | {summary.pain_quote_count} | {summary.behaviour_share:.0%} | "
            f"{summary.commitment_count} | {summary.compliment_count} | {summary.non_problem_count} |"
            for summary in summaries
        ]
        lines.append("\n".join(summary_lines))

        if segment_analysis.suggestions:
            lines.append("**Whom to interview next**\n\n" + "\n".join(f"- {suggestion.text}" for suggestion in segment_analysis.suggestions))

        return "\n\n".join(lines)


    def __build_interest_section(
            self,
            segment_analysis: Optional[schemas.SegmentAnalysis],
            evidence_by_identifier: Dict[str, schemas.EvidenceItem]
    ) -> str:

        lines = ["## 8. Commitments and compliments"]
        if segment_analysis is None:
            lines.append("Not counted.")
            return "\n\n".join(lines)

        lines.append(
            "A commitment costs the interviewee something: time for a follow-up, an introduction, a document, or money. "
            "A compliment or a promise about the future costs nothing, so it is not evidence that anyone will buy."
        )

        commitment_lines = [
            self.__format_quote(evidence_item = evidence_by_identifier[identifier])
            for identifier in segment_analysis.commitment_identifiers
            if identifier in evidence_by_identifier
        ]
        lines.append(f"**Commitments ({len(commitment_lines)})**\n\n" + ("\n".join(commitment_lines) if commitment_lines else "None yet."))

        compliment_lines = [
            self.__format_quote(evidence_item = evidence_by_identifier[identifier])
            for identifier in segment_analysis.compliment_identifiers
            if identifier in evidence_by_identifier
        ]
        lines.append(f"**Compliments and promises ({len(compliment_lines)})**\n\n" + ("\n".join(compliment_lines) if compliment_lines else "None."))

        return "\n\n".join(lines)


    def __build_interview_quality_section(
            self,
            analysis_result: schemas.AnalysisResult,
            interview_feedback: List[schemas.InterviewFeedback]
    ) -> str:

        lines = ["## 9. How the interviews were conducted"]

        if interview_feedback:
            feedback_lines = [
                "| Interview | Customer group | Interviewer's share of the words | Questions | Leading | Hypothetical | Idea described early | Long statements |",
                "|---|---|---|---|---|---|---|---|"
            ]
            feedback_lines += [
                f"| {feedback.interview_identifier} | {feedback.segment} | {feedback.interviewer_share:.0%} | {feedback.question_count} | "
                f"{feedback.leading_count} | {feedback.hypothetical_count} | {feedback.early_pitch_turn_identifier or 'no'} | {feedback.long_statement_count} |"
                for feedback in interview_feedback
            ]
            lines.append("\n".join(feedback_lines))

        if not analysis_result.leading_questions:
            lines.append("No leading, hypothetical or pitching questions were found.")
            return "\n\n".join(lines)

        affected_count = sum(evidence_item.is_answer_to_leading_question for evidence_item in analysis_result.evidence if evidence_item.is_verified)
        lines.append(
            f"{len(analysis_result.leading_questions)} interviewer turns were leading, hypothetical or described the idea. "
            f"{affected_count} verified quotes answer them and count as weaker evidence."
        )

        question_lines = [
            f"- Interview {leading_question.interview_identifier} ({leading_question.issue}): \"{leading_question.question_text}\"\n"
            f"  {leading_question.reason} Try instead: \"{leading_question.neutral_rewrite}\""
            for leading_question in analysis_result.leading_questions
        ]
        lines.append("\n".join(question_lines))

        return "\n\n".join(lines)


    def __build_next_questions_section(self, next_questions: List[schemas.SuggestedQuestion]) -> str:

        lines = ["## 10. Questions for the next round"]
        if not next_questions:
            lines.append("No open themes or beliefs needed new questions.")
            return "\n\n".join(lines)

        questions_by_target = collections.defaultdict(list)
        for suggested_question in next_questions:
            questions_by_target[suggested_question.target_identifier].append(suggested_question.question)

        for target_identifier, question_texts in questions_by_target.items():
            lines.append(f"**{target_identifier}**\n\n" + "\n".join(f"- {question_text}" for question_text in question_texts))

        return "\n\n".join(lines)


    def __build_method_section(
            self,
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: List[schemas.ReviewedTheme],
            extra_notes: List[str]
    ) -> str:

        status_counts = collections.Counter(evidence_item.verification_status for evidence_item in analysis_result.evidence)
        verified_count = status_counts["exact"] + status_counts["near_exact"]

        lines = [
            "## 11. Method, limits and decision log",
            (
                f"**Quotes.** The agent proposed {len(analysis_result.evidence)} quotes. {verified_count} were found in the "
                f"interviewees' own words ({status_counts['exact']} exactly, {status_counts['near_exact']} with small differences). "
                f"Excluded: {status_counts['interviewer_words']} that were the interviewer's words, {status_counts['not_found']} not found, "
                f"{status_counts['too_short']} too short."
            )
        ]

        successful_entries = [trace_entry for trace_entry in analysis_result.trace if trace_entry.is_successful]
        failed_count = len(analysis_result.trace) - len(successful_entries)
        cached_count = sum(trace_entry.is_cache_hit for trace_entry in successful_entries)
        model_names = sorted({trace_entry.model_name for trace_entry in successful_entries})
        total_prompt_tokens = sum(trace_entry.prompt_tokens for trace_entry in analysis_result.trace)
        total_completion_tokens = sum(trace_entry.completion_tokens for trace_entry in analysis_result.trace)
        fallback_text = f" {failed_count} attempt{'s' if failed_count != 1 else ''} failed and fell back to another model." if failed_count else ""
        lines.append(
            f"**Models.** {', '.join(model_names) or 'none'}, all open-weight and used for free. The analysis made {len(successful_entries)} successful calls "
            f"({len(successful_entries) - cached_count} live, {cached_count} replayed from the cache), with {total_prompt_tokens:,} prompt tokens "
            f"and {total_completion_tokens:,} completion tokens.{fallback_text}"
        )

        all_notes = list(analysis_result.analysis_notes) + list(extra_notes)
        if all_notes:
            lines.append("**Notes from this run**\n\n" + "\n".join(f"- {note}" for note in all_notes))

        decision_lines = [
            f"- {reviewed_theme.decision.decided_at}: {reviewed_theme.theme.theme_identifier} {DECISION_LABELS[reviewed_theme.decision.decision].lower()}"
            for reviewed_theme in sorted(
                (reviewed_theme for reviewed_theme in reviewed_themes if reviewed_theme.decision is not None),
                key = lambda reviewed_theme: reviewed_theme.decision.decided_at
            )
        ]
        if decision_lines:
            lines.append("**Decision log (all decisions by the founder)**\n\n" + "\n".join(decision_lines))

        lines.append(
            "**Limits.** The analysis can only be as good as the interviews. A language model can misread tone or irony, "
            "and the strength rules count people, not how much each statement matters. Names mentioned in passing are removed "
            "only if they are listed in a transcript's header. Treat every theme as a hypothesis to test, not as a fact."
        )

        return "\n\n".join(lines)


    def __decision_of(self, reviewed_theme: schemas.ReviewedTheme) -> Optional[str]:

        return reviewed_theme.decision.decision if reviewed_theme.decision is not None else None


    def __format_identifiers(self, identifiers: List[str]) -> str:

        return ", ".join(identifiers) if identifiers else "none"
