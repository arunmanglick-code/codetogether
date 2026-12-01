FALLBACK_PROMPT = """\
The system was unable to find sufficient evidence to answer the following question.

Question: {question}

What was tried:
- Knowledge base retrieval: {kb_status}
- Web search: {web_status}

Generate a response that:
1. Acknowledges the question could not be fully answered.
2. Briefly explains why (insufficient KB and web evidence).
3. Suggests how the user might rephrase or narrow their question for better results.
"""
