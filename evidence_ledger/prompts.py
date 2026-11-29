"""
Instructions and prompt builders for each language-model step.

The analysis steps (extraction, interview quality, grouping and
counter-evidence) never see the founder's beliefs or venture idea, so they
cannot be steered towards the answer the founder hopes for. Only the belief
check, which runs after the analysis, compares the beliefs with the themes.
"""

from typing import Dict, Iterable, List, Optional

from evidence_ledger import schemas


EXTRACTION_SYSTEM_PROMPT = """You analyse customer-discovery interviews for an early-stage founder.

Your task: extract evidence from ONE interview, using only the interviewee's own words.

Rules:
1. Use only turns marked "Interviewee". Never quote the interviewer. When an interviewee only agrees with a question ("yes", "I guess so"), that is weak evidence; if you use it, the quote must still be the interviewee's own words.
2. "quote" must be copied exactly from a single interviewee turn: one contiguous passage of 6 to 40 words. Do not paraphrase, shorten with "...", correct the grammar or combine turns.
3. "turn_identifier" is the identifier of the turn the quote comes from, such as "T04".
4. "kind" is one of:
   - "pain": a problem, frustration, cost or risk the interviewee experiences;
   - "workaround": what the interviewee does today to cope;
   - "need": something the interviewee wants, wishes for or says would help;
   - "spending": money or time the interviewee already spends on a solution.
5. "signal" is "behaviour" if the quote describes something that actually happened or that the interviewee actually does. It is "opinion" if the quote is a view, a wish, a prediction, a generalisation about other people, or an answer to a hypothetical question.
6. "summary" restates the quote neutrally in at most 15 words, without adding interpretation.
7. Return at most {maximum_items} items, choosing the most informative ones. Skip greetings and small talk.

Reply with a JSON object only, in exactly this structure:
{"items": [{"kind": "pain", "signal": "behaviour", "summary": "...", "quote": "...", "turn_identifier": "T04"}]}"""


LEADING_QUESTION_SYSTEM_PROMPT = """You review the interviewer's questions in customer-discovery interviews, following good practice for talking to customers.

Flag a question if it:
- suggests the answer it hopes for, for example "Wouldn't it be great if...?", "...right?" or "Don't you think...?";
- asks the interviewee to predict future behaviour or to imagine a product, for example "Would you use...?", "How much would you pay...?" or "If there were a tool...";
- pitches the founder's idea instead of asking about the interviewee's experience.

Do not flag neutral, open questions about past experience or current behaviour, and do not flag polite small talk.

For each flagged question give:
- "question_identifier": the identifier shown in square brackets, such as "04-T09";
- "reason": at most 15 words;
- "neutral_rewrite": an open question about past behaviour that avoids the bias.

Reply with a JSON object only, in exactly this structure:
{"leading_questions": [{"question_identifier": "04-T09", "reason": "...", "neutral_rewrite": "..."}]}
If no question needs flagging, reply {"leading_questions": []}."""


GROUPING_SYSTEM_PROMPT = """You help an early-stage founder make sense of verified evidence from customer interviews.

Group the evidence items into themes the founder can act on.

Rules:
1. Each theme states a finding about the customers, not a solution or a feature idea.
2. "title": at most 10 words. "description": at most 30 words, neutral and without exaggeration.
3. Put every evidence item into exactly one theme, using the identifiers given (such as "E007"). Never invent identifiers.
4. Create between {minimum_themes} and {maximum_themes} themes. Prefer themes backed by several interviewees.
5. Never put an item into a theme it contradicts. Evidence that runs against a finding (for example "my clients pay on time") forms its own theme.
6. Do not merge different problems only to reduce the number of themes.

Reply with a JSON object only, in exactly this structure:
{"themes": [{"title": "...", "description": "...", "evidence_identifiers": ["E001", "E004"]}]}"""


