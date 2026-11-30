# Sample interviews (synthetic)

These ten customer-discovery interviews are synthetic. Every person, contact detail and conversation is fictional. They were written for this demo with an AI assistant (Claude, Anthropic), as declared in the project's AI Disclosure Statement. No real interview data is used anywhere in this project.

The scenario: a founder is exploring "a tool that automatically chases late invoices for freelancers", and has talked to ten freelancers in four segments (designers, developers, copywriters and a photographer).

We wrote the set so that it tests the agent's checks:

- several interviewer questions are leading or hypothetical (for example "Wouldn't automatic reminders have solved that?");
- in interview 08 the interviewer opens with a long description of the idea, which the interviewer feedback should catch;
- some interviewees contradict the founder's beliefs (for example clients who pay on time, or reminders that were switched off);
- a deeper cause (unclear scope and moving approvals) competes with the founder's own explanation;
- some interviewees make real commitments (an introduction to other freelancers, sharing a contract, a follow-up call), while others only give compliments or promises ("it sounds like a nice idea", "I'd pay for that today");
- the customer groups are uneven (four designers, three developers, two copywriters, one photographer), so the breakdown by group has thin groups to point out;
- fictional contact details (an `example.com` address and an all-zero phone number) exercise the personal-data scrub.

`planted_cases.json` lists every test case we wrote into the set on purpose, with the interview and turn it is in. `evidence_ledger/evaluation.py` scores a run against it, and the app shows the score in the "Test cases" tab.

`founder_beliefs.json` also holds the sample founder's planned interview questions, for the question check. They mix good questions with typical mistakes: a leading question, a question about price, a pitch, a yes-or-no question and a double question.

## File format

Each file has a short header, a line with three dashes, then the conversation:

```
Interview: 01
Interviewee: <full name, removed before any AI step>
Role: <role>
Segment: <segment used for the evidence checks>
Experience: <free text>
Location: <free text>
Date: <YYYY-MM-DD>
Redact: <other person names to remove, separated by semicolons>
---
Interviewer: <question>
<Interviewee first name>: <answer>
```

In the app, the founder types their own beliefs before the analysis starts. The app also reads transcripts in other formats (caption files, Otter exports, Word documents), as described in the project README.
