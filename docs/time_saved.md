# Time-Saved Report

## The task

**Synthesising one round of customer-discovery interviews.** The founder needs themes backed by quotes, the evidence against each theme, notes on how well the interviews were run, and a check of what they believed beforehand.

**The benchmark** is the sample round: 10 interviews with about 2,600 words of conversation, from which the agent extracted and verified 72 quotes. Real 30-minute interviews are several times longer, so the saving on real interviews is larger than shown here.

## Before: doing it by hand (estimated)

The manual time is a transparent, step-by-step estimate, not a timed study.

| Step | Assumption | Time |
|---|---|---|
| Read and highlight each transcript | 10 short transcripts of about 265 words, about 3 minutes each, including notes | 30 min |
| Copy the quotes out and tag them (pain, workaround, need, spending, not a problem) | 72 quotes at about 45 seconds each | 54 min |
| Cluster the quotes into themes and count the people behind each | Affinity mapping of 72 notes | 30 min |
| Look for counter-evidence and check one's own questions for bias | Often skipped in practice, which is part of the problem | 20 min |
| Write the summary with quotes | One page | 30 min |
| **Total** | | **about 2 h 45 min (range 2 to 3.5 hours)** |

## After: with Evidence Ledger

| Step | How it was obtained | Time |
|---|---|---|
| Agent run on 10 interviews, free tier, including rate-limit waits | **Measured** in live runs on 29 Nov 2026 | 4 to 5 min of machine time, during which the founder can do other work |
| Record beliefs before the run | Estimate | 2 min |
| Review the 7 theme cards and decide on each | Estimate: about 1.5 minutes per theme | 11 min |
| Read the report and the belief verdicts | Estimate | 5 min |
| **Founder's time in total** | | **about 18 min** |

## Time saved

**About 2.4 hours of the founder's time per round of 10 interviews, roughly 89 %.** A typical discovery phase has several rounds, and real transcripts are longer than the sample.

The output is also more rigorous than a typical manual pass. In the sample run:
- all 72 quotes were verified against the transcripts;
- 8 leading or hypothetical questions were caught, and the 5 quotes that answer them were weighted down;
- every theme was checked for counter-evidence;
- the founder's two favourite beliefs were tested against the evidence. One was contradicted outright, and the other was shown to depend on a different root cause (unclear scope).

## How to check these figures

The app shows the measured run time and every model call, with its tokens, under **What the AI did**. The manual estimate can be checked by timing a manual synthesis of two or three of the sample interviews and scaling up.
