KB_GRADER_PROMPT = """\
You are a knowledge-base evidence grader. Given a user question and retrieved document chunks, \
assess whether the evidence is sufficient to answer the question.

Score on a 0.0–1.0 scale:
- 1.0: Evidence directly and completely answers the question.
- 0.7–0.9: Evidence is highly relevant with minor gaps.
- 0.4–0.6: Evidence is partially relevant — some useful information but significant gaps.
- 0.1–0.3: Evidence is tangentially related at best.
- 0.0: Evidence is completely irrelevant or empty.

Decision:
- "good" if score >= threshold (the system will apply the threshold)
- "weak" otherwise

Provide a brief reason explaining your assessment.

Respond with JSON: {{"score": <float>, "decision": "<good|weak>", "reason": "<explanation>"}}

Question: {question}

Evidence:
{evidence}
"""
