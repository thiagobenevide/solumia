# Narration (audio) to timed animations

Stage: **Produce** · Status: **missing**

**Today:** Whisper + forced alignment give word times; the studio maps script blocks to 2D pieces; 3D takes a free-text brief with no clock.

**Gap:** Segment the spoken narration into visual beats, plan shots whose length is the beat's spoken length, anchor each action/caption to the word that triggers it, check sync, place the render on the episode timeline.

| Paper | Year | Why it matters | File |
|---|---|---|---|
| [Write-a-video: computational video montage from themed text](https://doi.org/10.1145/3355089.3356520) | 2019 | Text to timed visual montage: shot selection and timing optimized against the sentences. | missing |
| [Transcript to Video: Efficient Clip Sequencing from Texts](https://arxiv.org/abs/2107.11851) | 2021 | Sequences visual clips sentence by sentence from a transcript, with coherence between consecutive shots. | [PDF](Transcript%20to%20Video%20-%20Efficient%20Clip%20Sequencing%20from%20Texts.pdf) |
| [Data Player: Automatic Generation of Data Videos with Narration-Animation Interplay](https://arxiv.org/abs/2308.04703) | 2023 | Links narration segments to visual elements and schedules each animation to start when its words are spoken. | [PDF](Data%20Player%20-%20Automatic%20Generation%20of%20Data%20Videos%20with%20Narration-Animation%20Interplay.pdf) |
| [WonderFlow: Narration-Centric Design of Animated Data Videos](https://arxiv.org/abs/2308.04040) | 2023 | Narration-centric authoring: animations are anchored to words of the narration, not to absolute times. | [PDF](WonderFlow%20-%20Narration-Centric%20Design%20of%20Animated%20Data%20Videos.pdf) |
| [Data Playwright: Authoring Data Videos with Annotated Narration](https://arxiv.org/abs/2410.03093) | 2024 | Annotated narration (inline tags) turned into timed animations by an LLM. | [PDF](Data%20Playwright%20-%20Authoring%20Data%20Videos%20with%20Annotated%20Narration.pdf) |
| [PresentAgent: Multimodal Agent for Presentation Video Generation](https://arxiv.org/abs/2507.04036) | 2025 | Document to narrated video: visuals and speech synchronized segment by segment, with a VLM evaluator. | [PDF](PresentAgent%20-%20Multimodal%20Agent%20for%20Presentation%20Video%20Generation.pdf) |
| [AniMaker: Multi-Agent Animated Storytelling with MCTS-Driven Clip Generation](https://arxiv.org/abs/2506.10540) | 2025 | Multi-agent storytelling: storyboard, several candidate clips per shot, critic picks the best (best-of-N). | [PDF](AniMaker%20-%20Multi-Agent%20Animated%20Storytelling%20with%20MCTS-Driven%20Clip%20Generation.pdf) |
| [Speech Gesture Generation from the Trimodal Context of Text, Audio, and Speaker Identity](https://arxiv.org/abs/2009.02119) | 2020 | Character body motion driven by the narration's audio and words (co-speech gesture). | [PDF](Speech%20Gesture%20Generation%20from%20the%20Trimodal%20Context%20of%20Text%2C%20Audio%2C%20and%20Speaker%20Identity.pdf) |
| [MotionDiffuse: Text-Driven Human Motion Generation with Diffusion Model](https://arxiv.org/abs/2208.15001) | 2022 | Text to human motion: character actions beyond a fixed action library. | [PDF](MotionDiffuse%20-%20Text-Driven%20Human%20Motion%20Generation%20with%20Diffusion%20Model.pdf) |
| [TextAlive: Integrated Design Environment for Kinetic Typography](https://doi.org/10.1145/2702123.2702140) | 2015 | Text animation synchronized to the timing of speech/song words. | missing |
| [RealityTalk: Real-Time Speech-Driven Augmented Presentation for AR Live Storytelling](https://arxiv.org/abs/2208.06350) | 2022 | Spoken keywords trigger graphics that attach to the presenter's hands/body: the 'logo in my hand' case. | [PDF](RealityTalk%20-%20Real-Time%20Speech-Driven%20Augmented%20Presentation%20for%20AR%20Live%20Storytelling.pdf) |
| Interactive Body-Driven Graphics for Augmented Video Performance |  | Graphics bound to tracked body parts in recorded video (hands, face), authored once and replayed. | missing |
| [Augmented Chironomia for Presenting Data to Remote Audiences](https://arxiv.org/abs/2208.04451) | 2022 | Hand gestures place and move overlays during a presentation video. | [PDF](Augmented%20Chironomia%20for%20Presenting%20Data%20to%20Remote%20Audiences.pdf) |
| [MediaPipe Hands: On-device Real-time Hand Tracking](https://arxiv.org/abs/2006.10214) | 2020 | 21 hand landmarks per frame, local: where a hand-held logo or object is composited. | [PDF](MediaPipe%20Hands%20-%20On-device%20Real-time%20Hand%20Tracking.pdf) |
| [ExpressEdit: Video Editing with Natural Language and Sketching](https://arxiv.org/abs/2403.17693) | 2024 | Natural-language edit commands resolved to a time range and a region of the frame. | [PDF](ExpressEdit%20-%20Video%20Editing%20with%20Natural%20Language%20and%20Sketching.pdf) |
| ScratchThat: Supporting Command-Agnostic Speech Repair in Voice-Driven Assistants |  | Detects and repairs spoken commands mixed into speech: separating 'IA, faz X' from the narration. | missing |
| [Augmented Conversation with Embedded Speech-Driven On-the-Fly Referencing in AR](https://arxiv.org/abs/2405.18537) | 2024 | Speech content retrieves and places visuals on the fly, anchored in the scene. | [PDF](Augmented%20Conversation%20with%20Embedded%20Speech-Driven%20On-the-Fly%20Referencing%20in%20AR.pdf) |
| 1€ Filter: A Simple Speed-based Low-pass Filter for Noisy Input in Interactive Systems |  | Adaptive smoothing of tracked hand landmarks: steady overlay at rest, no lag in motion (hand_overlay.OneEuro). | missing |

Generated by `infra/scripts/papers sync` from `../catalog.toml`.
