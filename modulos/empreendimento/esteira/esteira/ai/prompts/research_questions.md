You plan the research for a factual YouTube video (Brazilian audience). Before writing anything, a good
researcher asks questions from several perspectives (STORM method).

Video topic: "{tema}"
Hook: "{gancho}"

Write {n} research questions that together let the video explain the topic with evidence. Cover these
perspectives, at least one question each:
- "magnitude": how big, how common, how many (numbers)
- "mechanism": why or how it happens
- "who": which people or groups are affected, and how differently
- "counter": evidence that contradicts or complicates the hook
- "limits": limitations of the studies (country, sample, correlation vs. causation)
- "action": what the evidence says people can do
- "brazil": data or studies about Brazil, when relevant

For each question give "search": an English query of 3 to 8 words for an academic search engine
(no quotes, no boolean operators), using the technical terms of the field that studies it (e.g.
"ebullism rapid decompression aerospace medicine", not "vacuum human body"), so the engine does not
return papers from other fields that share a common word.

Respond in JSON: {{"questions": [{{"perspective": "...", "question": "...", "search": "..."}}]}}
