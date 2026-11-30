# Time-Saved Report

## The task

The task is to analyse one round of customer-discovery interviews. The founder needs themes backed by quotes, the evidence against each theme, the results by customer group, notes on how well the interviews were run, a check of what they believed beforehand, and a decision on what to do next.

We measured it on the sample round: 10 interviews with about 2,650 words of conversation, from which the agent extracted and verified 71 quotes. Real 30-minute interviews are several times longer, so the saving on real interviews should be larger than shown here.

## Before: doing it by hand (estimated)

The manual time is our step-by-step estimate, not a timed study. A timed test by a team member is planned, and its results will replace the estimates in this report.

| Step | Assumption | Time |
|---|---|---|
| Read and highlight each transcript | 10 short transcripts of about 265 words, about 3 minutes each, including notes | 30 min |
| Copy the quotes out and tag them (pain, workaround, need, spending, not a problem, commitment, compliment) | 71 quotes at about 45 seconds each | 53 min |
| Cluster the quotes into themes and count the people and customer groups behind each | Affinity mapping of 71 notes | 30 min |
| Look for counter-evidence and check one's own questions for bias | Often skipped in practice | 20 min |
| Write the summary with quotes | One page | 30 min |
| Total | | about 2 h 45 min (range 2 to 3.5 hours) |

## After: with Evidence Ledger

| Step | How it was obtained | Time |
|---|---|---|
| Agent run on 10 interviews, free tier, including rate-limit waits | Measured in our live runs on 30 Nov 2026 | 6.5 to 8 min of machine time, during which the founder can do other work |
| Record beliefs before the run | Estimate | 2 min |
| Look through the results by customer group, the commitments and the interview figures | Estimate | 3 min |
| Review the 8 theme cards and decide on each | Estimate: about 1.5 minutes per theme | 12 min |
| Read the belief verdicts, choose the next step and write down why | Estimate | 5 min |
| Read the one-page summary | Estimate | 2 min |
| Founder's time in total | | about 24 min |

## Time saved

We estimate that the agent saves about 2 hours 20 minutes of the founder's time per round of 10 interviews, roughly 85 %. A discovery phase usually has several rounds, and real transcripts are longer than the sample. The question check before the interviews takes the founder a few minutes and is not counted here.

The run also does checks that a quick manual pass often skips. In the sample run:

- all 71 quotes were found word for word in the transcripts;
- 10 interviewer turns were flagged as leading, hypothetical or a pitch, and the 9 quotes that answer them count as weaker evidence;
- in interview 08 the interviewer spoke 44 % of the words and opened with a description of the idea, before the first question;
- every theme was checked for counter-evidence;
- 4 commitments, among them an introduction to two other freelancers and a shared contract, were kept apart from 5 compliments and promises, such as "maybe five euros a month?" and "I'd pay for that today";
- the evidence was broken down by customer group, which showed that one photographer and two copywriters are too few to say anything about those groups;
- the founder's three beliefs were compared with the evidence, and none was confirmed. For the first two, the evidence points both ways. The third (existing tools are too complicated) is not addressed in the interviews, so it is a question for the next round;
- the top theme, backed by 9 of the 10 interviewees, points to a cause the founder had not named: unclear scope;
- the run found all 46 test cases we had planted in the sample (see the [Evaluation](evaluation.md)).

## How to check these figures

The app shows every model call, with its tokens, under "AI calls". The manual estimate can be checked by timing a manual analysis of two or three of the sample interviews and scaling up; our own one-hour test does exactly that.
