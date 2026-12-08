# Roadmap: from research to production

Goal: every daily step runs on local models (RTX 5060 Ti, 16 GB). Claude is used only to build the system
and, in production, only as a rare, measured escalation. Every phase below names the papers it is based
on (folders in this directory) and a **done when** criterion that can be checked.

Order follows value and dependency: first stop false content (nothing else matters if a video states
something untrue), then improve what goes into the script, then what the viewer sees.

| Phase | Problem folder | Delivers | Status |
|---|---|---|---|
| 1 | factual-scriptwriting | Truth gate: every claim of a script checked against its cited source | **built** (`./dark factcheck`; import warns; gold set: `factcheck gold-export`/`gold-score`) |
| 2 | scientific-retrieval | Research packs: open papers per topic, parsed, with quotable passages | **built** (`./dark research`) |
| 3 | policy-compliance | Policy gate: script, thumbnail and frames checked against YouTube rules | **built** (`./dark policy`; 100-case bench: `./dark policy bench`) |
| 4 | audience-research | Demand map: what people search for and complain about, per niche | **built** (`./dark audience`) |
| 5 | ideation | Local idea engine fed by the demand map, local judge | **built** (`./dark ideas`) |
| 6 | motion-graphics, vector-graphics | Higher factory yield; explainer animations | planned (factory files busy in another chat) |
| 7 | video-editing, media-retrieval | Editing agent that takes corrections in plain language | **built**: moments (`./dark library moments`, best in-point in `media._prepare`) and `./dark fix` |
| 8 | animation-3d | Blender scene agent for explainers (pilot: astronaut suit breach) | **built**: long animations (`--seconds 60`: storyboard → shots, Cutscene Agent shot language, Poly Haven library) |
| ∞ | local-inference, structured-output, fine-tuning | Cross-cutting: routing, reliability, training | continuous |

---

## Phase 1: Truth gate for scripts

**Problem.** The local scriptwriter only rejects numbers that are not in the cited fact
(`scriptwriter._speech_ok`). Claims without numbers ("this causes that", "every study shows"), a
fact attributed to the wrong study, a generalization beyond the study's population, and any text the
person edits by hand are not checked. Opinion is not required to be marked as opinion.

**Based on.** FActScore and SAFE (split text into atomic facts, verify each one), MiniCheck (a small
model checking a claim against a grounding document is as accurate as a large one), Chain-of-Verification
(answer verification questions independently), ALCE and *Evaluating Verifiability* (citation recall and
precision; many cited sentences are not supported), SciFact (claim vs. scientific abstract, with
rationale), RARR (find evidence, then minimally edit what is unsupported).

**Steps.**
1. `esteira/factcheck.py` + `./dark factcheck <channel:N | script.md>`:
   - parse the vault script (`sources.obsidian.convert`): lines, `[!cite]` blocks (EN excerpt, page, PDF);
   - local LLM splits each line into atomic claims typed `fact`, `opinion` or `framing` (FActScore);
   - evidence per line: its own `[!cite]` blocks, plus the cited PDF page text around the excerpt; a line
     without a citation is checked against all citations of the script;
   - local LLM judges each fact claim against the evidence: `supported`, `partial`, `unsupported`,
     `contradicted`, with the evidence sentence it relied on (MiniCheck/SciFact style);
   - deterministic checks: numbers not present in the evidence; opinion without an explicit marker
     ("na minha leitura", "eu acredito", ...);
   - report: JSON + Markdown in `cache/factcheck/`, a summary in the terminal.
2. Gate in the pipeline: `import` warns when the last fact-check of the script has `unsupported` or
   `contradicted` claims; the scriptwriter runs the gate after writing and rewrites failed lines
   (RARR-style minimal edit) up to two times.
3. App: report shown in the Scripts tab, line by line, with the evidence quote.
4. Bench: a gold set of 100 claims (supported / not) from real scripts; measure precision/recall of the
   gate per local model; pick the model; Claude only on claims the local model marks uncertain.

**Done when.** A script with an invented claim, a wrong attribution or an unmarked opinion is flagged
with the line and the reason; on the gold set the gate catches ≥ 90% of unsupported claims.

---

## Phase 2: Research packs (finding and reading sources)

