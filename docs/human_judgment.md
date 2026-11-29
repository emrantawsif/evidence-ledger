# Human judgment by design

Evidence Ledger is built on one rule: **the agent does the reading, the founder makes the calls.** This page sets out what each side does and why.

## What the agent does

| Step | Who | What happens |
|---|---|---|
| Remove personal data | Code | Names, e-mail addresses, phone numbers and links are replaced before any AI step. |
| Extract evidence | Language model | Pains, workarounds, needs and spending are pulled from each interview, each with an exact quote, and labelled as past behaviour or opinion. |
| Verify quotes | Code | Every quote is checked word for word against the transcript. Invented quotes, and words that were really the interviewer's, are excluded, with the reason shown. |
| Review the interviewer | Language model and fixed rules | Leading or hypothetical questions are flagged ("Wouldn't it be great if...?", "Would you pay...?"). Answers to them count as weaker evidence. |
| Propose themes | Language model, checked by code | Verified evidence is grouped into themes. Code rejects unknown and duplicate items. |
| Argue against each theme | Language model | Counter-evidence from other interviews is listed next to every theme. |
| Rate strength | Code | Explicit rules count people, past behaviour against opinion, answers to leading questions and counter-evidence. No language model takes part. |
| Compare beliefs (after the review) | Language model, then a rule | The model maps each belief to the themes. A rule turns that into a verdict, and weak themes alone can never settle a belief. |
| Suggest next questions | Language model, screened by rules | Neutral questions for the next round. Any suggestion that is itself leading is dropped. |

## What the founder decides

1. **What they believe, before anything is analysed (checkpoint 1).** The beliefs are time-stamped and locked. The analysis cannot start until they are recorded.
2. **Every theme (checkpoint 2):** accept, merge into another theme, reword, reject, or ask for more evidence. No option is pre-selected.
3. **Whether to build the report with undecided themes.** By default the report waits until every theme has a decision.
4. **What to do next.** The report never recommends building, pivoting or stopping. It shows the evidence and the founder's own decisions.

The agent takes no outside action: it sends no e-mails, posts nothing and contacts no one.

## Why the work is split this way

- **Beliefs first, against confirmation bias.** A founder who writes down expectations before seeing results can no longer quietly adjust them afterwards. The analysis steps never see the beliefs, so they cannot be steered towards the answer the founder hopes for.
- **No default decision.** A pre-selected "accept" invites rubber-stamping. Every theme needs an active choice.
- **Evidence before summaries.** Each theme shows the actual quotes, the counter-evidence and the warnings, so the founder judges the evidence rather than the AI's wording.
- **Rules, not the model, rate strength.** The rule is visible and simple. A founder who disagrees with it can see exactly why a theme was called weak.
- **Unchallenged is not proven.** When no counter-evidence is found, the app says "unchallenged, not proven" instead of presenting the theme as confirmed.
- **The agent applies its own standards to itself.** The questions it suggests for the next round are screened with the same rules it uses on the founder's questions.

## How this strengthens critical thinking

The founder leaves with more than a summary. They see:

- which of their beliefs the evidence supports, contradicts or leaves open;
- which conclusions rest on opinions or on answers they led the interviewee to;
- how to ask better questions next time.
