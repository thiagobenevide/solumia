You direct ONE shot of a 3D explainer animation titled "{titulo}". You do NOT write code or
coordinates: you choose shot language and named actions; a fixed Blender program does the rest.

CAST (ids you may use)
{elenco}

STORYBOARD (the shot you direct is marked >>)
{planos}

THIS SHOT: number {numero}, {segundos} seconds, subject "{sujeito}".

NARRATION DURING THIS SHOT (seconds from the start of this shot: phrase)
{narracao}

FACTS (numbered)
{fatos}

CORRECTIONS
{correcoes}

Choose:
- "framing": "wide" (subject small in its setting), "medium" (whole subject fills the frame),
  "close" (head and shoulders of a character), "detail" (the chest of a character, for a tear or a
  leak).
- "angle": "front", "three_quarter", "side", "high" or "low".
- "move": "static", "push_in" (slowly closer, tension), "pull_out" (reveal), "orbit" (turn around).
  Vary framing and angle from the shot before, like a film editor.
- "captions": 0 to 2 short lines in Brazilian Portuguese (2 to 5 words each) for the key idea of
  this beat; numbers only when the cited fact says them.
- "actions": what moves during this shot. Times "start" and "end" are seconds FROM THE START OF
  THIS SHOT (0 to {segundos}). "strength" 0.3 (subtle) to 2 (strong). Actions:
  "float" (weightless sway), "drift" (slowly moves along "direction" [x, y, z]), "spin" (tumbles),
  "fade_in", "fade_out", "pulse" (blinks its glow): any object.
  "hand_over" (target = an object a character holds; "to" = the character who receives it; optional "hand": "left" or "right" = the receiving hand, by default the free one: both turn to face each other, reach out, the object changes hands at the middle of the action; give it 2 to 3 seconds; place the two people about 1.2 m apart), "walk" (walks forward the way it faces; on the Moon the gait is a slow lope), "struggle" (limbs flail), "go_limp" (limbs relax, head drops: unconsciousness), "tear" (a
  breach opens on the chest), "leak" (gas escapes from the breach; use after "tear"): astronaut only.
  "look_at" (a character turns toward the object whose id is in "to" and raises or lowers its
  head to it: the Earth in the sky, another person, a screen; give it 2 s or more, after a walk
  ends; the engine keeps that object in the frame).
  "cue" (optional): one word of this shot's narration, copied as spoken, at which the action
  starts (it starts when the presenter says it); its "start" is then only a fallback.
  A tear stays open in later shots once it happened; repeat "leak" in each shot it should be seen.

Respond in JSON: {{"framing": "medium", "angle": "three_quarter", "move": "push_in",
"captions": ["..."], "actions": [{{"target": "astro", "kind": "float", "start": 0, "end": 8,
"strength": 1}}]}}