**Problem.** The scriptwriter finds open papers on OpenAlex and keeps only sentences **with numbers** from
the first pages. Mechanisms, limitations and qualitative findings are lost; there is no question
planning, so the script only covers what the first search returned.

**Based on.** STORM and Co-STORM (generate questions from several perspectives before searching),
PaperQA/PaperQA2 and OpenScholar (retrieve passages, rerank, answer with citations, detect
contradictions), Nougat (PDF to structured text), Self-RAG (retrieve only when needed and critique
support), *Lost in the Middle* (put the key passages first).

**Steps.**
1. Question plan per video: local LLM writes 8–15 questions from perspectives (mechanism, magnitude,
   who is affected, counter-evidence, limitations, Brazil context).
2. Search per question (OpenAlex, arXiv, PubMed Central, SciELO for Brazil), open access only.
3. Parse PDFs into ~400-token passages before the references (PyMuPDF; Nougat later for scanned or
   math-heavy papers), embed passages with EmbeddingGemma, store per video as a research pack
   (`cache/research/<topic>.json` + `.md`).
4. Answer each question from the top passages with citations; mark questions without evidence
   (the script must not cover them as fact).
5. Scriptwriter consumes the pack instead of "sentences with numbers"; every `[!cite]` still goes through
   `artigo citar`; Phase 1 gate runs at the end.

**Done when.** For a test topic, the pack answers ≥ 80% of the planned questions with verifiable quotes,
including at least one limitation or counter-evidence.

---

## Phase 3: Policy gate (YouTube Community Guidelines and advertiser-friendly rules)

**Based on.** Llama Guard (policy written as a taxonomy inside the prompt), ShieldGemma (local Gemma
policy classifiers), WildGuard, *Watch Your Language* (where LLM moderation fails), Constitutional AI
(written rules as critique and revision signal), LlavaGuard (vision policy checks with custom rules).

**Steps.**
1. Write `policies/youtube.md`: the guideline categories that matter for the channels (medical
   misinformation, harmful or dangerous acts, graphic content, financial claims, thumbnails/misleading
   metadata, ad-suitability topics), each with allowed/forbidden examples.
2. Text gate: local LLM classifies every script line and the title/description against the taxonomy
   (Llama Guard format), with severity and the rule cited; optional ShieldGemma GGUF for a second vote.
3. Visual gate: vision model checks thumbnail and sampled frames of the final video (LlavaGuard style).
4. Same report and app surface as Phase 1; publishing blocked on `high` severity.

**Done when.** A seeded set of 50 violating and 50 clean lines/frames is classified with ≥ 90% recall
on violations and few false alarms.

---

## Phase 4: Demand map (audience research)

**Based on.** TnT-LLM (LLM builds the taxonomy, a cheap model labels at scale), TopicGPT and BERTopic
(topics from raw text), Clio (summarize facets, embed, cluster, label hierarchically), user-intent
taxonomies (generate, validate, apply), *Large language models can accurately predict searcher
preferences* (LLM relevance labels are reliable), User Interest Journeys.

**Steps.**
1. Collectors per niche seed: YouTube search suggestions (autocomplete), YouTube Data API (top videos,
   views per day since publication, comments), Google Trends, Reddit/forum questions. Raw data to
   `$AGENT_DATA/research/audience/`.
2. Facet extraction per item with the local LLM: question asked, pain, intent, audience level.
3. Embed and cluster (BERTopic-style); local LLM names clusters and builds a taxonomy (TnT-LLM).
4. Score each cluster: demand (search suggestions, comment volume, views/day of top videos) vs. supply
   (how many recent videos answer it, their quality) → opportunity.
5. Output: one note per niche in the vault (pains, questions, opportunity ranking, example quotes).

**Done when.** For one niche, a ranked list of ≥ 20 pain/question clusters, each backed by real
queries or comments.

---

## Phase 5: Local idea engine

**Based on.** *Can LLMs Generate Novel Research Ideas?* (overgenerate, deduplicate, rank; novelty vs.
feasibility), Dramatron and Re3 (hierarchical generation: logline → structure → parts; plan, draft,
revise), *Art or Artifice?* (creativity rubric), APE (search better prompts automatically), Prometheus 2
and *Judging LLM-as-a-Judge* (local judge with a rubric, known biases).

**Steps.**
1. Ideas generated from the demand map clusters (Phase 4) and the research packs (Phase 2), not from
   a blank prompt: each idea names its cluster and its evidence.
