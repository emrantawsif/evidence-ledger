# AI Disclosure Statement

## 1. AI inside the agent (runtime)

Only free models are used at runtime. All of them are open-weight, served through the free tier of Groq's API, or run locally. No paid credits, paid API plans or premium subscriptions are involved.

| Model | Provider and plan | Role in the agent |
|---|---|---|
| `qwen/qwen3.8-27b` (open-weight) | Groq API, free tier | Reads one interview at a time and extracts the evidence. It is as accurate as the larger model on this task and uses about a quarter of the tokens. It is also the fallback for the other steps. |
| `openai/gpt-oss-120b` (open-weight) | Groq API, free tier | The steps that look across all interviews: reviewing the interviewer's questions, grouping into themes, the counter-evidence search, mapping beliefs to themes, and suggesting next-round questions |
| `openai/gpt-oss-20b` (open-weight) | Groq API, free tier | Last fallback. In our tests it missed "not a problem for me" statements, so it is not used by default. |
| Any OpenAI-compatible endpoint, such as a local Ollama server | Local, free | Optional, for confidential interviews; no text leaves the computer |

**Why the work is split this way.** Groq's free tier gives each model 200,000 tokens a day. Routing the ten per-interview calls to the smaller model leaves most of the large model's daily quota for the reasoning steps. If a model's quota runs out, the agent switches to the next free model at once and records it in the run log.

### Calls and tokens per run (measured)

These are the tokens per step for the 10 sample interviews, measured on 30 Nov 2026 in the live calls whose replies are stored in the repository. The analysis ran at 03:30; the last two steps were run again at 03:55, after a fix that keeps them on gpt-oss-120b:

| Step | Calls | Model | Prompt tokens | Completion tokens |
|---|---|---|---|---|
| Extract evidence (per interview) | 10 | Qwen 3.8 27B | 9,138 | 5,562 |
| Review the interviewer's questions | 1 | gpt-oss-120b | 1,510 | 1,537 |
| Group into themes | 1 | gpt-oss-120b | 3,979 | 9,270 |
| Search for counter-evidence | 1 | gpt-oss-120b | 4,539 | 2,198 |
| Map beliefs to themes | 1 | gpt-oss-120b | 1,349 | 1,779 |
| Suggest next-round questions | 1 | gpt-oss-120b | 398 | 1,118 |
| **Total** | **15** | | **20,913** | **21,464** |
| Repair step, only if more than 10% of quotes are left out of every theme | 0 or 1 | gpt-oss-120b | small | small |

Most of gpt-oss-120b's completion tokens are its own reasoning.

**In short:** about 42,000 tokens and 15 calls per round of 10 interviews. That is about 1,500 tokens per interview, plus about 28,000 tokens for the steps that look across all interviews.

**Run time and retries.** A full live run takes about six minutes on the free tier, and about five of those minutes are spent waiting for per-minute limits (measured: 295 of the 345 seconds of the analysis). The main limit is on Qwen's output: the free tier allows about 1,000 output tokens a minute, and each interview's extraction writes about 550. The belief check and the question suggestions take a few seconds. The client recorded no invalid replies in this run.

**No calls for the sample.** The recorded sample run is stored in the repository, so the hosted demo replays it without any model calls. The belief check and the question suggestions depend on the founder's decisions. They are stored for the decisions shown in the demo video, and they run live when the founder decides differently.

### What is not AI

These parts are plain code with no model involved:
- the personal-data scrub;
- quote verification;
- the checks on the grouping;
- the strength rules;
- the belief verdict rule;
- the screening of suggested questions.

## 2. AI used to build the project

| Tool | Provider and plan | What it did |
|---|---|---|
| Claude Code (model: Claude Opus 5.5) | Anthropic, paid plan; used only for building, never at runtime | Proposed the design and wrote essentially all of the code, the tests, the ten synthetic sample interviews, the documentation, the architecture diagram, and drafts of the Devpost texts and the demo video script. It also tuned the prompts after live test runs. |

The team chose the challenge, approved the idea and the scope, and decides what is submitted.

The sample interviews are synthetic. They were written by Claude Code for this project and describe fictional people.

### The demo video

- **Synthetic narration.** The voice is generated locally with Piper, an open-source text-to-speech engine, using the public-domain "Cori" voice (trained on LibriVox recordings). The narration text was written by Claude Code and reviewed by the team.
- **Automated recording.** The screen recording was made with Playwright, which drives the real app through one complete run of the sample, including both human checkpoints.
- **Editing.** The video was assembled with ffmpeg by scripts that Claude Code wrote.
- No paid AI was used to produce the video.
