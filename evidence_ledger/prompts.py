"""
Instructions and prompt builders for each language-model step.

The analysis steps (extraction, interview quality, grouping and
counter-evidence) never see the founder's beliefs or venture idea, so they
cannot be steered towards the answer the founder hopes for. Only the belief
check, which runs after the analysis, compares the beliefs with the themes.
The question check before the interviews does see the beliefs, because its
job is to make sure the planned questions test them; it never reads an
interview.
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
   - "spending": money or time the interviewee already spends today, such as a named tool, fee or amount. A guess about what they would pay is not spending.
   - "non_problem": the interviewee says a problem does not affect them, is minor for them, or is already solved for them (for example "most of my clients pay on time"). Always extract these when they exist: they matter as much as pains.
   - "commitment": the interviewee gives or agrees to something real during the interview: a follow-up meeting, an introduction to another person, a document or data, trying a prototype, a payment or a pre-order. An invitation to get in touch only if something gets built later ("call me if you ever build it") is a promise, not a commitment. Always extract these when they exist.
   - "compliment": praise for an idea, or a promise, guess or condition about future use or payment, for example "sounds useful", "I'd pay for that", "maybe five euros a month" or "if it did X, I'd pay for it". Always extract these when they exist, so that the founder sees them apart from real evidence.
5. "signal" is "behaviour" if the quote describes something that actually happened or that the interviewee actually does; a commitment is always "behaviour". It is "opinion" if the quote is a view, a wish, a prediction, a generalisation about other people, or an answer to a hypothetical question; a compliment is always "opinion".
6. "summary" restates the quote neutrally in at most 15 words, without adding interpretation.
7. Return at most {maximum_items} items, choosing the most informative ones. Skip greetings and small talk.

Reply with a JSON object only, in exactly this structure:
{"items": [{"kind": "pain", "signal": "behaviour", "summary": "...", "quote": "...", "turn_identifier": "T04"}]}"""


LEADING_QUESTION_SYSTEM_PROMPT = """You review the interviewer's turns in customer-discovery interviews, following good practice for talking to customers.

Flag a turn if it:
- suggests the answer it hopes for, for example "Wouldn't it be great if...?", "...right?" or "Don't you think...?" (issue "leading");
- asks the interviewee to predict future behaviour, imagine a product or name a price, for example "Would you use...?", "How much would you pay...?" or "If there were a tool..." (issue "hypothetical");
- describes the founder's idea or product instead of asking about the interviewee's experience (issue "pitch"). Use "pitch" only when the turn itself describes the idea; a short follow-up question after a pitch is judged on its own words.

Do not flag neutral, open questions about past experience or current behaviour, polite small talk or thanks. Do not flag a request for a follow-up, an introduction or another next step: asking for a commitment is good practice.

For each flagged turn give:
- "question_identifier": the identifier shown in square brackets, such as "04-T09";
- "issue": "leading", "hypothetical" or "pitch";
- "reason": at most 15 words;
- "neutral_rewrite": an open question about past behaviour that avoids the bias.

Reply with a JSON object only, in exactly this structure:
{"leading_questions": [{"question_identifier": "04-T09", "issue": "leading", "reason": "...", "neutral_rewrite": "..."}]}
If no turn needs flagging, reply {"leading_questions": []}."""


