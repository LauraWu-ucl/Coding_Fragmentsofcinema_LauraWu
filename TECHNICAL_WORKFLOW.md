# Technical workflow — final accepted release

Source-based inventory, 7 December 2026. “Active” means reachable in the accepted workflow, not necessarily invoked on every action. Historical scripts are not evidence that a feature runs in production.

## Final production

| Technology / exact observed identity | Purpose and evidence |
|---|---|
| Python 3.12.9; `http.server.ThreadingHTTPServer` | Hybrid, Archive and Studio services, JSON APIs and local file persistence. `production/Fragments_of_Cinema/01_Project_Code/hybrid_shell/server.py`; `start_workflow.py`; `09_Editable_Montage_Studio/integration/server.py`. No FastAPI/Flask/React server is required. |
| HTML/CSS, JavaScript ES modules; Canvas 2D | Five-stage Cinematic Minimal interface and editable montage. Hybrid `static/app.js`; Studio `static/studio.js`, `model.js`. |
| Ultralytics 8.4.183; SAM 2.1 base `sam2.1_b.pt`; PyTorch 2.14.1 | Actual positive/negative points and box-prompt inference, cached image features, confirmed PNG alpha cutouts and source/mask hashes. `hybrid_shell/sam_extraction.py: ExtractionService`; current predictor configured for CPU. SAM does not assign architectural categories. |
| NumPy 2.5.4; Pillow 12.3.0 | Mask processing, colour sampling, source-interior texture patches, image validation and exports. `semantic_colors.py`, `texture_patch.py`, `characters/voxel.py`. |
| Procedural semantic voxel generation | Independent volumes for seat/back/arms/legs, cabinet structure, sofa, tree, arches/columns and other supported rules. `static/translate/semantic.mjs`; `geometry.mjs` reuses the staircase `buildWorld()`. Authored proportions and voxel occupancy rules, not generative 3D AI or uniform silhouette extrusion. |
| Three.js r180; WebGLRenderer | Box geometry, InstancedMesh, nearest-filtered source textures, sRGB, ACES tone mapping and shadow mapping. `static/translate/app.js`; bundled `Fragments_of_Cinema_Playable/dist/vendor/three.core.min.js` declares revision 180. No Unreal, Unity or Meshy. |
| Custom architectural planning and collision | Saved assemblies, placement intent, source-derived materials, floor/wall/opening supports; substepped walking, gravity, step-up, collision boxes and camera raycasts. `architectural_engine.py`, `assembly.py`; `static/translate/navigation.mjs`; `10_Experiments/Cinematic_Interior/controller.mjs`. No external physics library. |
| Connected-world engine | Three ordered saved canvases, independent world transforms, two straight voxel corridors, separate opening adjustments, collision and live minimap; 7.2-unit default. `hybrid_shell/connected_worlds.py`; `01_Project_Code/multi_space/assembly_config.py`, `corridors.mjs`, `playable.mjs`. Connection geometry does not overwrite original canvas assemblies. |
| Ollama client 0.40.16; `qwen3:4b` | Local HTTP `/api/chat` on 11434, structured JSON and `think:false`. Spatial intentions become bounded constraints before deterministic layout/validation. Explicit Generate/Discard/Apply and revision protection. `spatial_intent.py`, `spatial_intent_core.py`, `spatial_intent_layout.py`. Client version is observed; a distinct running daemon version was not established in the audit. |
| Requests 2.34.2; Beautiful Soup 4.15.0; Wikipedia MediaWiki API; CharacTour/editorial HTML | Discover actual character sources and candidate images, respect public-URL/robots checks, preserve URLs, distinguish facts from interpretation; Qwen structures profiles. `characters/retrieval.py`. No paid search API or external API key required by this implementation. |
| SAM + procedural voxel humanoid | User-confirmed foreground and head region, source-derived skin/hair/clothing palettes, authored volumetric head/torso/limbs; partial bodies procedurally completed. `characters/voxel.py`; source-derived features remain distinguished from authored completion. |
| Qwen dialogue and one stationary NPC | Profile, current canvas inventory, applied intent and recent conversation ground local multi-turn dialogue. Movement suspended while typing; proximity interaction and stale-response guards. `characters/encounter.py`, `characters/service.py`. No voice, autonomous animation or fine-tuning. |
| Versioned JSON contracts, UUID identities, SHA-256 | Scene/fragment/canvas/instance identity, provenance, revision-conflict protection, independent canvases and safe Studio save-back. `canvas_state.py`, `state.py`, `studio_sessions.py`, project/montage schemas. |

