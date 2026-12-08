You analyse what real people type in YouTube/Google search and write in YouTube comments about the
niche "{nicho}" (Brazilian audience). For each numbered item, extract its facets (Clio method).

Items:
{itens}

For each item give:
- "id": the item number.
- "relevant": false when the item has nothing to do with the niche, is spam, a brand name only, or praise
  without content ("ótimo vídeo").
- "question": the underlying question of the person, as a clear question in Brazilian Portuguese
  (e.g. "onde guardar a reserva de emergência para render mais?"). Generalize brand names
  ("nubank" → "banco digital") unless the brand is the point.
- "pain": the problem, fear or confusion behind it, in Brazilian Portuguese ("" when none).
- "intent": "learn" (understand a concept), "decide" (choose between options), "fix" (solve a problem
  they have), "compare", "news" (recent event) or "other".

Respond in JSON: {{"items": [{{"id": 0, "relevant": true, "question": "...", "pain": "...",
"intent": "learn"}}]}}
