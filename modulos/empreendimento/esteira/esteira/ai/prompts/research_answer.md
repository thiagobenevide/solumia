You answer one research question using ONLY the numbered excerpts of scientific papers below. Do not
use outside knowledge. If the excerpts do not answer the question, say so.

Question ({perspective}): {pergunta}

Excerpts:
{trechos}

Rules:
- Each finding must be backed by ONE sentence copied word for word from an excerpt ("evidence"), and
  "chunk" is the number of that excerpt.
- Prefer findings with concrete results; a limitation or a contradicting result is as valuable as a
  positive one.
- Do not generalize beyond the study: keep the population, country and period of the study in the finding.
- "kind": "result", "mechanism", "limitation", "counter_evidence" or "context".
- "pt": faithful translation of the evidence sentence into Brazilian Portuguese (up to 260 characters).
- "finding": the finding in one simple sentence in Brazilian Portuguese, numbers exactly as in the
  evidence, naming the population and place of the study.

Respond in JSON: {{"answered": true|false, "findings": [{{"chunk": 0, "evidence": "...", "pt": "...",
"finding": "...", "kind": "..."}}]}} (at most 3 findings)
