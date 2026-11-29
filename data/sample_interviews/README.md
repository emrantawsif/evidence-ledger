# Sample interviews (synthetic)

These ten customer-discovery interviews are **synthetic**. Every person, contact detail and conversation is fictional. They were written for this demo with an AI assistant (Claude, Anthropic), as declared in the project's AI Disclosure Statement. No real interview data is used anywhere in this project.

The scenario: a founder is exploring "a tool that automatically chases late invoices for freelancers", and has talked to ten freelancers in four segments (designers, developers, copywriters and a photographer).

The set is built to test the agent's critical-thinking features:

- several interviewer questions are leading or hypothetical (for example "Wouldn't automatic reminders have solved that?");
- some interviewees contradict the founder's beliefs (for example clients who pay on time, or reminders that were switched off);
- a deeper cause (unclear scope and moving approvals) competes with the founder's favourite explanation;
- fictional contact details (an `example.com` address and an all-zero phone number) exercise the personal-data scrub.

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

`founder_beliefs.json` holds the founder's beliefs used in the demo. In the app, the founder types their own beliefs before the analysis starts.
