"""
A stand-in language-model client that answers each step from the prompt itself.

The fake makes the pipeline testable without an API key. Its replies are
deliberately imperfect: every extraction includes one invented quote and one
quote taken from the interviewer, and the grouping and counter-evidence replies
include unknown and misplaced identifiers, so that the deterministic checks
after each step are exercised.
"""

import pathlib
import re
from typing import List, Optional

from evidence_ledger import language_model
from evidence_ledger import schemas


SAMPLE_DIRECTORY = pathlib.Path(__file__).resolve().parent.parent / "data" / "sample_interviews"

TRANSCRIPT_LINE_PATTERN = re.compile(r"^\[(T\d+)\] (Interviewer|Interviewee): (.*)$")
QUESTION_LINE_PATTERN = re.compile(r"^\[(\d+-T\d+)\] (.*)$")
EVIDENCE_LINE_PATTERN = re.compile(r"^(E\d{3}) \| ")
THEME_LINE_PATTERN = re.compile(r"^(THEME-\d+): .*Evidence in this theme: (.*)$")
BELIEF_LINE_PATTERN = re.compile(r"^(B\d+): ")
BELIEF_THEME_LINE_PATTERN = re.compile(r"^(THEME-\d+) \(")
TARGET_LINE_PATTERN = re.compile(r"^((?:THEME-\d+)|(?:B\d+)): ")
PLANNED_QUESTION_LINE_PATTERN = re.compile(r"^(\d+)\. (.*)$")
INVENTED_QUOTE = "This sentence never appears anywhere in the interview at all."
NON_PROBLEM_PATTERN = r"pay on time|not a big problem|never had a late payment|not what keeps me up"
COMMITMENT_PATTERN = r"introduce you|send you my|my email is|call me on"
COMPLIMENT_PATTERN = r"sounds useful|nice idea|i'd pay for that"



