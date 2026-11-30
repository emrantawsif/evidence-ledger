# Human judgment by design

The agent reads and sorts the interviews, and the founder makes every decision that matters. This page lists who does what, and why we split the work this way.

## What the agent does

| Step | Who | What happens |
|---|---|---|
| Remove personal data | Code | Names, e-mail addresses, phone numbers and links are replaced before any model step. |
| Extract evidence | Language model | Pains, workarounds, needs, spending and "not a problem for me" statements are pulled from each interview, each with an exact quote, and labelled as past behaviour or opinion. |
| Verify quotes | Code | Every quote is checked word for word against the transcript. Invented quotes, and words that were really the interviewer's, are excluded, with the reason shown. |
| Review the interviewer | Language model and fixed rules | Leading or hypothetical questions are flagged ("Wouldn't it be great if...?", "Would you pay...?"). Answers to them count as weaker evidence. |
| Propose themes | Language model, checked by code | Verified quotes are grouped into themes. Code rejects unknown and duplicate items. |
| Search for counter-evidence | Language model | Quotes from other interviews that contradict a theme are listed next to it. |
| Rate strength | Code | Fixed rules count people, past behaviour against opinion, answers to leading questions and counter-evidence. No language model takes part. |
| Compare beliefs (after the review) | Language model, then a rule | The model maps each belief to the themes. A rule turns that into a verdict, and weak themes alone can never settle a belief. |
| Suggest next questions | Language model, screened by rules | Neutral questions for the next round. Any suggestion that is itself leading is dropped. |

## What the founder decides

1. What they believe, before anything is analysed (checkpoint 1). The beliefs are time-stamped and locked, and the analysis cannot start until they are recorded.
2. What happens to each theme (checkpoint 2): accept, merge into another theme, reword, reject, or ask for more evidence. No option is pre-selected.
3. Whether to build the report while some themes are still undecided. By default, the report waits until every theme has a decision.
4. What to do next. The report never recommends building, pivoting or stopping. It shows the evidence and the founder's own decisions.

The agent takes no outside action. It sends no e-mails, posts nothing and contacts no one.

## Why we split the work this way

- Beliefs are recorded first to counter confirmation bias. A founder who writes down expectations before seeing results cannot quietly adjust them afterwards, and because the analysis steps never see the beliefs, they cannot be steered towards the answer the founder hopes for.
- There is no default decision, because a pre-selected "accept" invites rubber-stamping.
- Each theme shows the actual quotes, the counter-evidence and any warnings, so the founder judges the evidence and not the model's wording.
- Fixed rules, not the model, rate strength. The rules are simple and visible, so a founder who disagrees can see exactly why a theme was called weak.
- When no counter-evidence is found, the app says so and does not present the theme as confirmed.
- The questions the agent suggests for the next round are screened with the same rules it applies to the founder's own questions.

## What the founder gets out of it

After a run, the founder can see:

- which of their beliefs the evidence supports, contradicts or leaves open;
- which conclusions rest on opinions, or on answers to leading questions;
- which questions to ask in the next round, and how to phrase them neutrally.
