# Evidence Ledger

Evidence Ledger helps founders analyse customer-discovery interviews. We built it for the AI Agents for Founders Challenge (HETIC 2026).

Status: the agent, the web app, the tests and the demo video are finished. The link to the hosted demo will be added before submission.

## What it does

After a round of customer interviews, a founder has to turn hours of notes into a few conclusions, and it is easy to read the notes as proof of what they already believed. Evidence Ledger works through the interviews in seven steps:

1. Beliefs first (human checkpoint 1). Before the agent reads anything, the founder writes down what they expect to hear. The beliefs are locked, and the analysis does not see them.
2. Extract. A free open-weight model pulls quotes from each interview. Each quote is labelled as a pain, a workaround, a need, spending, or "not a problem for me", and as past behaviour or opinion.
3. Verify. Plain code checks every quote word for word against the transcript. Invented quotes, and quotes that are really the interviewer's words, are dropped and listed with the reason.
4. Group and look for counter-evidence. The agent groups the quotes into themes and searches the other interviews for quotes that contradict each theme. It also flags leading or hypothetical questions, and answers to them count as weaker evidence.
5. Rate. Fixed rules rate each theme as strong, moderate or weak. They look at how many people back it, whether they describe past behaviour or give opinions, and how much evidence points the other way.
6. The founder decides (human checkpoint 2). For each theme, the founder accepts, merges, rewords, rejects or asks for more evidence. Nothing is pre-selected.
7. Report. The report lists the accepted themes with their quotes, compares each recorded belief with the evidence, and suggests neutral questions for the next round.

![Architecture](docs/architecture.png)

## Documentation

- [Architecture](docs/architecture.png)
- [AI Disclosure Statement](docs/ai_disclosure.md)
- [Time-Saved Report](docs/time_saved.md)
- [Human judgment by design](docs/human_judgment.md)
- [Responsible AI](docs/responsible_ai.md)

## Models

The agent runs only on free models. By default, Qwen 3.8 27B reads each interview and `gpt-oss-120b` does the steps that work across all interviews. Both are open-weight and served by Groq's free tier, and `gpt-oss-20b` is the last fallback. Any endpoint that follows the OpenAI chat-completions interface also works, including a local Ollama server; you can set it under Model settings in the app. No paid AI is used at runtime.

## Run it locally

You need Python 3.11 or later and a free Groq API key from https://console.groq.com/keys.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env    # then paste your key after GROQ_API_KEY=
python -m pytest
streamlit run app.py
```

The sample analysis is replayed from the recording in `data/sample_run_cache`, so the sample works without a key. To analyse your own transcripts, you need a key or a local model.

From the command line:
- `python -m evidence_ledger.command_line analyse --directory data/sample_interviews` analyses a folder of transcripts.
- `python scripts/run_full_sample_flow.py` runs the whole flow, including the report, with a fixed decision policy. It prints the figures used in the AI Disclosure Statement.

To work on the interface without any model, set `EVIDENCE_LEDGER_FAKE_MODEL=1` before starting the app. A fake model then answers every step, and the app shows a banner saying so. The automated tests use the same fake model.

## Deploy on Streamlit Community Cloud (free)

1. Sign in at https://share.streamlit.io with GitHub and choose Create app, then this repository, branch `main` and file `app.py`.
2. Under Advanced settings, Secrets, add `GROQ_API_KEY = "your-key"`.
3. Deploy. Judges need no account and no key to use the hosted demo.

## Data

The sample interviews in `data/sample_interviews` are synthetic, and every person and conversation in them is fictional. Before any text reaches a language model, the interviewee's name, other names listed in the header, e-mail addresses, telephone numbers and links are removed. The app never writes a founder's own interviews to disk.

## AI-assisted development

We built this project with the help of Claude Code (Anthropic). It wrote nearly all of the code, the tests, the synthetic interviews and the documentation, following the team's decisions. The challenge allows AI-assisted building when it is declared; see the [AI Disclosure Statement](docs/ai_disclosure.md).
