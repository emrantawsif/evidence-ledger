# Human judgment by design

The agent reads and sorts the interviews, and the founder makes every decision that matters. This page lists who does what, and why we split the work this way.

## Before the interviews

The founder can check the questions they plan to ask. They paste their interview guide and, optionally, the beliefs the interviews should test.

- A language model and fixed rules flag questions that suggest the answer, ask about the future or a price, pitch the idea, ask two things at once or invite a plain yes or no. Each flagged question gets a neutral version.
- The app counts how many questions ask about specific past events, about what people do today and about what they already spend, and says when one of these is missing.
- For each belief that no sound question tests, the app suggests one that would test it without leading.

The founder decides which suggestions to take. The app offers a revised list to copy, and the founder edits it in their own words.

## What the agent does after the interviews

| Step | Who | What happens |
|---|---|---|
| Read the transcripts | Code | Zoom, Teams and Google Meet caption files, Otter exports, Word documents and plain "Name: text" transcripts are split into speaker turns. The founder says which speaker is the interviewer and which customer group each interviewee belongs to. |
| Remove personal data | Code | All speakers' names, other names the founder lists, e-mail addresses, phone numbers and links are replaced before any model step. |
| Extract evidence | Language model | Pains, workarounds, needs, spending and "not a problem for me" statements are pulled from each interview, each with an exact quote and labelled as past behaviour or opinion. Commitments (a follow-up, an introduction, a document, money) and compliments or promises are pulled out separately. Long interviews are read in parts. |
| Verify quotes | Code | Every quote is checked word for word against the transcript. Invented quotes, and words that were really the interviewer's, are excluded, with the reason shown. |
| Review the interviewer | Language model and fixed rules | Leading and hypothetical questions, and turns that pitch the idea, are flagged. Answers to them count as weaker evidence. |
| Count how the interviews went | Code | For each interview: the interviewer's share of the words, the number of questions, whether the idea was described in the first half, and long statements by the interviewer. |
| Propose themes | Language model, checked by code | Verified quotes about problems are grouped into themes. Commitments and compliments are kept out, because they are about the idea, not the customers. Code rejects unknown and duplicate items. |
| Search for counter-evidence | Language model | Quotes from other interviews that contradict a theme are listed next to it. |
| Rate strength | Code | Fixed rules count people, past behaviour against opinion, answers to leading questions and counter-evidence. No language model takes part. |
| Break the evidence down by customer group | Code | For each theme and group: how many interviewees back it and how many point the other way. Groups with too few interviews and themes that rest on one group are pointed out. |
| Compare beliefs (after the theme decisions) | Language model, then a rule | The model maps each belief to the themes. A rule turns that into a verdict, and weak themes alone can never settle a belief. |
| Suggest next questions | Language model, screened by rules | Neutral questions for the next round. Any suggestion that is itself leading is dropped. |
| List the options for the next step | Code | Five possible next steps, each with the evidence that speaks for and against it. No option is recommended. |

## What the founder decides

1. What they believe, before anything is analysed (checkpoint 1). The beliefs are time-stamped and locked, and the analysis cannot start until they are recorded.
2. What happens to each theme (checkpoint 2): accept, merge into another theme, reword, reject, or ask for more evidence. No option is pre-selected.
3. What to do next (checkpoint 3): continue with the idea, focus on one customer group, change the problem, run another round of interviews, or stop. The founder must write down why. The decision and the reason are time-stamped, and the report shows the evidence the founder saw for and against the chosen option.
4. For uploaded transcripts: who the interviewer is and which customer group each interviewee belongs to.

The agent takes no outside action. It sends no e-mails, posts nothing and contacts no one.

## Why we split the work this way

- Beliefs are recorded first to counter confirmation bias. A founder who writes down expectations before seeing results cannot quietly adjust them afterwards, and because the analysis steps never see the beliefs, they cannot be steered towards the answer the founder hopes for.
- There is no default decision at any checkpoint, because a pre-selected answer invites rubber-stamping. The five options at checkpoint 3 always appear in the same order, so the order does not suggest an answer either.
- At checkpoint 3 the agent lists evidence but never recommends. Whether to continue, narrow down or stop depends on things the interviews cannot show, such as the founder's time, money and other options.
- The founder has to write a reason for the decision on the idea, so they can later check whether the reasoning held up.
- Commitments are shown apart from compliments. "That sounds useful" or "I'd pay for that" costs the interviewee nothing, and counting it as demand is a common mistake in customer interviews.
- Each theme shows the actual quotes, the counter-evidence and any warnings, so the founder judges the evidence and not the model's wording.
- Fixed rules, not the model, rate strength. The rules are simple and visible, so a founder who disagrees can see exactly why a theme was called weak.
- When no counter-evidence is found, the app says so and does not present the theme as confirmed.
- The questions the agent suggests, before and after the interviews, are screened with the same rules it applies to the founder's own questions.

## What the founder gets out of it

After a run, the founder can see:

- which of their beliefs the evidence supports, contradicts or leaves open;
- which customer groups have the problem, and which group to interview next;
- who made a real commitment, and which praise was only polite;
- which conclusions rest on opinions or on answers to leading questions, and how their own interviewing affected that;
- which questions to ask in the next round, and how to phrase them neutrally;
- a one-page summary of what they accepted, expected and decided, to share with a co-founder, a mentor or an investor.
