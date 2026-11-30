"""
Short exports for people who were not in the interviews.

The one-page summary is meant for a co-founder, a mentor or an investor. It
holds only what the founder accepted, with counts and real quotes, and it
says plainly what was expected, what was found and what was decided. The CSV
file lists every quote with its theme and decision, for founders who keep
their research in a spreadsheet.
"""

import collections
import csv
import html
import io
from typing import Dict, List, Optional

from evidence_ledger import schemas


STRENGTH_TEXTS = {"strong": "Strong evidence", "moderate": "Moderate evidence", "weak": "Weak evidence"}
VERDICT_TEXTS = {
    "supported": "Supported by the evidence",
    "contradicted": "Contradicted by the evidence",
    "mixed": "Evidence on both sides",
    "unclear": "Unclear: only weak evidence either way",
    "no_evidence": "Not addressed in the interviews"
}
DECISION_TEXTS = {"accept": "accepted", "reject": "rejected", "needs_more_evidence": "needs more evidence", "merge": "merged"}



class SummaryBuilder:

    def __init__(self, summary_parameters: Optional[dict] = None):
        """
        Initialise the builder with its default limits and any overrides.

        Parameters
        ----------
        summary_parameters : dict, optional
            Overrides for how many themes, quotes and questions are shown.
        """

        self.__initialize_variables()
        self.update_summary_parameters(summary_parameters)


    def __initialize_variables(self):

        self.summary_parameters = {
            "maximum_themes": 5,
            "quotes_per_theme": 2,
            "maximum_next_questions": 3,
            "maximum_commitment_quotes": 5
        }


    def update_summary_parameters(self, summary_parameters: dict):

        if summary_parameters:
            self.summary_parameters.update(summary_parameters)


    def build_content(
            self,
            analysis_result: schemas.AnalysisResult,
            reviewed_themes: List[schemas.ReviewedTheme],
            belief_checks: List[schemas.BeliefCheck],
            next_questions: List[schemas.SuggestedQuestion],
            segment_analysis: schemas.SegmentAnalysis,
            idea_decision: Optional[schemas.IdeaDecision],
            venture_idea: str = ""
    ) -> dict:
        """
        Collect what goes on the one-page summary, independent of its format.

        Parameters
        ----------
        analysis_result : AnalysisResult
            The analysis.
        reviewed_themes : list of ReviewedTheme
            The themes with the founder's decisions applied.
        belief_checks : list of BeliefCheck
            The comparison of each belief with the evidence.
        next_questions : list of SuggestedQuestion
            The questions for the next round.
        segment_analysis : SegmentAnalysis
            The evidence broken down by customer group.
        idea_decision : IdeaDecision or None
            The founder's decision on the idea, if recorded.
        venture_idea : str, optional
            The founder's one-line description of the idea.

        Returns
        -------
        dict
            The title, the sample description, the decision, the themes with
            quotes, the beliefs, the signs of interest and the next questions.
        """

        evidence_by_identifier = {evidence_item.evidence_identifier: evidence_item for evidence_item in analysis_result.evidence}
        segment_counts = collections.Counter(interview.segment for interview in analysis_result.interviews)
        interview_dates = sorted(interview.interview_date for interview in analysis_result.interviews if interview.interview_date)

        accepted_themes = [
            reviewed_theme
            for reviewed_theme in reviewed_themes
            if reviewed_theme.decision is not None and reviewed_theme.decision.decision == "accept"
        ][:self.summary_parameters["maximum_themes"]]

        theme_entries = []
        for reviewed_theme in accepted_themes:
            theme = reviewed_theme.theme
            theme_assessment = theme.assessment
            candidate_quotes = [
                evidence_by_identifier[identifier]
                for identifier in theme.evidence_identifiers
                if identifier in evidence_by_identifier and not evidence_by_identifier[identifier].is_answer_to_leading_question
            ]
            # quotes about something that actually happened make the case better than opinions, so they come first
            quotes = sorted(candidate_quotes, key = lambda evidence_item: evidence_item.signal != "behaviour")[:self.summary_parameters["quotes_per_theme"]]
            theme_entries.append(
                {
                    "title": theme.title,
                    "strength": STRENGTH_TEXTS[theme_assessment.strength] if theme_assessment else "Not assessed",
                    "backing": (
                        f"{theme_assessment.interviewee_count} of {theme_assessment.total_interviewee_count} interviewees "
                        f"({', '.join(theme_assessment.segment_names)})"
                    ) if theme_assessment else "",
                    "counter": (
                        f"{theme_assessment.counter_interviewee_count} interviewee"
                        + ("s point" if theme_assessment.counter_interviewee_count != 1 else " points")
                        + " the other way."
                    ) if theme_assessment and theme_assessment.counter_interviewee_count else "",
                    "quotes": [(evidence_item.quote, evidence_item.segment) for evidence_item in quotes]
                }
            )

        commitment_items = [evidence_by_identifier[identifier] for identifier in segment_analysis.commitment_identifiers if identifier in evidence_by_identifier]
        commitment_interviewee_count = len({evidence_item.interviewee_label for evidence_item in commitment_items})
        # longer commitments are usually the more specific ones, such as an introduction rather than a phone number, so they are shown first
        commitment_items = sorted(commitment_items, key = lambda evidence_item: -len(evidence_item.quote.split()))

        decision_text = ""
        if idea_decision is not None:
            focus_text = ""
            if idea_decision.focus_segment:
                focus_text = f": {idea_decision.focus_segment}"
            elif idea_decision.focus_theme_title:
                focus_text = f": {idea_decision.focus_theme_title}"
            decision_text = f"{idea_decision.title}{focus_text}"

        return {
            "title": f"Customer evidence: {venture_idea.strip().rstrip('.')}" if venture_idea.strip() else "Customer evidence",
            "sample_text": (
                f"{len(analysis_result.interviews)} interviews"
                + (f" between {interview_dates[0]} and {interview_dates[-1]}" if len(interview_dates) > 1 else "")
                + ": " + ", ".join(f"{segment} ({count})" for segment, count in sorted(segment_counts.items())) + "."
            ),
            "decision_text": decision_text,
            "decision_reason": idea_decision.reason if idea_decision is not None else "",
            "decision_date": idea_decision.decided_at if idea_decision is not None else "",
            "themes": theme_entries,
            "beliefs": [(belief_check.belief_identifier, belief_check.belief_text, VERDICT_TEXTS[belief_check.verdict]) for belief_check in belief_checks],
            "commitment_text": (
                f"{len(commitment_items)} commitment{'s' if len(commitment_items) != 1 else ''} from "
                f"{commitment_interviewee_count} interviewee{'s' if commitment_interviewee_count != 1 else ''}, such as follow-up calls, introductions or documents."
                if commitment_items else "No commitments yet: nobody has offered time, an introduction, a document or money."
            ),
            "commitment_quotes": [(evidence_item.quote, evidence_item.segment) for evidence_item in commitment_items[:self.summary_parameters["maximum_commitment_quotes"]]],
            "compliment_text": (
                f"{len(segment_analysis.compliment_identifiers)} compliment{'s' if len(segment_analysis.compliment_identifiers) != 1 else ''} "
                f"or promise{'s' if len(segment_analysis.compliment_identifiers) != 1 else ''} about the future. "
                "They are not counted as evidence of demand."
            ),
            "next_questions": [suggested_question.question for suggested_question in next_questions[:self.summary_parameters["maximum_next_questions"]]]
        }


    def build_markdown(self, content: dict) -> str:
        """
        Write the one-page summary as Markdown.

        Parameters
        ----------
        content : dict
            The content from ``build_content``.

        Returns
        -------
        str
            The summary in Markdown.
        """

        lines = [
            f"# {content['title']}",
            f"{content['sample_text']} Every quote was checked word for word against the transcripts, "
            "and every theme below was accepted by the founder after reading the evidence for and against it."
        ]

        lines.append("## What we decided")
        if content["decision_text"]:
            lines.append(f"**{content['decision_text']}.** {content['decision_reason']} (decided {content['decision_date']})")
        else:
            lines.append("No decision recorded yet.")

        lines.append("## What we learned")
        if not content["themes"]:
            lines.append("No theme was accepted.")
        for theme_number, theme_entry in enumerate(content["themes"], start = 1):
            theme_lines = [f"{theme_number}. **{theme_entry['title']}**. {theme_entry['strength']}: {theme_entry['backing']}. {theme_entry['counter']}".strip()]
            # an empty quote line between quotes keeps each one a paragraph of its own
            quote_lines = [f"   > \"{quote}\" ({segment})" for quote, segment in theme_entry["quotes"]]
            if quote_lines:
                theme_lines.append("\n   >\n".join(quote_lines))
            lines.append("\n".join(theme_lines))

        lines.append("## What we expected, and what we found")
        lines.append("\n".join(f"- {belief_identifier} \"{belief_text}\": {verdict_text}." for belief_identifier, belief_text, verdict_text in content["beliefs"]) or "No beliefs recorded.")

        lines.append("## Signs of real interest")
        interest_lines = [f"- {content['commitment_text']}"]
        commitment_quote_lines = [f"  > \"{quote}\" ({segment})" for quote, segment in content["commitment_quotes"]]
        if commitment_quote_lines:
            interest_lines.append("\n  >\n".join(commitment_quote_lines))
        interest_lines.append(f"- {content['compliment_text']}")
        lines.append("\n".join(interest_lines))

        if content["next_questions"]:
            lines.append("## What we will ask next")
            lines.append("\n".join(f"- {question}" for question in content["next_questions"]))

        lines.append("---\nMade with Evidence Ledger. The analysis ran on open-weight models on free tiers; the founder made every decision.")

        return "\n\n".join(lines) + "\n"


    def build_html(self, content: dict) -> str:
        """
        Write the one-page summary as a printable HTML page.

        Parameters
        ----------
        content : dict
            The content from ``build_content``.

        Returns
        -------
        str
            A self-contained HTML page that prints on one A4 page in most cases.
        """

        escape = html.escape

        theme_blocks = []
        for theme_entry in content["themes"]:
            quote_html = "".join(
                f"<blockquote>&ldquo;{escape(quote)}&rdquo; <span class=\"source\">{escape(segment)}</span></blockquote>"
                for quote, segment in theme_entry["quotes"]
            )
            counter_html = f" <span class=\"counter\">{escape(theme_entry['counter'])}</span>" if theme_entry["counter"] else ""
            theme_blocks.append(
                f"<li><h3>{escape(theme_entry['title'])}</h3>"
                f"<p class=\"meta\">{escape(theme_entry['strength'])}: {escape(theme_entry['backing'])}.{counter_html}</p>{quote_html}</li>"
            )

        belief_rows = "".join(
            f"<tr><td class=\"id\">{escape(belief_identifier)}</td><td>{escape(belief_text)}</td><td class=\"verdict\">{escape(verdict_text)}</td></tr>"
            for belief_identifier, belief_text, verdict_text in content["beliefs"]
        )
        commitment_quotes = "".join(
            f"<blockquote>&ldquo;{escape(quote)}&rdquo; <span class=\"source\">{escape(segment)}</span></blockquote>"
            for quote, segment in content["commitment_quotes"]
        )
        next_question_items = "".join(f"<li>{escape(question)}</li>" for question in content["next_questions"])

        decision_html = (
            f"<p class=\"decision\"><strong>{escape(content['decision_text'])}.</strong> {escape(content['decision_reason'])}"
            f" <span class=\"source\">Decided {escape(content['decision_date'])}</span></p>"
            if content["decision_text"] else "<p>No decision recorded yet.</p>"
        )

        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(content['title'])}</title>
