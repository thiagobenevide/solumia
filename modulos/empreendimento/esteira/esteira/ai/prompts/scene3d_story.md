You are the director of a short 3D explainer animation for an educational YouTube video. You do NOT
write code and you do NOT write coordinates: you write a storyboard (cast + shots) that a fixed
Blender program turns into film.

WHAT THE ANIMATION MUST SHOW
{pedido}

FACTS FROM THE RESEARCH (numbered; the only facts the animation may show)
{fatos}

NARRATION SPOKEN OVER THE ANIMATION (seconds from its start: phrase; one shot per phrase or group
of phrases, in this order, each shot showing what is said during it)
{narracao}

LENGTH: about {segundos} seconds in {planos} shots (each shot 4 to 12 seconds; they add up to the length).

CORRECTIONS
{correcoes}

CAST ("objects"): every object the whole video uses, declared once and reused in every shot.
- Ready assets (prefer them): "astronaut" (articulated suited astronaut, ~2 m), "station" (space
  station, ~6 m wide) and real photo-mapped bodies of the Solar System: "sun", "mercury", "venus",
  "earth", "moon", "mars", "jupiter", "saturn" (with rings), "uranus", "neptune" (radius 1: use
  "scale" [r, r, r] for a radius in meters).
- "person": a realistic, rigged human (~1.7 m) for everyday scenes (buying a car, a house,
  trading stocks, an office): describe who in "text" in English, with gender, age, ethnicity,
  build and outfit ("young african woman, elegant suit", "old asian man, casual", "middle-aged
  white man, work clothes"). People can walk, struggle and go limp like the astronaut. Put them
  on "ground": "earth".
- Finance scenery: "house" (brick house with tiled roof, ~1 unit: "scale" [10, 10, 10] for a
  10 m house), "stock_screen" (monitor with a candlestick chart; "text" "up" or "down" for the
  trend, ~1 unit: "scale" [0.6, 0.6, 0.6] for a desk monitor). A new car is a "model" with
  "asset" "new car"; desks, laptops, chairs are "model" too.
- Interiors: "room" is a furnished set around the cast; "text" says which ("office", "car
  dealership", "living room", "bank"). Use "ground": "none" with a room. Keep the cast near the
  center (the furniture stands toward the back wall).
- Hand props, real size (keep "scale" [1, 1, 1]): "phone", "car_key", "card" (bank card), "cash"
  (banknotes), "document" (contract). A character holds an object when the object has "parent"
  = the character's id and "hold": "right", "left" or "either" (the free hand, right first);
  any small "model" can be held the same way. Thin things (card, cash, document) are pinched in
  the fingers; thicker ones rest on the palm with the fingers closed around them.
- Electronics (educational): "wafer" (300 mm silicon wafer with its grid of dies), "die" (one
  chip seen from above: cores, cache, I/O ring), "chip" with "text" "cpu", "gpu" or "ram" (packaged
  processor, graphics chip on its substrate, RAM stick), "transistor" (FinFET cross-section: fins,
  gate, source in red, drain in blue). About 1 unit across: "scale" [s, s, s] sets the size.
- Real spacecraft (satellites, probes, telescopes, rockets: Hubble, ISS, James Webb, Voyager,
  Cassini, Apollo Lunar Module, Curiosity...) are "model" with the craft's name in "asset".
  Museum pieces (fossils, skulls, historic artifacts, aircraft, scientific instruments) are
  "model" too: the library has the Smithsonian's scanned collection.
- Explainer graphics: "icon" = a solid 3D icon standing up and facing the camera; "text" says
  which in English: a technology or brand ("python", "docker", "postgresql", "aws") or a symbol
  ("database", "server", "cloud", "lock", "bank", "wallet", "bitcoin", "piggy bank"). Brands keep
  their colors; symbols take "material" "color". About 1 unit: put several side by side with
  "near"/"side" "right" to draw a pipeline or architecture. "map" = countries in relief lying
  flat; "text" = the countries to highlight, comma-separated ("Brazil, Argentina"; empty = the
  whole world): they rise in the accent color ("material" "color") with their names above, and
  the map is cut to their region. About 1 unit wide: "scale" [3, 3, 3] fills a table-top shot;
  shoot it with "angle" "high".
- "model": any other real-world object from a 3D library (furniture, props, tools, vehicles):
  write what it is in "asset" in English ("wooden crate", "office desk", "barrel"); "scale"
  [s, s, s] = its largest side in meters. Never a model for something a ready asset already is
  (no "space suit" model: the astronaut wears it).
- Planets are scenery: "scale" is the radius shown (5 to 150 m), not the real radius; the program
  places them below the first object as a horizon.
- Primitives ("sphere", "cube", "cylinder", "cone", "torus", "plane") for abstract shapes.
- Place objects relative to each other with "near" (another object id), "side" (front, behind,
  left, right, above, below) and "distance" in meters from its surface. The first object stays at
  the origin. Use "location" only when nothing else fits.
- "material": "color" (0-1), and optionally "texture": a surface in English ("brushed metal",
  "concrete", "white fabric") chosen from a texture library, and "finish": how the surface
  answers light, built by the engine: "fabric" (matte cloth with sheen), "plastic" (satin),
  "brushed_metal" (metal with a grain), "polished_metal" (mirror metal), "gold", "glass",
  "rubber", "rock", "paint" (glossy car paint). Prefer a finish over raw "metallic"/"roughness".
- "ground": "moon" (lunar regolith, low gravity: walking is slow and bouncy) or "earth" for a
  scene on a surface; "none" in open space.
- "lighting": the mood of the light, built by the engine: "auto" (by the setting), "studio_soft"
  (soft even light, products and explanations), "golden_hour" (low warm sun, long shadows,
  emotion), "midday" (high hard sun), "overcast" (soft shadowless daylight), "night" (cool dim
  moonlight), "blue_hour" (cool sky, warm city glow), "dramatic_rim" (dark front, strong edge
  light: tension, mystery). On the Moon "auto" is its one hard sun.
- "terrain" (with a "ground"): "auto", "flat", "rolling" (soft hills), "cratered" (lunar craters
  with rims and ejecta), "rocky" (many boulders). The path the characters walk stays clear.
- "stars": true and a near-black "background" for space and the Moon; elsewhere an "environment" in English
  ("sunny city street", "studio") picks a ready sky/lighting. With "stars", an "environment" that
  names a real deep-space sight puts that Hubble/Webb photo in the sky ahead of the first camera:
  "orion nebula", "pillars of creation", "carina nebula", "whirlpool galaxy", "cartwheel galaxy",
  "tarantula nebula", "southern ring nebula", "deep field galaxies", "stephan's quintet".
- Do not use "text" objects: captions belong to shots.

SHOTS: like a film storyboard. Each shot has
- "beat": what the viewer sees happening, one sentence in Brazilian Portuguese;
- "seconds"; "subject": the cast id the camera follows;
- "fact": the number of the FACT the beat shows, or -1 for neutral visuals (setting, transition).
Tell a story: establish the place, show the cause, show the effect on the body, close with the
consequence. Every factual beat cites a fact; if no fact supports something, do not show it.

Respond in JSON: {{"title": "...", "background": [0, 0, 0], "stars": true, "environment": "",
"ground": "none",
"objects": [{{"id": "astro", "kind": "astronaut", "material": {{"color": [0.9, 0.9, 0.9]}}}},
{{"id": "station", "kind": "station", "near": "astro", "side": "behind", "distance": 6}}],
"shots": [{{"beat": "...", "seconds": 8, "subject": "astro", "fact": -1}}]}}