COUNTER_EVIDENCE_SYSTEM_PROMPT = """You act as a sceptical reviewer for an early-stage founder.

For each theme, find evidence items outside that theme that contradict, weaken or limit it. Examples: the problem does not occur for this interviewee, the problem has a different cause, an existing solution already works, or the interviewee would not pay.

Rules:
1. Cite only identifiers from the evidence list, and never an item that already belongs to the theme.
2. "reason": at most 20 words, saying how the item weakens the theme.
3. If nothing contradicts a theme, give it an empty list. Do not stretch: an item that is merely about something else is not counter-evidence.

Reply with a JSON object only, in exactly this structure:
{"themes": [{"theme_identifier": "THEME-1", "counter_evidence": [{"evidence_identifier": "E012", "reason": "..."}]}]}"""


BELIEF_MAPPING_SYSTEM_PROMPT = """A founder wrote down beliefs before seeing any analysis of their customer interviews. Compare each belief with the themes found in the interviews.

Rules:
1. A theme supports a belief only if its evidence directly backs the belief. A theme contradicts a belief if its evidence directly argues against it, for example by showing a different main problem, an existing solution, or no willingness to pay.
2. Use only the theme identifiers given. A theme may not both support and contradict the same belief.
3. "explanation": at most 35 words, plain and neutral, naming the deciding evidence. Do not flatter the founder.
4. If no theme is relevant to a belief, leave both lists empty and say so.

Reply with a JSON object only, in exactly this structure:
{"beliefs": [{"belief_identifier": "B1", "supporting_theme_identifiers": ["THEME-1"], "contradicting_theme_identifiers": [], "explanation": "..."}]}"""


NEXT_QUESTIONS_SYSTEM_PROMPT = """You help a founder prepare the next round of customer-discovery interviews.

For each target, write up to two questions that would test it.

Rules:
1. Ask about specific past behaviour and real examples, for example "Tell me about the last time...", "What did you do when...?" or "How do you handle ... today?".
2. Never pitch a product, never ask hypothetical questions ("Would you...?", "If there were..."), and never suggest the answer.
3. Each question has at most 25 words.

Reply with a JSON object only, in exactly this structure:
{"questions": [{"target_identifier": "THEME-3", "question": "..."}]}"""



def build_extraction_prompts(interview: schemas.Interview, maximum_items: int) -> Dict[str, str]:
    """
    Build the prompts that extract evidence from one interview.

    Parameters
    ----------
    interview : Interview
        The scrubbed interview.
    maximum_items : int
        The largest number of evidence items to request.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    transcript_lines = [
        f"[{turn.turn_identifier}] {turn.speaker_role.capitalize()}: {turn.text}"
        for turn in interview.turns
    ]
    user_prompt = (
        f"Interview {interview.interview_identifier}. Segment: {interview.segment}. "
        f"Role: {interview.role}. Experience: {interview.experience}.\n\n"
        "Transcript:\n" + "\n".join(transcript_lines)
    )

    return {
        "system_prompt": EXTRACTION_SYSTEM_PROMPT.replace("{maximum_items}", str(maximum_items)),
        "user_prompt": user_prompt
    }



def build_leading_question_prompts(interviews: List[schemas.Interview]) -> Dict[str, str]:
    """
    Build the prompts that review every interviewer question for bias.

    Parameters
    ----------
    interviews : list of Interview
        The scrubbed interviews.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    question_lines = [
        f"[{interview.interview_identifier}-{turn.turn_identifier}] {turn.text}"
        for interview in interviews
        for turn in interview.turns
        if turn.speaker_role == "interviewer"
    ]

    return {
        "system_prompt": LEADING_QUESTION_SYSTEM_PROMPT,
        "user_prompt": "Interviewer questions:\n" + "\n".join(question_lines)
    }



def format_evidence_line(evidence_item: schemas.EvidenceItem) -> str:
    """
    Format one evidence item as a single prompt line.
    """

    return (
        f"{evidence_item.evidence_identifier} | {evidence_item.interviewee_label} | {evidence_item.segment} | "
        f"{evidence_item.kind} | {evidence_item.signal} | Summary: {evidence_item.summary} | Quote: \"{evidence_item.quote}\""
    )



