# AI Disclosure Statement

## 1. AI inside the agent (runtime)

Only free models are used at runtime. All of them are open-weight and are either served through the free tier of Groq's API or run locally. No paid credits, paid API plans or premium subscriptions are involved.

| Model | Provider and plan | Role in the agent |
|---|---|---|
| `qwen/qwen3.8-27b` (open-weight) | Groq API, free tier | Reads one interview at a time, or one part of a long interview, and extracts the evidence. In our test runs its extractions were as good as the larger model's, at about a quarter of the tokens. It is also the fallback for the other steps. |
| `openai/gpt-oss-120b` (open-weight) | Groq API, free tier | The question check before the interviews, and the steps that work across all interviews: reviewing the interviewer's turns, grouping into themes, the counter-evidence search, mapping beliefs to themes, and suggesting next-round questions |
| `openai/gpt-oss-20b` (open-weight) | Groq API, free tier | Last fallback. In our tests it missed "not a problem for me" statements, so it is not used by default. |
| Any OpenAI-compatible endpoint, such as a local Ollama server | Local, free | Optional, for confidential interviews; no text leaves the computer |

We split the work this way because Groq's free tier gives each model 200,000 tokens a day. Sending the per-interview calls to the smaller model leaves most of the large model's daily quota for the steps that need more reasoning. If a model's quota runs out, the agent switches to the next free model at once and records this in the run log.

### Calls and tokens per run (measured)

These are the tokens per step for the 10 sample interviews, measured on 30 Nov 2026 in the live calls whose replies are stored in the repository. The analysis was recorded first. The question check, the review of the interviewer's turns and the two steps after the theme decisions were recorded again a few minutes later, after two prompt fixes. The fixes stop the review from calling a plain follow-up question a pitch, and the question check from suggesting rewrites that ask two things at once.

| Step | Calls | Model | Prompt tokens | Completion tokens |
|---|---|---|---|---|
| Check the planned questions (before the interviews) | 1 | gpt-oss-120b | 815 | 2,021 |
| Extract evidence (per interview) | 10 | Qwen 3.8 27B | 12,468 | 6,429 |
| Review the interviewer's turns | 1 | gpt-oss-120b | 1,698 | 3,262 |
| Group into themes | 1 | gpt-oss-120b | 3,853 | 10,666 |
| Search for counter-evidence | 1 | gpt-oss-120b | 4,333 | 5,221 |
| Map beliefs to themes | 1 | gpt-oss-120b | 1,247 | 1,111 |
| Suggest next-round questions | 1 | gpt-oss-120b | 386 | 1,128 |
| Total | 16 | | 24,800 | 29,838 |
| Repair step, only if more than 10% of quotes are left out of every theme | 0 or 1 | gpt-oss-120b | small | small |

Most of gpt-oss-120b's completion tokens are its own reasoning.

In total, a round of 10 interviews takes about 52,000 tokens and 15 calls, plus about 3,000 tokens for the question check. That is about 1,900 tokens per interview on Qwen and about 33,000 tokens on gpt-oss-120b for the steps that work across all interviews. On the free tier's daily quota, that leaves room for about five full runs a day.

The first full live run, with every call live, took 7 minutes 44 seconds: 6 minutes 15 seconds for the analysis, 1 minute 24 seconds for the comparison with the beliefs and 5 seconds for the question check. About 6 of those minutes were spent waiting for per-minute limits. The main limit is on Qwen's output: the free tier allows about 1,000 output tokens a minute, and each interview's extraction writes about 640. The client recorded one invalid reply in that run, which it corrected with a retry.

The recorded sample run is stored in the repository, so the hosted demo replays it without any model calls. Two kinds of step depend on what the founder types or decides:

- The comparison with the beliefs and the next-round questions are stored for one set of decisions: strong and moderate themes accepted, weak themes marked as needing more evidence. With other decisions, they run live.
- The question check is stored for the sample founder's own list, and runs live for any other list.

### What is not AI

These parts are plain code with no model involved:
- reading the transcript formats and the speakers;
- the personal-data scrub;
- quote verification;
- the checks on the grouping;
- the strength rules;
- the belief verdict rule;
- the breakdown by customer group and the suggestions on whom to interview next;
- the interview figures, such as the interviewer's share of the words;
- the options at the third checkpoint and the evidence listed for and against each;
- the screening of suggested questions;
- the report, the one-page summary and the exports.

## 2. AI used to build the project

| Tool | Provider and plan | What it did |
|---|---|---|
| Claude Code (model: Claude Opus 5.5) | Anthropic, paid plan; used only for building, never at runtime | Proposed the design and wrote nearly all of the code, the tests, the ten synthetic sample interviews, the documentation, the architecture diagram, and drafts of the Devpost texts and the demo video script. It also tuned the prompts after live test runs. After the team asked for a tool that covers more of a founder's work around interviews, it added the question check, the transcript formats, the commitments, the interview figures, the breakdown by customer group, the third checkpoint and the one-page summary. |

The team chose the challenge, approved the idea and the scope, asked for the founder-focused additions, and decides what is submitted.

The sample interviews are synthetic. Claude Code wrote them for this project, and they describe fictional people.

### The demo video

- Narration: the voice is generated locally with Piper, an open-source text-to-speech engine, using the public-domain "Cori" voice (trained on LibriVox recordings). Claude Code wrote the narration text, and the team reviewed it.
- Recording: Playwright drives the real app through one complete run of the sample, including the human checkpoints.
- Editing: the video was assembled with ffmpeg by scripts that Claude Code wrote.
- No paid AI was used to produce the video.