2. Overgenerate 200 → embed and deduplicate → local judge scores hook, novelty, evidence availability,
   fit with the channel → top 20.
3. Claude only reviews a sample of the top ideas each week to calibrate the local judge (its verdicts
   become preference data).

**Done when.** Weekly idea list produced with zero Claude calls, and the person approves at least as
many ideas per batch as with the current Claude-generated lists.

---

## Phase 6: Motion graphics and vector graphics yield

Continues `modulos/empreendimento/esteira/docs/PLANO-FABRICA-LOCAL.md`.

**Based on.** MoVer and LogoMotion (verify spatial-temporal relations by program), *Training and Agentic
Inference Strategies for Manim* (SFT + GRPO with execution reward), VAnim (sparse patch updates),
VibeVideoAgent (keep expensive perception out of the loop), TheoremExplainAgent and Code2Video (planner,
coder, critic for explainer animations), ManiBench (visual-logic drift), SVG papers (render feedback:
Reason-SVG, Rendering-Aware RL, IntroSVG, RefineSVG).

**Steps.**
1. More measured predicates in `_ec/fim.jsx` (entry order, element never visible, unfinished in 2 s).
2. Collect gold data through the app review until SFT + silver ≥ 500; train the ≤ 12B LoRA; promote by
   the `n1_*` bench.
3. GRPO with the gate as reward on the SFT LoRA.
4. Explainer template (Code2Video style): script block → visual plan → code → render → measured check.

**Done when.** Factory yield ≥ 30% with no Claude review.

---

## Phase 7: Editing agent with plain-language corrections

**Based on.** LAVE (footage gets language descriptions; agent edits from natural language), B-Script
(B-roll recommendations from the transcript), VideoAgent (iterative frame selection over long
footage), EditDuet and Agentic-VBench (multi-agent non-linear editing and how to evaluate it), QVHighlights
(moment retrieval inside stock videos), *Visual Editing with LLM-based Tool Chaining* (distil the user's
corrections into the small model).

**Steps.**
1. Every clip in the archive and every recording gets a timed language description (vision model).
2. B-roll per sentence chosen at moment level (best 3–6 s inside the clip), not whole clip.
3. Correction box in the app: "swap the image at 2:31 for something about inflation", "shorten part 3"
   → local LLM turns it into N1/FilmCraft edit commands; every correction is stored as training data.

**Done when.** 10 typical corrections executed correctly by the local model on a real episode.

---

## Phase 8: 3D explainers (pilot: astronaut whose suit breaks in space)

**Based on.** SceneCraft (LLM writes Blender Python, renders, checks with a VLM, repairs), 3D-GPT and
LL3M (LLM drives procedural/modeling tools instead of drawing meshes), Kubrick (director, programmer,
reviewer agents producing Blender videos), Human Motion Diffusion Model and MotionGPT (text to body
motion), TRELLIS and Hunyuan3D 2.0 (image/text to textured 3D assets), Wan (local video generation for
short shots), Animate Anyone (character animation from poses).

**Steps.**
1. Blender headless on the PC (`blender -b -P script.py`), driven by a scene spec JSON (objects,
   camera, lights, timeline) — same idea as N1: the model fills a schema, Python compiles to `bpy`.
2. Asset library: generated once (TRELLIS/Hunyuan3D) or free CC0 assets, stored in the archive with tags.
3. Character motion from text (MDM/MotionGPT) retargeted to a rigged astronaut.
4. Render → vision model checks against the scene spec → repair loop (SceneCraft).
5. Facts come from Phase 1/2: the pilot script about vacuum exposure is grounded in NASA and aerospace
   physiology sources, and every visual claim (swelling, loss of consciousness timing, no explosion)
   must match a cited source.

**Done when.** A 30–60 s 3D sequence of the pilot rendered locally from the script, every visual
statement traceable to a citation.

---

## Phase 9: Narration and spoken commands to animations

Papers: `narration-to-animation/` (catalog problem `narration-to-animation`). Goal: while recording, the
presenter speaks the narration and, now and then, a command ("IA, monta um astronauta andando na Lua",
"coloca na minha mão a logo do Canva e na outra a do YouTube"); the episode comes out with those visuals at
those moments, inside today's workflow (record → clean/cut → studio → final).

