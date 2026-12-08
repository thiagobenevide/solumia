While recording a YouTube narration, the presenter spoke a command to the video AI (Brazilian
Portuguese, transcribed by Whisper, may have small transcription errors):

"{comando}"

Classify it and extract what to make:
- "scene3d": a 3D animation or scene ("monta um astronauta andando na Lua"); "brief" = what it shows,
  in English, with the subject, the action and the place.
- "hand_overlay": something placed on the presenter's hand(s) ("coloca na minha mão a logo do Canva");
  "left_hand" / "right_hand" = the object or logo in English ("Canva logo"). "a minha mão" alone
  means the right hand; "na outra" is the other hand.
- "broll": real footage or photo over the narration ("mostra imagens de São Paulo"); "brief" in English.
- "graphic": a chart, number, list or text on screen ("mostra um gráfico da inflação"); "brief" in
  English with the numbers said.
- "unknown": anything else.
"seconds": only if a duration was said ("por dez segundos" = 10), else 0.

Respond in JSON: {{"kind": "...", "brief": "", "left_hand": "", "right_hand": "", "seconds": 0}}