QUESTION_REVIEW_SYSTEM_PROMPT = """You help a founder prepare customer-discovery interviews by checking the questions they plan to ask, before any interview takes place.

For each numbered question give:
- "question_number": the number shown;
- "issue": the main problem, one of:
  - "leading": suggests the answer the founder hopes for;
  - "hypothetical": asks the interviewee to predict future behaviour, imagine a product or name a price, for example "Would you use...?" or "How much would you pay...?";
  - "pitch": describes the founder's idea instead of asking about the interviewee's experience;
  - "double": asks about two different things at once; a short follow-up such as "and why?" does not make a question double;
  - "closed": invites a plain yes or no where an open question would teach more;
  - "vague": too general to get a specific answer;
  - "none": an open question about the interviewee's real experience;
- "topic": what the question asks about, one of "past_behaviour" (specific past events), "current_practice" (what they do or use today), "spending" (money or time they spend now), "context" (their work, goals and situation), "opinion" (views and feelings), "future" (predictions and hypotheticals) or "other";
- "reason": at most 15 words, or an empty string for "none";
- "neutral_rewrite": for any issue other than "none", one open question about a specific past event or about current practice that keeps the intent; otherwise an empty string;
- "belief_identifiers": the beliefs this question would test without leading, such as ["B1"], or an empty list.

Then, for every belief, suggest one open question about a specific past event or current practice that would test it without leading, in "belief_questions".

Rules:
1. Judge each question as written, not as the founder might have meant it.
2. Every question you suggest asks about one thing only, and never pitches, leads, or asks about feelings, the future or a price someone would pay.

Reply with a JSON object only, in exactly this structure:
{"questions": [{"question_number": 1, "issue": "none", "topic": "past_behaviour", "reason": "", "neutral_rewrite": "", "belief_identifiers": ["B1"]}], "belief_questions": [{"belief_identifier": "B1", "question": "..."}]}"""


GROUPING_SYSTEM_PROMPT = """You help an early-stage founder make sense of verified evidence from customer interviews.

Group the evidence items into themes the founder can act on.

Rules:
1. Each theme states one finding about the customers, not a solution or a feature idea.
2. "title": at most 10 words. "description": at most 30 words, neutral and without exaggeration.
3. Every item in a theme must directly support that theme's title on its own. If an item only fits loosely, it belongs in another theme.
4. Keep problems and practices apart: a theme about a problem contains "pain" items; what people do today ("workaround") and what they pay ("spending") form their own themes, unless an item explicitly describes reacting to that exact problem.
5. "non_problem" items never go into a theme about the problem they deny. Group them into their own theme, for example "Some freelancers are rarely paid late".
6. Put every evidence item into exactly one theme, using the identifiers given (such as "E007"). Never invent identifiers.
7. Create between {minimum_themes} and {maximum_themes} themes. Do not merge different problems only to reduce the number of themes.

Reply with a JSON object only, in exactly this structure:
{"themes": [{"title": "...", "description": "...", "evidence_identifiers": ["E001", "E004"]}]}"""


REGROUPING_SYSTEM_PROMPT = """You help an early-stage founder make sense of verified evidence from customer interviews. Themes have already been formed, but some evidence items were left out.

Place each left-out item:
- into the existing theme whose title it directly supports, by giving that theme's identifier; or
- into a new theme, if at least two left-out items share a finding that no existing theme covers.

Rules:
1. Use only the identifiers given. Never invent identifiers.
2. "non_problem" items never go into a theme about the problem they deny.
3. A new theme states one finding about the customers: "title" at most 10 words, "description" at most 30 words.
4. Leave an item out only if it fits no existing theme and no new theme.

Reply with a JSON object only, in exactly this structure:
{"assignments": [{"evidence_identifier": "E012", "theme_identifier": "THEME-2"}], "new_themes": [{"title": "...", "description": "...", "evidence_identifiers": ["E031", "E044"]}]}"""


COUNTER_EVIDENCE_SYSTEM_PROMPT = """You act as a sceptical reviewer for an early-stage founder.

For each theme, find evidence items outside that theme that directly contradict or limit its claim. Counter-evidence is one of:
- the claimed problem does not occur, or is minor, for that interviewee (items of kind "non_problem" about the same problem are the clearest case);
- the interviewee attributes the same outcome to a different cause;
- an existing solution already works well for that interviewee;
- the interviewee explicitly would not pay for, or would not use, what the theme implies.

Rules:
1. Cite only identifiers from the evidence list, and never an item that already belongs to the theme.
2. "reason": at most 20 words, stating the contradiction plainly.
3. Be strict. An item that adds nuance, describes a related practice, or is merely about something else is not counter-evidence. Most themes have between zero and three counter-evidence items.
4. If nothing contradicts a theme, give it an empty list.

Reply with a JSON object only, in exactly this structure:
{"themes": [{"theme_identifier": "THEME-1", "counter_evidence": [{"evidence_identifier": "E012", "reason": "..."}]}]}"""