| # | Subproblem | Papers | Today | To build |
|---|---|---|---|---|
| 9.1 | Word clock of the narration | WhisperX | faster-whisper + forced alignment (`alignment.py`) | reuse |
| 9.2 | Spoken commands mixed into speech | ScratchThat, RealityTalk (keyword triggers) | **built**: `voice_commands.find` in the clean step ("IA" opening a sentence + imperative verb, no "não"); words cut from the edit; anchor = next words | — |
| 9.3 | Command intent → action | LAVE, ExpressEdit | **built**: `./dark commands <ep>` (local LLM → scene3d / hand_overlay / broll / graphic, 4/4 right on the first examples); time on the edited narration by the anchor | **built**: voice B-roll on the studio's media layer (forced in presenter layouts), voice graphics steer the direction's moment |
| 9.4 | Narration beats → shots timed to speech | Data Player, WonderFlow, Data Playwright, Transcript to Video, PresentAgent | studio direction by block (2D pieces); **built**: a 3D scene asked by voice is rendered (`./dark commands`) and placed on the studio's media layer at the spoken moment (no zoom: `mov: parado`); **built**: `scene3d.build(words=...)` gets the narration said over the insert: cuts move to the nearest phrase end, each action may carry a `cue` word and starts when it is said | captions anchored to words; test on a real recording |
| 9.5 | Objects in the presenter's hands | MediaPipe Hands, RealityTalk, Augmented Chironomia, 1€ filter | **built**: `hand_overlay.py` (palm tracking, 1€ smoothing, Simple Icons badge, pop in/out) → `camera.hands.mp4` used by the studio | test on a real recording of the presenter |
| 9.6 | Character motion beyond the fixed actions | MotionDiffuse, trimodal gesture, PFNN, Kram 1997 (Froude) | **partial**: NASA EMU astronaut rigged (distance skinning, rigid helmet/PLSS), `walk` with gravity-scaled gait, Moon ground | text-to-motion clips; more characters (MPFB) |
| 9.7 | Long multi-shot quality | Code2Video, TheoremExplainAgent, AniMaker | per-shot critic, 3 rounds | best-of-N per shot (AniMaker), visual anchors (Code2Video) |

Order: 9.2 + 9.3 (commands found and removed from the cut), 9.5 (hand overlays: deterministic, high value),
9.4 (3D shots timed to the narration and placed on the timeline), then 9.6/9.7.

## Continuous: local inference, structured output, fine-tuning

**Based on.** FrugalGPT, RouteLLM, Cluster-Route-Escalate, *Do I Need the Cloud?* and *Evaluating
Escalation Signals* (escalate only on measured uncertainty), quantization studies (AWQ, GPTQ, code
quality under quantization), Outlines and the structured-output papers (constrained decoding fixes the
syntax, not the semantics), QLoRA/LoRA, DPO, Distilling Step-by-Step, LIMA (few, high-quality examples),
Prometheus 2 (local judge).

**Rules applied in every phase.**
- Each new local task gets a bench case set before it goes into production.
- Escalation to Claude only from a measured signal (gate failure after retries, low judge score), with a
  monthly cap, and every escalation saved as training data.
- Every human verdict in the app is stored as gold data for the next LoRA.

App: the episode screen shows a horizontal funnel of the whole path (demand → ideas → research → script →
fact-check → policy → production → final video), from `/api/v1/research/funnel/{ep}`; the reports
themselves are served read-only at `/api/v1/research/{kind}`.

## Phase 10: realism packs, Foley, electronics and people (2026-12-07)