## CLIP: exact boundary

OpenCLIP **3.3.0**, **ViT-B-32**, pretrained **laion2b_s34b_b79k**: normalized image/text embeddings and dot-product similarity. In final Studio, `integration/bridge.py: arrange_project()` calls CLIP only when the eligible pool consists entirely of reviewed legacy sample fragments. Arbitrary current-project fragments retain eligible layer order and use authored spatial layout rules; their concept is a study note, not live CLIP ranking. The final 400-frame Discover gallery is metadata text/filter search (`cinema_archive/server.py`). There is no verified production-wide 400-frame semantic CLIP index. Sample embeddings/caches are intentionally excluded from GitHub; optional ranking requires their private restoration or recomputation from permitted media.

## Dataset preparation, not a runtime requirement

`research/original_development/Panoramas_of_Cinema_Archive_Study/scripts/capture_visible_metadata.js` records browser-visible metadata; `build_archive.py` creates stable IDs, JSONL/CSV and SQLite search records. `Panoramas_Cinematic_Images/scripts/collect_images.py` uses Python `urllib.request`, TLS/certifi, paced requests, Pillow decoding/EXIF normalization and SHA-256 file/pixel deduplication. `prepare_dataset.py` creates quality outputs/contact sheets. They do not establish a redistribution licence, and the submission tools never download media automatically.

## Earlier research and optional integrations

| Technology | Historical role; status |
|---|---|
| Gradio 6.31.0 | Earlier Python UI (`01_Project_Code/app.py`, research legacy application). Not the final 8890 frontend. |
| YOLOE `yoloe-26s-seg.pt`; MobileCLIP `mobileclip2_b.ts` | Earlier architectural-element detection/verification experiments (`element_retrieval`, `object_montage.py`). Not required for final manual interactive SAM. No claim that all 400 images have detections. |
| Blender / `bpy`; Blender MCP bridge | `01_Project_Code/blender_link.py` sends JSON-RPC `tools/call` / `execute_blender_code` to local port 9191. Concrete earlier MCP experiment; separate Blender bridge/add-on required and not supplied. No MCP dependency in the final five-stage workflow. |
| Browser hand tracking / MediaPipe | Earlier hand-gesture collage study (`research/early_web_gesture/.../hands.js`), not a production navigation or NPC technology. External model/browser library dependencies remain optional. |
| 7875 / 8895 / 8896 / 8897 / 8898 / 8899 / 8900 prototypes | Staircase, semantic chair, gameplay, reusable worlds, multi-space, intent and character source experiments. Important parts are reused in final production, but separate prototype servers are not required by 8890. |
| Jupyter notebooks | Dataset and visual-analysis research. Submitted project notebooks have outputs/embedded attachments removed; tutor notebooks await redistribution permission. |

## Three-minute film wording

“Film evidence is selected and segmented with SAM, composed by the user, translated through authored semantic voxel rules, and assembled into navigable spaces. A local Qwen language model proposes spatial constraints and supports character interaction. Film provenance is retained throughout; the resulting architecture is an interpretation rather than a metric reconstruction.”

Avoid saying that CLIP generates geometry, SAM recognises architectural meaning automatically, Qwen reconstructs 3D, MCP runs the final application, or that public film imagery is openly licensed.
