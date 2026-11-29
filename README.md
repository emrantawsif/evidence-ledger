# Evidence Ledger

Customer-interview synthesis that keeps the founder in charge. Built for the AI Agents for Founders Challenge (HETIC 2026).

> **Status:** in development. The pipeline, the web app and the tests are working with free open-weight models. The hosted demo and the demo video come next.

## What it does

After customer-discovery interviews, founders spend hours turning their notes into insights, and they tend to hear what they hoped to hear. Evidence Ledger does the tedious part and argues against the founder's favourite conclusions:

1. **Beliefs first (human checkpoint 1).** Before the agent reads anything, the founder writes down what they expect to hear. The beliefs are locked, and the analysis never sees them.
2. **Extract.** A free open-weight model pulls pains, workarounds, needs, spending and "not a problem for me" statements from each interview, each with a quote.
3. **Verify.** Code checks every quote word for word against the transcript. Invented quotes, and quotes that are really the interviewer's words, are excluded.
4. **Group and challenge.** The agent proposes themes and finds counter-evidence for each one. It also flags leading or hypothetical questions; answers to those questions count as weaker evidence.
5. **Assess.** Transparent rules rate each theme as strong, moderate or weak: how many people back it, whether they describe real behaviour or opinions, and how much points the other way.
6. **The founder decides (human checkpoint 2).** For every theme, the founder accepts, merges, rewords, rejects or asks for more evidence. Nothing is pre-selected.
7. **Report.** The report lists the accepted insights with their quotes, compares each recorded belief with the evidence, and suggests neutral questions for the next round of interviews.

![Architecture](docs/architecture.png)

## Documentation

- [Architecture](docs/architecture.png)
- [AI Disclosure Statement](docs/ai_disclosure.md)
- [Time-Saved Report](docs/time_saved.md)
- [Human judgment by design](docs/human_judgment.md)
- [Responsible AI](docs/responsible_ai.md)

## Equal access to AI

The agent runs only on free models: by default, the open-weight `gpt-oss-120b` on Groq's free tier, with Qwen 3.8 27B and `gpt-oss-20b` as fallbacks. Any free endpoint that follows the OpenAI chat-completions interface also works, including a local Ollama server; set it under **Model settings** in the app. No paid AI is used at runtime.

## Run it locally

Requirements: Python 3.11 or later, and a free Groq API key from https://console.groq.com/keys.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env    # then paste your key after GROQ_API_KEY=
python -m pytest
streamlit run app.py
```

The recorded sample analysis is replayed from `data/sample_run_cache`, so the sample works even without a key. Analysing your own transcripts needs a key, or a local model.

From the command line:
- `python -m evidence_ledger.command_line analyse --directory data/sample_interviews` analyses a folder of transcripts.
- `python scripts/run_full_sample_flow.py` runs the whole flow, including the report, with a fixed decision policy. It prints the figures used in the AI Disclosure Statement.

For interface work without any model, set `EVIDENCE_LEDGER_FAKE_MODEL=1` before starting the app. A fake model then answers every step, and the app shows a banner saying so. The automated tests use the same fake model.

## Deploy on Streamlit Community Cloud (free)

1. Sign in at https://share.streamlit.io with GitHub and choose **Create app**, then this repository, branch `main` and file `app.py`.
2. Under **Advanced settings → Secrets**, add `GROQ_API_KEY = "your-key"`.
3. Deploy. Judges need no account and no key to use the hosted demo.

## Data

The sample interviews in `data/sample_interviews` are synthetic. Every person and conversation in them is fictional. Before any text reaches a language model, the interviewee's name, other listed names, e-mail addresses, telephone numbers and links are removed. A founder's own interviews are never written to disk by the app.

## AI-assisted development

This project was built with the help of Claude Code (Anthropic). It wrote most of the code, the tests, the synthetic interviews and the documentation, under the team's direction. The challenge allows AI-assisted building when it is declared; see the [AI Disclosure Statement](docs/ai_disclosure.md).