def build_grouping_prompts(
        evidence_items: Iterable[schemas.EvidenceItem],
        minimum_themes: int,
        maximum_themes: int
) -> Dict[str, str]:
    """
    Build the prompts that group verified evidence into themes.

    Parameters
    ----------
    evidence_items : iterable of EvidenceItem
        The verified evidence.
    minimum_themes : int
        The smallest number of themes to request.
    maximum_themes : int
        The largest number of themes to request.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    system_prompt = (
        GROUPING_SYSTEM_PROMPT
        .replace("{minimum_themes}", str(minimum_themes))
        .replace("{maximum_themes}", str(maximum_themes))
    )
    user_prompt = "Evidence items:\n" + "\n".join(format_evidence_line(evidence_item) for evidence_item in evidence_items)

    return {"system_prompt": system_prompt, "user_prompt": user_prompt}



def build_counter_evidence_prompts(
        themes: List[schemas.Theme],
        evidence_items: Iterable[schemas.EvidenceItem]
) -> Dict[str, str]:
    """
    Build the prompts that search for evidence against each theme.

    Parameters
    ----------
    themes : list of Theme
        The validated themes.
    evidence_items : iterable of EvidenceItem
        All verified evidence, grouped or not.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    theme_lines = [
        f"{theme.theme_identifier}: {theme.title}. {theme.description} Evidence in this theme: {', '.join(theme.evidence_identifiers)}"
        for theme in themes
    ]
    user_prompt = (
        "Themes:\n" + "\n".join(theme_lines)
        + "\n\nEvidence list:\n" + "\n".join(format_evidence_line(evidence_item) for evidence_item in evidence_items)
    )

    return {"system_prompt": COUNTER_EVIDENCE_SYSTEM_PROMPT, "user_prompt": user_prompt}



def build_belief_mapping_prompts(
        beliefs: List[schemas.Belief],
        themes: List[schemas.Theme],
        evidence_by_identifier: Dict[str, schemas.EvidenceItem],
        quotes_per_theme: int
) -> Dict[str, str]:
    """
    Build the prompts that compare the founder's beliefs with the themes.

    Parameters
    ----------
    beliefs : list of Belief
        The beliefs recorded at the first checkpoint.
    themes : list of Theme
        The themes still under consideration.
    evidence_by_identifier : dict of str to EvidenceItem
        All evidence, for quoting examples.
    quotes_per_theme : int
        How many example quotes to show for each theme.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    belief_lines = [f"{belief.belief_identifier}: {belief.text}" for belief in beliefs]

    theme_blocks = []
    for theme in themes:
        strength_text = theme.assessment.strength if theme.assessment else "not assessed"
        interviewee_text = f"{theme.assessment.interviewee_count} of {theme.assessment.total_interviewee_count} interviewees" if theme.assessment else ""
        example_quotes = [
            f"  - \"{evidence_by_identifier[identifier].quote}\""
            for identifier in theme.evidence_identifiers[:quotes_per_theme]
            if identifier in evidence_by_identifier
        ]
        theme_blocks.append(
            f"{theme.theme_identifier} ({strength_text}; {interviewee_text}): {theme.title}. {theme.description}\n" + "\n".join(example_quotes)
        )

    user_prompt = "Beliefs:\n" + "\n".join(belief_lines) + "\n\nThemes:\n" + "\n".join(theme_blocks)
    return {"system_prompt": BELIEF_MAPPING_SYSTEM_PROMPT, "user_prompt": user_prompt}



def build_next_questions_prompts(target_lines: List[str]) -> Dict[str, str]:
    """
    Build the prompts that suggest questions for the next interview round.

    Parameters
    ----------
    target_lines : list of str
        One line per theme or belief that needs more evidence.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    return {
        "system_prompt": NEXT_QUESTIONS_SYSTEM_PROMPT,
        "user_prompt": "Targets:\n" + "\n".join(target_lines)
    }
