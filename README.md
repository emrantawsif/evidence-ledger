# Evidence Ledger

Customer-interview synthesis that keeps the founder in charge. Built for the AI Agents for Founders Challenge (HETIC 2026).

> **Status:** in development. The core pipeline, the web app and their tests are in place. The hosted demo and the full documentation come next.

## What it does

After customer-discovery interviews, founders spend hours turning their notes into insights, and they tend to hear what they hoped to hear. Evidence Ledger does the tedious part and argues against the founder's favourite conclusions:

1. **Beliefs first (human checkpoint 1).** Before the agent reads anything, the founder writes down what they expect to hear.
2. **Extract.** A language model pulls out pains, workarounds, needs and spending from each interview, each with a quote.
3. **Verify.** Code checks every quote word for word against the transcript. Invented quotes, and quotes that are really the interviewer's words, are excluded.
4. **Group and challenge.** The agent proposes themes, finds counter-evidence, and flags leading or hypothetical questions. Answers to those questions count as weaker evidence.
5. **Assess.** Transparent rules rate each theme as strong, moderate or weak: how many people back it, whether they describe real behaviour or opinions, and how much points the other way.
6. **The founder decides (human checkpoint 2).** For each theme, the founder accepts, merges, rewords, rejects it or asks for more evidence. Nothing becomes an insight without the founder's decision.
7. **Report.** The report shows the accepted insights with their quotes, compares the founder's beliefs with the evidence, and suggests neutral questions for the next round of interviews.

The analysis steps never see the founder's beliefs, so they cannot be steered towards the answer the founder hopes for.

## Equal access to AI

The agent runs only on free models: by default, open-weight Llama models on Groq's free tier. Any free endpoint that follows the OpenAI chat-completions interface also works, including a local Ollama server. No paid AI is used at runtime.

## Run it locally

Requirements: Python 3.11 or later.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
```

To use the web app:

1. Create a free API key at https://console.groq.com/keys.
2. Copy `.env.example` to `.env` and paste the key after `GROQ_API_KEY=`.
3. Run `streamlit run app.py` and open the address it prints.

The same analysis also runs from the command line: `python -m evidence_ledger.command_line analyse --directory data/sample_interviews`.

For interface work without an API key, set `EVIDENCE_LEDGER_FAKE_MODEL=1` before starting the app. A fake model then answers every step, and the app shows a banner saying so. The automated tests use the same fake model.

## Data

The sample interviews in `data/sample_interviews` are synthetic. Every person and conversation in them is fictional. Before any text reaches a language model, the interviewee's name, other listed names, e-mail addresses, telephone numbers and links are removed.

## AI-assisted development

This project was built with the help of Claude Code (Anthropic), which wrote most of the code, the tests, the synthetic interviews and the documentation under the team's direction. The challenge allows AI-assisted building when it is declared. The full AI Disclosure Statement will be added before submission.
