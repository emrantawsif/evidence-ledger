# Evaluation: test cases planted in the sample

We wrote the ten sample interviews ourselves, so we know what is in them. Before scoring any run, we listed every test case we had written in on purpose (`data/sample_interviews/planted_cases.json`):

- 9 interviewer turns that lead, ask about the future or a price, or pitch the idea;
- 1 interview in which the interviewer opens with a long pitch;
- 4 commitments, such as an offer to introduce two other freelancers;
- 6 compliments and promises, such as "I'd pay for that today" and the price guess "maybe five euros a month?";
- 4 statements that late payment is not a problem for the interviewee;
- 13 names, e-mail addresses and phone numbers that must disappear before any model step;
- 1 deeper cause behind the late payments: work that starts without a clear agreement on scope;
- 3 belief verdicts we built in: two beliefs contested on purpose, one never discussed;
- 5 flawed questions in the sample founder's interview guide (leading, price, yes-or-no, pitch, double).

That makes 46 test cases. `evidence_ledger/evaluation.py` compares a run with this list and reports what the run found and missed. It also lists every extra flag, such as a statement labelled "not a problem" that we did not plant. Three interviewer questions and one planned question are borderline: a flag on them counts neither way. The app shows the same score in the "Test cases" tab when the sample is loaded.

## Results

| Test case | Planted | First scored run | Final run |
|---|---|---|---|
| Leading, hypothetical or pitching interviewer turns | 9 | 9 | 9 |
| Interviews with an early pitch | 1 | 1 | 1 |
| Commitments | 4 | 4 (1 extra flag) | 4 |
| Compliments and promises | 6 | 3 | 6 |
| "Not a problem for me" statements | 4 | 4 (5 extra flags) | 4 (4 extra flags) |
| Personal details removed | 13 | 13 | 13 |
| The deeper cause found as a theme | 1 | 1 | 1 |
| Belief verdicts | 3 | 3 | 3 |
| Flawed planned questions | 5 | 5 | 5 |
| Total | 46 | 43, with 6 extra flags | 46, with 4 extra flags |

The first scored run counted the price guess "maybe five euros a month?" as money the interviewee actually spends, and placed it in a theme about spending. It also filed a conditional promise ("if it saved me the platform fee..., I'd pay for it") as a need, and an invitation to call "if you ever build something" as a commitment. These are exactly the false signals the app is meant to separate out.

We changed two things:
- The extraction instructions now say that a guess about what someone would pay is not spending, and that an invitation to get in touch only if something gets built later is a promise.
- A fixed rule in code turns any "spending" or "commitment" that the model itself labels as an opinion into a compliment.

The next run found all 46 test cases.

The 4 remaining extra flags are statements such as "I wouldn't pay for another tool just for reminders. My accounting software already does that." We did not plant them as "not a problem" statements, but labelling them that way is defensible. The app lists them for the founder to judge.

## Limits of this evaluation

- The sample is small, synthetic and cleaner than real transcripts, and we wrote both the interviews and the list of test cases. Real interviews will score lower. The score shows that the checks work as designed. It does not prove they will catch everything in real data.
- A run uses temperature 0 and a fixed seed, but a hosted model can still change between runs. The replay test in `tests/test_sample_replay.py` scores the stored run on every test run, so a new recording that finds fewer cases fails the tests.
- The themes themselves have no single right answer, so the evaluation checks only that the deeper cause appears as a theme backed by at least three interviewees, not the exact wording of each theme.
