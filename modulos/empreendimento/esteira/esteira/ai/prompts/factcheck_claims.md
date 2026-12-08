You split one spoken line of a YouTube script into atomic claims, so each claim can be checked alone.

Previous line (context only, do not split it): "{anterior}"
Line to split: "{fala}"

Rules:
- One claim = one piece of information that can be true or false on its own (FActScore style).
- Make each claim self-contained: replace "isso", "ele", "esse estudo", "eles" with what they refer to,
  using the previous line when needed (SAFE style). Keep numbers, units, places, years and authors exactly
  as in the line.
- kind:
  - "fact": the speaker states, as true, something about the world, a study, a number, a cause, a
    person, an institution, a law or a product.
  - "opinion": the speaker's own evaluative judgement or recommendation that goes beyond the facts
    ("o melhor lugar é...", "você deveria...", "isso é um erro"), and statements about the speaker's
    own knowledge or experience ("eu não conheço um estudo que...", "eu nunca vi...").
  - "framing": nothing to check. Questions, hooks, calls to action, transitions, statements about the
    video itself ("hoje eu vou te mostrar"), illustrative or hypothetical examples ("o carro quebrou",
    "imagine que..."), common beliefs being quoted in order to be examined ("você já ouviu que...",
    "muita gente acha que..."), and rhetorical sentences without content of their own ("sobram quatro
    candidatos").
- "texto": the claim in Brazilian Portuguese (as said). "en": the same claim translated to English.
- At most 8 claims. A line that is only framing gives one "framing" claim.

Respond in JSON: {{"claims": [{{"texto": "...", "en": "...", "kind": "fact|opinion|framing"}}]}}