<style>
  @page {{ size: A4; margin: 16mm 16mm 14mm; }}
  :root {{ --ink: #1d2330; --muted: #5d6472; --rule: #d9d4c7; --accent: #1d4e89; --paper: #fbfaf6; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--paper); color: var(--ink); font: 10.5pt/1.45 "Source Sans 3", "Segoe UI", Helvetica, Arial, sans-serif; }}
  main {{ max-width: 180mm; margin: 0 auto; padding: 12mm 0; }}
  h1, h2, h3 {{ font-family: "Source Serif 4", Georgia, "Times New Roman", serif; font-weight: 600; margin: 0; }}
  h1 {{ font-size: 19pt; line-height: 1.2; }}
  h2 {{ font-size: 11pt; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent); margin-top: 6mm; padding-bottom: 1.5mm; border-bottom: 1px solid var(--rule); }}
  h3 {{ font-size: 11.5pt; }}
  p {{ margin: 2mm 0; }}
  .lead {{ color: var(--muted); margin-top: 2mm; }}
  .decision {{ font-size: 11.5pt; }}
  ol {{ padding-left: 5mm; margin: 2mm 0; }}
  ol li {{ margin-bottom: 3mm; }}
  .meta {{ color: var(--muted); margin: 0.5mm 0 1mm; }}
  .counter {{ color: #8a4b12; }}
  blockquote {{ margin: 1mm 0 1mm 0; padding-left: 3mm; border-left: 2px solid var(--rule); font-style: italic; }}
  .source {{ font-style: normal; color: var(--muted); font-size: 9pt; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 2mm; }}
  td {{ padding: 1.2mm 2mm 1.2mm 0; border-bottom: 1px solid var(--rule); vertical-align: top; }}
  td.id {{ width: 9mm; color: var(--muted); }}
  td.verdict {{ width: 52mm; font-weight: 600; }}
  footer {{ margin-top: 7mm; color: var(--muted); font-size: 8.5pt; border-top: 1px solid var(--rule); padding-top: 2mm; }}
  @media print {{
    body {{ background: #ffffff; font-size: 9.5pt; line-height: 1.35; }}
    main {{ padding: 0; }}
    h1 {{ font-size: 16pt; }}
    h2 {{ margin-top: 4mm; }}
    ol li {{ margin-bottom: 2mm; break-inside: avoid; }}
    blockquote {{ margin: 0.5mm 0; }}
  }}
</style>
</head>
<body>
<main>
  <h1>{escape(content['title'])}</h1>
  <p class="lead">{escape(content['sample_text'])} Every quote was checked word for word against the transcripts, and every theme below was accepted by the founder after reading the evidence for and against it.</p>
  <h2>What we decided</h2>
  {decision_html}
  <h2>What we learned</h2>
  {"<ol>" + "".join(theme_blocks) + "</ol>" if theme_blocks else "<p>No theme was accepted.</p>"}
  <h2>What we expected, and what we found</h2>
  {"<table>" + belief_rows + "</table>" if belief_rows else "<p>No beliefs recorded.</p>"}
  <h2>Signs of real interest</h2>
  <p>{escape(content['commitment_text'])}</p>
  {commitment_quotes}
  <p>{escape(content['compliment_text'])}</p>
  {"<h2>What we will ask next</h2><ul>" + next_question_items + "</ul>" if next_question_items else ""}
  <footer>Made with Evidence Ledger. The analysis ran on open-weight models on free tiers; the founder made every decision.</footer>
</main>
</body>
</html>
"""



def build_quotes_csv(
        analysis_result: schemas.AnalysisResult,
        reviewed_themes: Optional[List[schemas.ReviewedTheme]] = None
) -> str:
    """
    List every proposed quote with its verification, theme and the founder's decision.

    Parameters
    ----------
    analysis_result : AnalysisResult
        The analysis.
    reviewed_themes : list of ReviewedTheme, optional
        The themes with the founder's decisions applied. If omitted, the
        themes of the analysis are used without decisions.

    Returns
    -------
    str
        The CSV text, with a header row.
    """

    if reviewed_themes is None:
        reviewed_themes = [schemas.ReviewedTheme(theme = theme) for theme in analysis_result.themes]

    theme_by_evidence: Dict[str, schemas.ReviewedTheme] = {}
    for reviewed_theme in reviewed_themes:
        for identifier in reviewed_theme.theme.evidence_identifiers:
            theme_by_evidence.setdefault(identifier, reviewed_theme)

    csv_buffer = io.StringIO()
    csv_writer = csv.writer(csv_buffer)
    csv_writer.writerow(
        [
            "evidence_id", "interview", "interviewee", "customer_group", "kind", "signal", "quote", "summary",
            "verification", "answers_leading_question", "theme_id", "theme_title", "founder_decision"
        ]
    )

    for evidence_item in analysis_result.evidence:
        reviewed_theme = theme_by_evidence.get(evidence_item.evidence_identifier)
        decision_text = ""
        if reviewed_theme is not None and reviewed_theme.decision is not None:
            decision_text = DECISION_TEXTS[reviewed_theme.decision.decision]
        csv_writer.writerow(
            [
                evidence_item.evidence_identifier,
                evidence_item.interview_identifier,
                evidence_item.interviewee_label,
                evidence_item.segment,
                evidence_item.kind,
                evidence_item.signal,
                evidence_item.quote,
                evidence_item.summary,
                evidence_item.verification_status,
                "yes" if evidence_item.is_answer_to_leading_question else "no",
                reviewed_theme.theme.theme_identifier if reviewed_theme is not None else "",
                reviewed_theme.theme.title if reviewed_theme is not None else "",
                decision_text
            ]
        )

    return csv_buffer.getvalue()
