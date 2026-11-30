# Time-Saved Report

## The task

**Synthesising one round of customer-discovery interviews.** The founder needs themes backed by quotes, the evidence against each theme, notes on how well the interviews were run, and a check of what they believed beforehand.

**The benchmark** is the sample round: 10 interviews with about 2,600 words of conversation, from which the agent extracted and verified 69 quotes. Real 30-minute interviews are several times longer, so the saving on real interviews is larger than shown here.

## Before: doing it by hand (estimated)

The manual time is a transparent, step-by-step estimate, not a timed study.

| Step | Assumption | Time |
|---|---|---|
| Read and highlight each transcript | 10 short transcripts of about 265 words, about 3 minutes each, including notes | 30 min |
| Copy the quotes out and tag them (pain, workaround, need, spending, not a problem) | 69 quotes at about 45 seconds each | 52 min |
| Cluster the quotes into themes and count the people behind each | Affinity mapping of 69 notes | 30 min |
| Look for counter-evidence and check one's own questions for bias | Often skipped in practice, which is part of the problem | 20 min |
| Write the summary with quotes | One page | 30 min |
| **Total** | | **about 2 h 40 min (range 2 to 3.5 hours)** |

## After: with Evidence Ledger

| Step | How it was obtained | Time |
|---|---|---|
| Agent run on 10 interviews, free tier, including rate-limit waits | **Measured** in the stored live run on 30 Nov 2026 | about 6 min of machine time, during which the founder can do other work |
| Record beliefs before the run | Estimate | 2 min |
| Review the 8 theme cards and decide on each | Estimate: about 1.5 minutes per theme | 12 min |
| Read the report and the belief verdicts | Estimate | 5 min |
| **Founder's time in total** | | **about 19 min** |

## Time saved

**About 2.4 hours of the founder's time per round of 10 interviews, roughly 88 %.** A typical discovery phase has several rounds, and real transcripts are longer than the sample.

The output is also more rigorous than a typical manual pass. In the sample run:
- all 69 quotes were found word for word in the transcripts;
- 7 leading or hypothetical questions were caught, and the 4 quotes that answer them were weighted down;
- every theme was checked for counter-evidence;
- the founder's three beliefs were tested against the evidence, and none was simply confirmed. Two meet evidence on both sides. For the third (existing tools are too complicated), the interviews hold no evidence either way, which tells the founder what to ask next;
- the strongest theme points to a cause the founder had not named: work that starts without a written scope.

## How to check these figures

The app shows the measured run time and every model call, with its tokens, under **What the AI did**. The manual estimate can be checked by timing a manual synthesis of two or three of the sample interviews and scaling up.
