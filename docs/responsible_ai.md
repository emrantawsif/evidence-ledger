# Responsible AI

## Data used

- **The sample data is synthetic.** The ten interviews in `data/sample_interviews` are fictional. They were written for this demo with an AI assistant, as declared in the AI Disclosure Statement. No real interview data was used to build or test the project.
- **A founder's own interviews** are uploaded as text files and processed in memory for one browser session. The app's disk cache stores replies only for the synthetic sample, because replies quote the transcripts. A founder's own interviews are never written to the server's disk.
- **No training.** Evidence Ledger trains no model. It only sends prompts to the configured model endpoint.

## Privacy

- **Scrubbed before any AI step.** The interviewee's name, the other names listed in a transcript's header, e-mail addresses, telephone numbers and links are replaced with placeholders. The app shows exactly what the AI will read.
- **Where the text goes.** With the default settings, the scrubbed text goes to Groq's free API. For confidential interviews, point the app at a local model (for example Ollama) under **Model settings**, so that no text leaves the founder's computer.
- **Keys.** A key typed into the app is used only for that browser session and is never stored. The hosted demo keeps its own key in the hosting platform's secret store, never in the code.
- **Consent.** Founders should only upload interviews their interviewees agreed to have recorded and analysed. The app cannot check this.

## Known limitations

- **Verified words are not verified meaning.** Quote verification proves that the words were said, not that the model read them correctly. A quote can still be taken out of context, which is why the founder sees the quotes, not only the summaries.
- **Labels can be wrong.** The model can mislabel a statement as past behaviour or opinion, or as a pain or a need.
- **The strength rules count people, not importance.** One serious problem mentioned by two people can matter more than a minor annoyance mentioned by six.
- **Names in passing.** Names that appear in the conversation but are not listed in the header are not removed.
- **English only.** The prompts and the leading-question rules are written and tested for English.
- **Clean test data.** The synthetic interviews are cleaner than real transcripts, which contain cross-talk, filler and transcription errors.
- **Free-tier limits.** Free tiers have rate limits, so ten short interviews take about six minutes and a larger set takes longer. The client waits and retries rather than failing. A single very long transcript can exceed the free tier's per-minute limit for one request; a local model has no such limit.

## Bias

- **Sample bias.** The themes reflect who was interviewed. The app warns when a theme comes from one segment only or from fewer than three people, but it cannot know who was never asked.
- **Narrative bias.** Language models favour plausible, tidy stories. Evidence Ledger counters this with quote verification, a counter-evidence step for every theme, and strength rules that do not depend on the model.
- **Interviewer bias.** Leading and hypothetical questions are flagged, and answers to them count as weaker evidence.
- **The founder's own bias** is addressed by recording beliefs before the analysis and comparing them with the evidence afterwards.

## Failure cases and how the app handles them

| Failure | What happens |
|---|---|
| The model returns invalid JSON or the wrong structure | The client sends the problem back and retries, then tries a fallback model. |
| A rate limit or a timeout | The client waits for the time the API asks for, then retries. |
| A model's free daily quota runs out | The client switches to the next free model at once and notes it in the run log. |
| A request is too large for the free tier's per-minute limit | The client shrinks the reply allowance to fit the limit the API reports. If too little room would be left, the next free model takes over. |
| A reply is cut off at the reply allowance | The next free model takes over at once, because a retry would be cut off again. |
| The grouping leaves many quotes out (seen with a weaker fallback model) | A repair step places the left-out quotes into existing or new themes, checked by code. Anything still left out stays visible. |
| A step fails completely | Grouping falls back to grouping by kind. The question review falls back to the fixed rules. A failed counter-evidence search is shown as "unchallenged, not confirmed". Every fallback is listed in the run notes. |
| An invented quote, or the interviewer's words attributed to the interviewee | Excluded from the themes and listed with the reason. |
| No API key | A clear message. The recorded sample analysis can still be replayed from the cache. |
| A malformed transcript | That file is skipped with a readable error, and the others are still used. |