class FakeLanguageModelClient:

    def __init__(self, failing_steps: Optional[List[str]] = None, is_grouping_incomplete: bool = False):
        """
        Initialise the fake client.

        Parameters
        ----------
        failing_steps : list of str, optional
            Step kinds, such as ``"grouping"``, that raise a ``LanguageModelError``.
        is_grouping_incomplete : bool, optional
            Whether the grouping reply leaves the needs and spending items out,
            as weaker models sometimes do.
        """

        self.failing_steps = set(failing_steps or [])
        self.is_grouping_incomplete = is_grouping_incomplete
        self.trace = []
        self.called_steps = []


    def complete_json(
            self,
            step_name: str,
            system_prompt: str,
            user_prompt: str,
            reply_model: type
    ):

        self.called_steps.append(step_name)
        step_kind = step_name.split(":")[0]

        if step_kind in self.failing_steps:
            raise language_model.LanguageModelError(f"simulated failure in the {step_kind} step")

        reply_builders = {
            "extraction": self.__reply_to_extraction,
            "leading_questions": self.__reply_to_leading_questions,
            "grouping": self.__reply_to_grouping,
            "regrouping": self.__reply_to_regrouping,
            "counter_evidence": self.__reply_to_counter_evidence,
            "belief_check": self.__reply_to_belief_check,
            "next_questions": self.__reply_to_next_questions,
            "question_check": self.__reply_to_question_check
        }
        reply_data = reply_builders[step_kind](user_prompt = user_prompt)

        self.trace.append(
            schemas.TraceEntry(
                step_name = step_name,
                model_name = "fake-model",
                prompt_tokens = len(user_prompt) // 4,
                completion_tokens = 50,
                seconds = 0.0,
                attempt_count = 1,
                is_cache_hit = False
            )
        )
        return reply_model.model_validate(reply_data)


    def __reply_to_extraction(self, user_prompt: str) -> dict:

        transcript_turns = [TRANSCRIPT_LINE_PATTERN.match(line).groups() for line in user_prompt.split("\n") if TRANSCRIPT_LINE_PATTERN.match(line)]
        interviewee_turns = [(turn_identifier, text) for turn_identifier, speaker, text in transcript_turns if speaker == "Interviewee"]
        interviewer_turns = [(turn_identifier, text) for turn_identifier, speaker, text in transcript_turns if speaker == "Interviewer"]

        # the deliberately wrong items come first so that the item limit never cuts them off
        items = []
        if interviewee_turns:
            items.append({"kind": "pain", "signal": "behaviour", "summary": "Invented statement.", "quote": INVENTED_QUOTE, "turn_identifier": interviewee_turns[0][0]})
        if interviewee_turns and interviewer_turns:
            items.append(
                {"kind": "pain", "signal": "opinion", "summary": "The interviewer's words.", "quote": " ".join(interviewer_turns[0][1].split()[:8]), "turn_identifier": interviewee_turns[0][0]}
            )

        # statements that deny a problem are reported as "non-problem", and commitments and compliments in other spellings some models use
        for turn_identifier, text in interviewee_turns:
            for sentence in re.split(r"(?<=[.?!])\s+", text):
                if re.search(NON_PROBLEM_PATTERN, sentence, flags = re.IGNORECASE):
                    items.append({"kind": "non-problem", "signal": "behaviour", "summary": "Not a problem for them.", "quote": sentence, "turn_identifier": turn_identifier})
                elif re.search(COMMITMENT_PATTERN, sentence, flags = re.IGNORECASE) and len(sentence.split()) >= 6:
                    items.append({"kind": "Commitments", "signal": "behaviour", "summary": "Offers something real.", "quote": sentence, "turn_identifier": turn_identifier})
                elif re.search(COMPLIMENT_PATTERN, sentence, flags = re.IGNORECASE) and len(sentence.split()) >= 6:
                    items.append({"kind": "praise", "signal": "opinion", "summary": "Praises the idea.", "quote": sentence, "turn_identifier": turn_identifier})

        for turn_identifier, text in interviewee_turns:
            first_sentence = re.split(r"(?<=[.?!])\s+", text)[0]
            quote = first_sentence if len(first_sentence.split()) >= 6 else text
            lowered_quote = quote.lower()

            if re.search(r"late|terrible|stress|hate|lost|worst|problem|dread|wait", lowered_quote):
                kind = "pain"
            elif re.search(r"\bi (use|ask|send|have|make|look|started|check|switched)\b", lowered_quote):
                kind = "workaround"
            elif re.search(r"\b(pay|paid|euros|pounds|fees|month)\b", lowered_quote):
                kind = "spending"
            else:
                kind = "need"

            signal = "opinion" if re.search(r"\b(would|maybe|probably|sure|i think)\b", lowered_quote) else "Behavior"
            items.append({"kind": kind.upper(), "signal": signal, "summary": quote[:60], "quote": quote, "turn_identifier": f"[{turn_identifier}]"})

        return {"items": items}


    def __reply_to_leading_questions(self, user_prompt: str) -> dict:

        flags = [{"question_identifier": "99-T99", "reason": "Unknown question.", "neutral_rewrite": "Unused."}]
        for line in user_prompt.split("\n"):
            question_match = QUESTION_LINE_PATTERN.match(line)
            if not question_match:
                continue
            if re.search(r"Wouldn't|Would you use", question_match.group(2)):
                flags.append(
                    {
                        "question_identifier": question_match.group(1).lower(),
                        "issue": "Leading",
                        "reason": "Suggests the hoped-for answer.",
                        "neutral_rewrite": "What did you do the last time this happened?"
                    }
                )
            elif re.search(r"I'm building", question_match.group(2)):
                flags.append(
                    {
                        "question_identifier": question_match.group(1),
                        "issue": "pitch",
                        "reason": "Describes the idea first.",
                        "neutral_rewrite": "How do you find clients and get paid?"
                    }
                )

        return {"leading_questions": flags}


    def __reply_to_question_check(self, user_prompt: str) -> dict:

        questions = []
        belief_questions = []
        for line in user_prompt.split("\n"):
            belief_match = BELIEF_LINE_PATTERN.match(line)
            if belief_match:
                belief_questions.append({"belief_identifier": belief_match.group(1), "question": "Walk me through the last time you dealt with this. What happened?"})
                continue

            question_match = PLANNED_QUESTION_LINE_PATTERN.match(line)
            if not question_match:
                continue

            question_text = question_match.group(2)
            if question_text.startswith("Wouldn't"):
                issue, topic = "leading", "opinion"
            elif re.search(r"would you|how much would", question_text, flags = re.IGNORECASE):
                issue, topic = "Hypothetical", "future"
            else:
                issue, topic = "none", "past_behaviour" if "last time" in question_text else "current practice"

            questions.append(
                {
                    "question_number": int(question_match.group(1)),
                    "issue": issue,
                    "topic": topic,
                    "reason": "" if issue == "none" else "Not about real experience.",
                    "neutral_rewrite": "" if issue == "none" else "What did you do the last time this happened?",
                    "belief_identifiers": ["B1"] if "last time" in question_text else []
                }
            )

        # one suggestion is itself hypothetical, so that the screening of suggestions is exercised
        belief_questions.append({"belief_identifier": "B2", "question": "Would you pay for automatic reminders?"})
        questions.append({"question_number": 99, "issue": "none", "topic": "other", "reason": "", "neutral_rewrite": "", "belief_identifiers": []})

        return {"questions": questions, "belief_questions": belief_questions}


    def __reply_to_grouping(self, user_prompt: str) -> dict:

        identifiers_by_group = {"pain": [], "workaround": [], "other": []}
        for line in user_prompt.split("\n"):
            if not EVIDENCE_LINE_PATTERN.match(line):
                continue
            line_parts = line.split(" | ")
            group_name = line_parts[3] if line_parts[3] in ("pain", "workaround") else "other"
            identifiers_by_group[group_name].append(line_parts[0])

        first_identifier = identifiers_by_group["pain"][0]
        themes = [
            {"title": "Payment problems", "description": "Problems with getting paid.", "evidence_identifiers": identifiers_by_group["pain"] + ["E999"]},
            {"title": "Current workarounds", "description": "What people do today.", "evidence_identifiers": identifiers_by_group["workaround"] + [first_identifier]},
            {"title": "Other statements", "description": "Needs and spending.", "evidence_identifiers": identifiers_by_group["other"]},
            {"title": "Empty theme", "description": "Nothing valid in it.", "evidence_identifiers": ["E997"]}
        ]
        if self.is_grouping_incomplete:
            themes = [theme for theme in themes if theme["title"] != "Other statements"]

        return {"themes": themes}


    def __reply_to_regrouping(self, user_prompt: str) -> dict:

        theme_identifiers = re.findall(r"^(THEME-\d+): ", user_prompt, flags = re.MULTILINE)
        left_out_identifiers = [EVIDENCE_LINE_PATTERN.match(line).group(1) for line in user_prompt.split("\n") if EVIDENCE_LINE_PATTERN.match(line)]

        # half go to an existing theme, the rest form a new theme, and one unknown identifier is thrown in
        half = len(left_out_identifiers) // 2
        return {
            "assignments": [{"evidence_identifier": identifier, "theme_identifier": theme_identifiers[0]} for identifier in left_out_identifiers[:half]]
            + [{"evidence_identifier": "E996", "theme_identifier": theme_identifiers[0]}],
            "new_themes": [{"title": "Needs and spending", "description": "What people want and pay for.", "evidence_identifiers": left_out_identifiers[half:]}]
        }


    def __reply_to_counter_evidence(self, user_prompt: str) -> dict:

        all_identifiers = [EVIDENCE_LINE_PATTERN.match(line).group(1) for line in user_prompt.split("\n") if EVIDENCE_LINE_PATTERN.match(line)]

        theme_replies = []
        for line in user_prompt.split("\n"):
            theme_match = THEME_LINE_PATTERN.match(line)
            if not theme_match:
                continue
            own_identifiers = [identifier.strip() for identifier in theme_match.group(2).split(",")]
            outside_identifiers = [identifier for identifier in all_identifiers if identifier not in own_identifiers]
            counter_links = [{"evidence_identifier": identifier, "reason": "Points the other way."} for identifier in outside_identifiers[:2]]
            counter_links.append({"evidence_identifier": own_identifiers[0], "reason": "Belongs to the theme itself."})
            counter_links.append({"evidence_identifier": "E998", "reason": "Unknown item."})
            theme_replies.append({"theme_identifier": theme_match.group(1).lower(), "counter_evidence": counter_links})

        return {"themes": theme_replies}


    def __reply_to_belief_check(self, user_prompt: str) -> dict:

        belief_identifiers = [BELIEF_LINE_PATTERN.match(line).group(1) for line in user_prompt.split("\n") if BELIEF_LINE_PATTERN.match(line)]
        theme_identifiers = [BELIEF_THEME_LINE_PATTERN.match(line).group(1) for line in user_prompt.split("\n") if BELIEF_THEME_LINE_PATTERN.match(line)]

        mapping_rules = {
            "B1": (["THEME-1"], ["THEME-2"]),
            "B2": ([], ["THEME-3"]),
            "B3": ([], []),
            "B4": (["THEME-1"], ["THEME-1"]),
            "B5": (["THEME-2"], [])
        }

        beliefs = []
        for belief_identifier in belief_identifiers:
            supporting, contradicting = mapping_rules.get(belief_identifier, ([], []))
            beliefs.append(
                {
                    "belief_identifier": belief_identifier,
                    "supporting_theme_identifiers": [identifier for identifier in supporting if identifier in theme_identifiers],
                    "contradicting_theme_identifiers": [identifier for identifier in contradicting if identifier in theme_identifiers],
                    "explanation": f"Fake explanation for {belief_identifier}."
                }
            )

        return {"beliefs": beliefs}


    def __reply_to_next_questions(self, user_prompt: str) -> dict:

        questions = []
        for line in user_prompt.split("\n"):
            target_match = TARGET_LINE_PATTERN.match(line)
            if not target_match:
                continue
            questions.append({"target_identifier": target_match.group(1), "question": "Tell me about the last time a client paid you late. What did you do?"})
            questions.append({"target_identifier": target_match.group(1), "question": "Would you use a tool that sends reminders for you?"})

        return {"questions": questions}
