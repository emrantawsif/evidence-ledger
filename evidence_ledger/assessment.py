"""
Transparent, rule-based assessment of how well a theme is supported.

The strength of a theme is decided by explicit, configurable rules rather than
by a language model, so that the founder can see exactly why a theme is called
strong or weak and can disagree with the rule itself.
"""

from typing import Dict, Optional

from evidence_ledger import schemas


STRENGTH_ORDER = {"strong": 0, "moderate": 1, "weak": 2}



class ThemeAssessor:

    def __init__(self, assessment_parameters: Optional[dict] = None):
        """
        Initialise the assessor with its default thresholds and any overrides.

        Parameters
        ----------
        assessment_parameters : dict, optional
            Overrides for the default strength thresholds.
        """

        self.__initialize_variables()
        self.update_assessment_parameters(assessment_parameters)


    def __initialize_variables(self):

        self.assessment_parameters = {
            "minimum_interviewees_for_strong": 4,
            "minimum_interviewees_for_moderate": 3,
            "minimum_behaviour_share_for_strong": 0.5,
            "minimum_behaviour_share_for_moderate": 0.25,
            "maximum_led_share_for_strong": 0.25,
            "maximum_led_share_for_moderate": 0.5,
            "maximum_counter_interviewees_for_strong": 1,
            "counter_interviewees_for_flag": 2
        }


    def update_assessment_parameters(self, assessment_parameters: dict):

        if assessment_parameters:
            self.assessment_parameters.update(assessment_parameters)


    def assess_theme(
            self,
            theme: schemas.Theme,
            evidence_by_identifier: Dict[str, schemas.EvidenceItem],
            total_interviewee_count: int,
            total_segment_count: int
    ) -> schemas.ThemeAssessment:
        """
        Assess a theme by its breadth, the kind of evidence and its counter-evidence.

        A theme is strong only when several interviewees describe real past
        behaviour, few quotes answer leading questions and hardly anyone
        contradicts it. A theme is weak when it rests on one or two people,
        on opinions or on answers to leading questions.

        Parameters
        ----------
        theme : Theme
            The theme with its evidence and counter-evidence identifiers.
        evidence_by_identifier : dict of str to EvidenceItem
            All evidence items, keyed by identifier.
        total_interviewee_count : int
            The number of interviewees in the analysis.
        total_segment_count : int
            The number of segments in the analysis.

        Returns
        -------
        ThemeAssessment
            The strength, the figures behind it and readable reasons and flags.
        """

        parameters = self.assessment_parameters

        theme_evidence = [evidence_by_identifier[identifier] for identifier in theme.evidence_identifiers if identifier in evidence_by_identifier]
        item_count = len(theme_evidence)

        interviewee_labels = sorted({evidence_item.interviewee_label for evidence_item in theme_evidence})
        segment_names = sorted({evidence_item.segment for evidence_item in theme_evidence})
        interviewee_count = len(interviewee_labels)

        behaviour_count = sum(evidence_item.signal == "behaviour" for evidence_item in theme_evidence)
        led_count = sum(evidence_item.is_answer_to_leading_question for evidence_item in theme_evidence)
        behaviour_share = behaviour_count / item_count if item_count else 0.0
        led_share = led_count / item_count if item_count else 0.0

        counter_items = [
            evidence_by_identifier[counter_link.evidence_identifier]
            for counter_link in theme.counter_evidence
            if counter_link.evidence_identifier in evidence_by_identifier
        ]
        counter_interviewee_count = len({evidence_item.interviewee_label for evidence_item in counter_items})

        is_strong = (
            interviewee_count >= parameters["minimum_interviewees_for_strong"]
            and behaviour_share >= parameters["minimum_behaviour_share_for_strong"]
            and led_share <= parameters["maximum_led_share_for_strong"]
            and counter_interviewee_count <= parameters["maximum_counter_interviewees_for_strong"]
        )
        is_moderate = (
            interviewee_count >= parameters["minimum_interviewees_for_moderate"]
            and behaviour_share >= parameters["minimum_behaviour_share_for_moderate"]
            and led_share <= parameters["maximum_led_share_for_moderate"]
        )
        strength = "strong" if is_strong else "moderate" if is_moderate else "weak"

        if behaviour_count == item_count:
            behaviour_text = f"All {item_count} quotes describe real past behaviour." if item_count != 1 else "The quote describes real past behaviour."
        elif behaviour_count == 0:
            behaviour_text = f"None of the {item_count} quotes describes past behaviour; all are opinions." if item_count != 1 else "The quote is an opinion, not past behaviour."
        else:
            behaviour_text = f"{behaviour_count} of {item_count} quotes describe real past behaviour; the rest are opinions."

        reasons = [
            f"Backed by {interviewee_count} of {total_interviewee_count} interviewees ({', '.join(segment_names) or 'no segment'}).",
            behaviour_text
        ]
        if led_count:
            reasons.append(f"{led_count} of {item_count} quotes {'answers' if led_count == 1 else 'answer'} leading or hypothetical questions.")
        if counter_items:
            item_text = "1 item" if len(counter_items) == 1 else f"{len(counter_items)} items"
            interviewee_text = "1 interviewee" if counter_interviewee_count == 1 else f"{counter_interviewee_count} interviewees"
            verb_text = "points" if len(counter_items) == 1 else "point"
            reasons.append(f"{item_text} from {interviewee_text} {verb_text} the other way.")
        else:
            reasons.append("No counter-evidence was found.")

        flags = []
        if interviewee_count < parameters["minimum_interviewees_for_moderate"]:
            flags.append(f"Thin evidence: only {interviewee_count} interviewee{'s' if interviewee_count != 1 else ''}.")
        if len(segment_names) == 1 and total_segment_count > 1:
            flags.append(f"Only one segment: {segment_names[0]}.")
        if behaviour_share < 0.5:
            flags.append("Mostly opinions rather than past behaviour.")
        if led_share >= 0.5:
            flags.append("Mostly answers to leading questions.")
        if counter_interviewee_count >= parameters["counter_interviewees_for_flag"]:
            flags.append(f"Contradicted by {counter_interviewee_count} interviewees.")

        return schemas.ThemeAssessment(
            strength = strength,
            interviewee_count = interviewee_count,
            total_interviewee_count = total_interviewee_count,
            segment_names = segment_names,
            behaviour_share = round(behaviour_share, 3),
            led_share = round(led_share, 3),
            counter_evidence_count = len(counter_items),
            counter_interviewee_count = counter_interviewee_count,
            reasons = reasons,
            flags = flags
        )
