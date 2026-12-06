# Evidence Ledger

Evidence Ledger helps founders plan customer-discovery interviews and analyse them. We built it for the AI Agents for Founders Challenge (HETIC 2026).

Live demo: https://evidence-ledger.streamlit.app (no sign-up). If the app is asleep, click the button to wake it up and wait about 30 seconds.

## What it does

Before the interviews, the founder can check the questions they plan to ask. The app flags questions that suggest the answer, ask about the future or a price, pitch the idea, ask two things at once or invite a plain yes or no, and suggests a neutral version of each. It shows whether the guide asks about past events, current practice and spending, and which of the founder's beliefs no question tests.

After the interviews, a founder has to turn hours of transcripts into a few conclusions, and it is easy to read them as proof of what they already believed. Evidence Ledger works through the interviews in seven steps:

1. Interviews. Use the synthetic sample, or upload transcripts: Zoom, Teams or Google Meet caption files (`.vtt`, `.srt`), Otter or plain text exports (`.txt`) or Word documents (`.docx`). The founder says which speaker is the interviewer and which customer group each interviewee belongs to. All names are removed before any model step.
2. Beliefs first (human checkpoint 1). Before the agent reads anything, the founder writes down what they expect to hear. The beliefs are locked, and the analysis does not see them.
3. Analysis. A free open-weight model pulls quotes from each interview: pains, workarounds, needs, spending and "not a problem for me" statements, labelled as past behaviour or opinion, plus commitments and compliments, which are kept apart. Plain code checks every quote word for word against the transcript. The agent groups the problem quotes into themes and searches the other interviews for quotes that contradict each theme. Fixed rules rate each theme as strong, moderate or weak. The results are broken down by customer group, and the app counts how each interview was conducted: the interviewer's share of the words, leading and hypothetical questions, and whether the idea was pitched early.
4. Theme decisions (human checkpoint 2). For each theme, the founder accepts, merges, rewords, rejects or asks for more evidence. Nothing is pre-selected.
5. Beliefs against the evidence. Each recorded belief is compared with the themes the founder kept. Fixed rules give the verdict, and weak themes alone cannot settle a belief.
6. Next step (human checkpoint 3). The app lists five options (continue, focus on one customer group, change the problem, run another round, stop), each with the evidence for and against it, and recommends none. The founder chooses one and writes down why.
7. Report. A full report, a one-page summary for a co-founder or an investor (HTML, printable), every quote as CSV, and all data as JSON.

![Architecture](docs/architecture.png)

## Documentation

- [Architecture](docs/architecture.png)
- [Evaluation: the run scored against test cases planted in the sample](docs/evaluation.md)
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

The sample interviews in `data/sample_interviews` are synthetic, and every person and conversation in them is fictional. `founder_beliefs.json` holds the sample founder's idea, beliefs and planned questions. Before any text reaches a language model, every speaker's name, other names the founder lists, e-mail addresses, telephone numbers and links are removed. The app never writes a founder's own interviews or questions to disk.

## AI-assisted development

The challenge allows AI-assisted building when it is declared. The AI tools we used, and what each one did, are listed in the [AI Disclosure Statement](docs/ai_disclosure.md).

## Licence

MIT; see [LICENSE](LICENSE).
