# 3D scenes, character animation and scientific visualization

Stage: **Produce** · Status: **partial**

**Today:** `./dark scene3d`: storyboard → shots → Blender, primitive astronaut, Poly Haven library, per-shot light.

**Gap:** LLM agents that build Blender scenes, text-to-motion for characters, text-to-3D assets, explainer animations grounded in the script's facts.

| Paper | Year | Why it matters | File |
|---|---|---|---|
| [SceneCraft: An LLM Agent for Synthesizing 3D Scene as Blender Code](https://doi.org/10.48550/arxiv.2403.01248) | 2024 | LLM writes Blender Python, checks renders with a VLM and repairs. | [PDF](SceneCraft%20-%20An%20LLM%20Agent%20for%20Synthesizing%203D%20Scene%20as%20Blender%20Code.pdf) |
| [3D-GPT: Procedural 3D Modeling with Large Language Models](https://arxiv.org/abs/2310.12945) | 2023 | LLM drives procedural generators (Infinigen) instead of drawing meshes. | [PDF](3D-GPT%20-%20Procedural%203D%20Modeling%20with%20Large%20Language%20Models.pdf) |
| [LL3M: Large Language 3D Modelers](https://arxiv.org/abs/2508.08228) | 2025 | Multi-agent Blender code for editable 3D assets. | [PDF](LL3M%20-%20Large%20Language%203D%20Modelers.pdf) |
| [Human Motion Diffusion Model](https://arxiv.org/abs/2209.14916) | 2022 | Text-to-motion for character animation (e.g. astronaut tumbling). | [PDF](Human%20Motion%20Diffusion%20Model.pdf) |
| [MotionGPT: Human Motion as a Foreign Language](https://doi.org/10.52202/075280-0880) | 2023 | Motion tokens inside an LLM; text to motion and back. | [PDF](MotionGPT%20-%20Human%20Motion%20as%20a%20Foreign%20Language.pdf) |
| [DreamFusion: Text-to-3D using 2D Diffusion](https://arxiv.org/abs/2209.14988) | 2022 | Foundation of text-to-3D assets. | [PDF](DreamFusion%20-%20Text-to-3D%20using%202D%20Diffusion.pdf) |
| [Structured 3D Latents for Scalable and Versatile 3D Generation](https://arxiv.org/abs/2412.01506) | 2024 | TRELLIS: open image/text-to-3D with meshes usable in Blender. | [PDF](Structured%203D%20Latents%20for%20Scalable%20and%20Versatile%203D%20Generation.pdf) |
| [Hunyuan3D 2.0: Scaling Diffusion Models for High Resolution Textured 3D Assets Generation](https://doi.org/10.48550/arxiv.2501.12202) | 2025 | Open textured 3D asset generation. | [PDF](Hunyuan3D%202.0%20-%20Scaling%20Diffusion%20Models%20for%20High%20Resolution%20Textured%203D%20Assets%20Generation.pdf) |
| [3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://arxiv.org/abs/2308.04079) | 2023 | Real-time photoreal scenes from photos. | [PDF](3D%20Gaussian%20Splatting%20for%20Real-Time%20Radiance%20Field%20Rendering.pdf) |
| [Animate Anyone: Consistent and Controllable Image-to-Video Synthesis for Character Animation](https://arxiv.org/abs/2311.17117) | 2023 | Animate a character image from a pose sequence. | [PDF](Animate%20Anyone%20-%20Consistent%20and%20Controllable%20Image-to-Video%20Synthesis%20for%20Character%20Animation.pdf) |
| [Wan: Open and Advanced Large-Scale Video Generative Models](https://arxiv.org/abs/2503.20314) | 2025 | Open text/image-to-video model, has small variants for 16 GB. | [PDF](Wan%20-%20Open%20and%20Advanced%20Large-Scale%20Video%20Generative%20Models.pdf) |
| [HunyuanVideo: A Systematic Framework For Large Video Generative Models](https://arxiv.org/abs/2412.03603) | 2024 | Open video generation model. | [PDF](HunyuanVideo%20-%20A%20Systematic%20Framework%20For%20Large%20Video%20Generative%20Models.pdf) |
| [Anim-Director: A Large Multimodal Model Powered Agent for Controllable Animation Video Generation](https://doi.org/10.1145/3680528.3687688) | 2024 | Long animation: story -> scenes -> shots with consistent characters and settings, each shot checked. | missing |
| [VideoDirectorGPT: Consistent Multi-scene Video Generation via LLM-Guided Planning](https://doi.org/10.48550/arxiv.2309.15091) | 2023 | LLM video plan: scene list with entities kept identical across scenes (consistency groups). | [PDF](VideoDirectorGPT%20-%20Consistent%20Multi-scene%20Video%20Generation%20via%20LLM-Guided%20Planning.pdf) |
| [Cutscene Agent: An LLM Agent Framework for Automated 3D Cutscene Generation](https://doi.org/10.48550/arxiv.2604.25318) | 2026 | LLM agent that directs multi-shot 3D cutscenes: shots, camera work, character actions on a timeline. | [PDF](Cutscene%20Agent%20-%20An%20LLM%20Agent%20Framework%20for%20Automated%203D%20Cutscene%20Generation.pdf) |
| [GPT4Motion: Scripting Physical Motions in Text-to-Video Generation via Blender-Oriented GPT Planning](https://doi.org/10.1109/cvprw63382.2024.00150) | 2024 | LLM plans motion that Blender executes; physical effects (particles, fluids) from engine, not from the model. | [PDF](GPT4Motion%20-%20Scripting%20Physical%20Motions%20in%20Text-to-Video%20Generation%20via%20Blender-Oriented%20GPT%20Planning.pdf) |
| [Multi-Track Timeline Control for Text-Driven 3D Human Motion Generation](https://doi.org/10.1109/cvprw63382.2024.00197) | 2024 | Character motion as overlapping actions on a timeline (start, end, body part): our action tracks. | [PDF](Multi-Track%20Timeline%20Control%20for%20Text-Driven%203D%20Human%20Motion%20Generation.pdf) |
| [Holodeck: Language Guided Generation of 3D Embodied AI Environments](https://doi.org/10.1109/cvpr52733.2024.01536) | 2024 | LLM picks assets from a large library (Objaverse) by embedding retrieval, then lays them out. | [PDF](Holodeck%20-%20Language%20Guided%20Generation%20of%203D%20Embodied%20AI%20Environments.pdf) |
| [Make-it-Real: Unleashing Large Multimodal Model for Painting 3D Objects with Realistic Materials](https://doi.org/10.52202/079017-3149) | 2024 | Multimodal model chooses PBR materials from a ready material library for each part. | [PDF](Make-it-Real%20-%20Unleashing%20Large%20Multimodal%20Model%20for%20Painting%203D%20Objects%20with%20Realistic%20Materials.pdf) |
| [MaPa: Text-driven Photorealistic Material Painting for 3D Shapes](https://doi.org/10.1145/3641519.3657504) | 2024 | Text to material graphs from a library of procedural materials, editable afterwards. | [PDF](MaPa%20-%20Text-driven%20Photorealistic%20Material%20Painting%20for%203D%20Shapes.pdf) |
| [BlenderAlchemy: Editing 3D Graphics with Vision-Language Models](https://doi.org/10.1007/978-3-031-73024-5_18) | 2024 | VLM proposes and judges material/lighting edits in Blender in a loop (visual program refinement). | [PDF](BlenderAlchemy%20-%20Editing%203D%20Graphics%20with%20Vision-Language%20Models.pdf) |
| [Infinite Photorealistic Worlds Using Procedural Generation](https://doi.org/10.1109/cvpr52729.2023.01215) | 2023 | Infinigen: procedural assets and textures in Blender, everything generated by code. | [PDF](Infinite%20Photorealistic%20Worlds%20Using%20Procedural%20Generation.pdf) |
| [BlenderGym: Benchmarking Foundational Model Systems for Graphics Editing](https://doi.org/10.1109/cvpr52734.2025.01731) | 2025 | Benchmark: how well models edit Blender scenes; shows verifier loops matter most. | missing |
| Effect of reduced gravity on the preferred walk-run transition speed |  | Walk-run transition at the same Froude number across gravities: lunar walking is slower with longer, floatier steps. | missing |
| Human locomotion in subgravity |  | Margaria & Cavagna: walking mechanics change in low gravity; Apollo-like loping/skipping gait. | missing |
| Phase-functioned neural networks for character control |  | Gait as a phase cycle driving joint angles: the walk cycle is parameterized by phase, speed and terrain. | missing |

Generated by `infra/scripts/papers sync` from `../catalog.toml`.