BELIEF_MAPPING_SYSTEM_PROMPT = """A founder wrote down beliefs before seeing any analysis of their customer interviews. Compare each belief with the themes found in the interviews.

Rules:
1. Be strict. A theme supports a belief only if its quotes say essentially what the belief claims. A theme contradicts a belief only if its quotes directly argue against that claim, for example by showing a different main problem, an existing solution that works, or no willingness to pay.
2. A theme about a related topic is neither support nor contradiction. If nobody in the interviews addressed a belief directly, leave both lists empty and say so.
3. Use only the theme identifiers given. A theme may not both support and contradict the same belief.
4. "explanation": at most 35 words, plain and neutral, naming the deciding evidence. Do not flatter the founder.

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



def build_extraction_prompts(
        interview: schemas.Interview,
        maximum_items: int,
        turns: Optional[List[schemas.InterviewTurn]] = None,
        part_description: str = ""
) -> Dict[str, str]:
    """
    Build the prompts that extract evidence from one interview, or from one part of a long one.

    Parameters
    ----------
    interview : Interview
        The scrubbed interview.
    maximum_items : int
        The largest number of evidence items to request.
    turns : list of InterviewTurn, optional
        The turns to show, when a long interview is read in parts. All turns
        are shown if omitted.
    part_description : str, optional
        A note such as "part 2 of 3", shown with the transcript.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    transcript_lines = [
        f"[{turn.turn_identifier}] {turn.speaker_role.capitalize()}: {turn.text}"
        for turn in (turns if turns is not None else interview.turns)
    ]
    transcript_heading = f"Transcript ({part_description}):" if part_description else "Transcript:"
    user_prompt = (
        f"Interview {interview.interview_identifier}. Segment: {interview.segment}. "
        f"Role: {interview.role}. Experience: {interview.experience}.\n\n"
        f"{transcript_heading}\n" + "\n".join(transcript_lines)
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
        "user_prompt": "Interviewer turns:\n" + "\n".join(question_lines)
    }



def build_question_review_prompts(question_texts: List[str], beliefs: List[schemas.Belief]) -> Dict[str, str]:
    """
    Build the prompts that check a founder's planned interview questions.

    Parameters
    ----------
    question_texts : list of str
        The planned questions, in order; they are numbered from 1.
    beliefs : list of Belief
        The founder's beliefs, which the questions should test without leading.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    belief_lines = [f"{belief.belief_identifier}: {belief.text}" for belief in beliefs] or ["None recorded."]
    question_lines = [f"{question_number}. {question_text}" for question_number, question_text in enumerate(question_texts, start = 1)]

    return {
        "system_prompt": QUESTION_REVIEW_SYSTEM_PROMPT,
        "user_prompt": "Beliefs:\n" + "\n".join(belief_lines) + "\n\nPlanned questions:\n" + "\n".join(question_lines)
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



def build_regrouping_prompts(
        themes: List[schemas.Theme],
        left_out_items: Iterable[schemas.EvidenceItem]
) -> Dict[str, str]:
    """
    Build the prompts that place evidence the grouping step left out.

    Parameters
    ----------
    themes : list of Theme
        The themes formed so far.
    left_out_items : iterable of EvidenceItem
        The verified evidence that is in no theme.

    Returns
    -------
    dict of str to str
        The ``system_prompt`` and ``user_prompt``.
    """

    theme_lines = [f"{theme.theme_identifier}: {theme.title}. {theme.description}" for theme in themes]
    user_prompt = (
        "Existing themes:\n" + "\n".join(theme_lines)
        + "\n\nLeft-out evidence items:\n" + "\n".join(format_evidence_line(evidence_item) for evidence_item in left_out_items)
    )

    return {"system_prompt": REGROUPING_SYSTEM_PROMPT, "user_prompt": user_prompt}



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