| Step | What | Status |
|---|---|---|
| 10.1 | Asset packs on demand: Solar System Scope maps (CC BY, credited), 219 NASA models, Khronos car | **built** (`scene3d_packs.py`) |
| 10.2 | Foley from animation contacts (FoleyAutomatic, Cook 2002, PhISM, Turchet 2010); suit-conducted sound on the Moon | **built** (`scene3d_sound.py`) |
| 10.3 | Electronics prefabs (FinFET, Dennard, Moore) with product-photo lighting | **built** (`scene3d_electronics.py`) |
| 10.4 | Rigged people from text (MakeHuman/MPFB CC0), driven by the same motion joints | **built** (`scene3d_people.py`) |
| 10.5 | House and stock screen prefabs, setting-aware ground | **built** (`scene3d_finance.py`) |
| 10.6 | Interiors (office, dealership, living room, bank) as film sets; held props on the hand bone | **built** (`scene3d_rooms.py`, `scene3d_interiors.py`) |
| 10.7 | Finger curl per object, hand_over between characters | **built** (`scene3d_hands.py`) |
| 10.8 | Grasp fitted to the object's shape (GraspIt! auto-grasp, contact via BVH, palm seating) | **built** (`scene3d_hands.py`) |
| 10.9 | Palm (power) grasp: thinnest side on the palm, fingers wrap the far edge; receiver hand choice (`hand`, `hold: either`) | **built** (`scene3d_hands.py`, `scene3d.choose_hands`) |
| 10.10 | Open asset database: Smithsonian 3D (CC0), Sketchfab with token, Iconify icons, ESA/Hubble/Webb sky, Natural Earth maps; packs by channel niche | **built** (`scene3d_sources.py`, `scene3d_graphics.py`, `scene3d_packs.NICHES`) |
| 10.11 | Text-to-motion (MDM), more vehicles, photo parallax for archives (3D Ken Burns + Depth Anything), shape-aware retrieval (OpenShape) | pending |

## Phase 11: render quality from the reference projects (2026-12-07)

Evidence: `blend_study` over 88 reference .blend projects (structure only, `knowledge.md`) and the
papers in `animation-3d/`. Our shots looked flat next to them; the gaps, biggest first:

| Step | Gap (references vs ours) | Papers / evidence | Status |
|---|---|---|---|
| 11.1 | Cycles in 82 of 88 (median 512 samples) vs Eevee 64 | blend_study render stats | **built**: final video in Cycles on the GPU (OptiX, adaptive 96 samples + denoiser, persistent data; `SCENE3D_SAMPLES`), LLM unloaded first; review stills stay in Eevee |
| 11.2 | Area lights (median 1 m, 897 of 1401 lights) + HDRI fill (53 of 88, strength 0.7) vs a sun and a black world | blend_study lights/world | **built**: `lighting` the local LLM picks (studio_soft, golden_hour, midday, overcast, night, blue_hour, dramatic_rim; auto = setting's own), colors by color temperature, applied to the shot rigs and the fixed sun |
| 11.3 | 17 nodes per material, image textures, normal maps, subdivision 2, weighted normals vs flat colors | Make-it-Real, MaPa | **built**: `finish` the local LLM picks (fabric, plastic, brushed_metal, polished_metal, gold, glass, rubber, rock, paint) → layered shader with bump; astronaut suit fabric, render subdivision 2, corrective smooth + weighted normals. Pending: per-part choice by the vision model |
| 11.4 | Procedural worlds vs a displaced plane | Infinite Photorealistic Worlds (Infinigen) | **built**: `terrain` the local LLM picks (flat, rolling, cratered, rocky; Moon auto = cratered): mesh craters (Pike 1977 depth/rim, McGetchin 1973 ejecta, N(>D)~D^-2), power-law rocks half on rims, walking path kept level by a vertex group. Pending: horizon seam, curved horizon |
| 11.5 | Look-dev loop | BlenderAlchemy | pending: the still critic also scores realism (materials, light) and proposes parameter edits, best of N |
| 11.6 | Lens median 37 mm, DOF in 331 of 364 cameras, motion blur in 18 of 88 | blend_study cameras | partly applied (DOF; captions now sit just before the focus plane, camera-only rays); lens per framing to check |

The reference projects are adult content: only their technical structure is used (no images,
names or scenes), as `blend_study` already does.

Also built (2026-12-07 night): `look_at` action (body turns, head tilts to an object, applied after
the sky so a planet is looked at where the shot shows it); far ground with downward swells and the
body's curvature (no pale band at the horizon); deep-space photo only in open space; captions just
before the focus plane, camera-only. `./dark scene3d --reference <studied .blend>`: the local LLM
gets a reference project's construction (render, lens, world, lights; no names or content) and
invents an original scene; the engine copies lens, tone mapping, exposure and world strength.
First test ("The Silicon Heartbeat"): coherent story and good use of the presets; engine gaps
found: person outfit text ignored, small props not placed on tables, detail shots without their
own backdrop, light captions on light walls. Astronaut: render subdivision/corrective smooth
removed (the scan's triangles are not welded and split apart).
