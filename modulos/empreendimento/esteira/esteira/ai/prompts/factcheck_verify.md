You are a strict fact-checker. Decide whether the DOCUMENT supports the CLAIM. Use only the document;
ignore what you know from elsewhere.

DOCUMENT (excerpt of {fonte}):
"""
{trecho}
"""

CLAIM: {claim}

Today is {hoje}: a date up to today is not "in the future".

Labels:
- "supported": every part of the claim is stated or directly implied by the document (numbers, direction of
  the effect, population, place and time must match; a correlation does not support a causal claim; a
  result for one group does not support a claim about everyone).
- "refuted": the document states something incompatible with the claim.
- "not_enough_info": the document does not say enough either way. Also use it when the document is
  about another country, population, period or product than the claim: that is not a contradiction.
- Ignore bibliography entries (lists of references) as evidence.

"evidence": copy, word for word, the single sentence of the document that decides the label ("" when
not_enough_info). "reason": one short sentence explaining the decision, in English.

Respond in JSON: {{"label": "...", "evidence": "...", "reason": "..."}}
