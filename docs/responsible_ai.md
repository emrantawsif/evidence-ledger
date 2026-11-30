# Responsible AI

## Data

- The sample data is synthetic. The ten interviews in `data/sample_interviews` are fictional. They were written for this demo with an AI assistant, as declared in the AI Disclosure Statement. No real interview data was used to build or test the project.
- A founder's own interviews are uploaded as text files and processed in memory for one browser session. The app's disk cache stores replies only for the synthetic sample, because replies quote the transcripts. A founder's own interviews are never written to the server's disk.
- Evidence Ledger trains no model. It only sends prompts to the configured model endpoint.

## Privacy

- Before any model step, the interviewee's name, the other names listed in a transcript's header, e-mail addresses, telephone numbers and links are replaced with placeholders. The app shows exactly what the model will read.
- With the default settings, the scrubbed text goes to Groq's free API. For confidential interviews, the founder can point the app at a local model, for example Ollama, under Model settings, so that no text leaves their computer.
- A key typed into the app is used only for that browser session and is never stored. The hosted demo keeps its key in the hosting platform's secret store, not in the code.
- Founders should only upload interviews that the interviewees agreed to have recorded and analysed. The app cannot check this.

## Known limitations

- Quote verification proves that the words were said, not that the model understood them. A quote can still be taken out of context, which is why the founder sees the quotes and not only the summaries.
- The model can mislabel a statement, for example as an opinion when it describes past behaviour, or as a pain when it is a need.
- The strength rules count people, not importance. One serious problem mentioned by two people can matter more than a minor annoyance mentioned by six.
- Names that come up in the conversation but are not listed in the transcript's header are not removed.
- The prompts and the leading-question rules are written and tested for English only.
- The synthetic interviews are cleaner than real transcripts, which contain cross-talk, filler words and transcription errors.
- On the free tier, ten short interviews take about six minutes, and a larger set takes longer. The client waits and retries rather than failing. A single very long transcript can exceed the free tier's per-minute limit for one request; a local model has no such limit.

## Bias

- Sample bias: the themes reflect who was interviewed. The app warns when a theme comes from one segment only or from fewer than three people, but it cannot know who was never asked.
- Narrative bias: language models tend to produce tidy, plausible stories. Quote verification, the counter-evidence search for each theme, and strength rules that do not depend on the model work against this.
- Interviewer bias: leading and hypothetical questions are flagged, and answers to them count as weaker evidence.
- The founder's own bias: beliefs are recorded before the analysis and compared with the evidence afterwards.

## Failure cases and how the app handles them

| Failure | What happens |
|---|---|
| The model returns invalid JSON or the wrong structure | The client sends the problem back and retries, then tries a fallback model. |
| A rate limit or a timeout | The client waits for the time the API asks for, then retries. |
| A model's free daily quota runs out | The client switches to the next free model at once and notes it in the run log. |
| A request is too large for the free tier's per-minute limit | The client shrinks the reply allowance to fit the limit the API reports. If too little room would be left, the next free model takes over. |
| A reply is cut off at the reply allowance | The next free model takes over at once, because a retry would be cut off again. |
| The grouping leaves many quotes out (seen with a weaker fallback model) | A repair step places the left-out quotes into existing or new themes, checked by code. Anything still left out stays visible. |
| A step fails completely | Grouping falls back to grouping by kind, and the question review falls back to the fixed rules. If the counter-evidence search fails, no theme is treated as confirmed. Every fallback is listed in the run notes. |
| An invented quote, or the interviewer's words attributed to the interviewee | Excluded from the themes and listed with the reason. |
| No API key | The app says what is missing. The recorded sample can still be replayed. |
| A malformed transcript | That file is skipped with a readable error, and the others are still used. |
