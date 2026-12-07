# Fragments of Cinema
### Reconstructing Architecture Through Machine Interpretation

**Individual project author: Di Wu (Laura Wu).**

Developed with AI assistance from Codex/ChatGPT for implementation, debugging and documentation. Project conception, architectural authorship, creative decisions and acceptance review belong to Di Wu (Laura Wu); third-party contributions retain their own credits.

**Research question:** How can cinematic image fragments, machine interpretation and human composition become editable, navigable architectural spaces while retaining traceable film evidence?

An experimental architectural design system developed for a Bartlett postgraduate submission. Users discover film scenes, extract architectural fragments, compose cross-film montages, translate them into semantic voxel architecture and explore single or connected spaces. Optional local language-model assistance interprets spatial intentions and supports encounters with film-inspired characters.

This repository is a **source submission**, prepared from the final user-accepted release of 7 December 2026. It does not replace or alter the frozen installation. Earlier research is retained separately and must not be mistaken for final production capabilities. Restricted media, private projects, dialogue histories, weights and caches are not distributed.

## Computational design methodology

1. **Evidence:** acquire and validate traceable cinematic records; retain stable scene IDs, film provenance and rights status.
2. **Extraction:** a human supplies positive/negative points or a box to SAM 2.1 and confirms a real alpha cutout.
3. **Composition:** arrange reusable fragments, including multiple instances and cross-film combinations, on independent spatial canvases. Film provenance does not determine canvas ownership.
4. **Translation:** authored semantic rules create volumetric parts, source-sampled materials, supports and circulation. Montage relationships and editable placement intent guide layout. This is interpretive design, not metric reconstruction.
5. **Exploration:** saved geometry drives a voxel environment with collision, stairs and connected spaces. Optional Qwen proposals and NPC conversations remain separate from source evidence.

## Dataset sources and statistics

| Dataset | Accepted local archive | What is submitted |
|---|---:|---|
| Panoramas of Cinema | 400 validated stills; 291 provider film IDs | 400 candidate records and acquisition/provenance records; no images or clips |
| Earlier cinematic archive | 50 active stills | Metadata and collection scripts; no film pixels |
| Architectural references | 20 images | Creator/source/attribution/licence metadata; images omitted conservatively |
| Sourced spatial descriptions | 20 records | Text with per-record authorship, source and recorded CC BY-SA 4.0 licence |
| Authored spatial vocabulary | 30 design rules | `production/Fragments_of_Cinema/01_Project_Code/spatial_vocabulary.csv` |

The 400-image and earlier 50-image archives are separate research stages; do not describe them as 450 verified unique scenes. Provider labels are evidence of an archive query, not proof of visual object presence. Film title, timestamp and rights fields may be unknown. See [data/README.md](data/README.md).

## Technical architecture

- **Final frontend:** custom HTML/CSS and JavaScript ES modules; 2D canvas editor; Three.js r180/WebGL.
- **Final backend:** Python 3.12.9, standard-library threaded HTTP services and JSON/revision-based persistence.
- **Services:** Hybrid 8890, Archive 8880, Montage Studio 7883; optional Ollama on 11434.
- **SAM:** Ultralytics SAM 2.1 base (`sam2.1_b.pt`), PyTorch; interactive prompts, embedding reuse and transparent cutouts.
- **Generation:** deterministic semantic voxel parts and architectural assemblies; nearest-neighbour source colour/texture sampling; custom movement, collision and corridor engine.
- **Qwen:** local `qwen3:4b` for optional Spatial Intent, character profiles and dialogue. The model selects structured constraints; deterministic code places and validates geometry.
- **CLIP qualification:** final Discover is metadata search. Studio CLIP ranking is limited to its reviewed sample pool. General current-project assets use authored layout rules. Earlier full-image CLIP search is preserved as research.
- **MCP qualification:** the earlier Blender MCP bridge is included as an experiment. MCP is not required by the final application.

Detailed names, versions and source evidence: [TECHNICAL_WORKFLOW.md](TECHNICAL_WORKFLOW.md).

## Installation and startup

### Read and inspect the source

Use Python 3.12 and a modern WebGL-capable browser. No model or internet access is needed to read the source or run the packaging audit:

```sh
python3 tools/verify_submission.py
```

### Reproduce locally with separately held assets

The public source alone cannot reproduce the copyrighted visual demonstration. Obtain permission and restore the documented private assets first; do not infer permission from a publicly reachable image URL. No preparation tool downloads media or weights automatically.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r environment/requirements-production.txt
# Optional historical CLIP/Gradio experiments:
# python -m pip install -r environment/requirements-research.txt

python tools/prepare_local.py --project-assets /path/to/private/Fragments_of_Cinema
python tools/check_local.py
python .local_runtime/Fragments_of_Cinema/01_Project_Code/hybrid_shell/start_workflow.py
```

The preparation tool creates an ignored working copy, adjusts only that copy's paths, preserves originals, and defaults to **18990 / 18880 / 17883** to avoid disturbing the accepted 8890 installation. Open `http://127.0.0.1:18990/`. It never launches services itself. Optional `--include-saved-projects` copies private saved projects into the ignored runtime; omit it for a fresh project. Do not publish that runtime.

The accepted installation's existing launcher remains `Start Hybrid Workflow.command`, with entry URL `http://127.0.0.1:8890/`. It is archived unchanged under `production/`; do not run historical launchers blindly because they retain original machine paths and ports.

The preparation/check tools were checked statically, not used to restart or test the frozen production services. A clean-machine full run, package-index availability and restoration of omitted assets remain to be verified. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

## Model requirements

| Model | Role | Obtain separately |
|---|---|---|
| `sam2.1_b.pt` | Active interactive segmentation and character masks | Official SAM/Ultralytics distribution; configure `CSM_SAM` |
| Ollama `qwen3:4b` | Active optional spatial constraints, profile organisation, dialogue | Existing model or `ollama pull qwen3:4b` after checking its terms; approx. 2.5 GB model |
| OpenCLIP ViT-B-32 / `laion2b_s34b_b79k` | Optional sample ranking and historical semantic retrieval | Official OpenCLIP/LAION model sources; historical fixture cache omitted |
| `yoloe-26s-seg.pt`, `mobileclip2_b.ts` | Earlier element-retrieval experiments | Optional, not needed for the final manual SAM workflow |

No hosted paid API is required. Character retrieval needs internet access; local inference needs Ollama running with sufficient memory. Models are not bundled or relicensed here.

## User workflow

**Discover → Extract → Compose → Translate → Explore.** Continue actions persist state; top navigation supports returning to edit. Shared project fragments retain provenance while each canvas keeps independent montage instances, transforms, locks and assembly. Spatial Intent generates temporary proposals before explicit Apply. Connected exploration selects three compatible saved canvases and uses separately stored corridors/opening adjustments, default length 7.2 units. Character Library is optional; one stationary NPC can be invited per project.

## Repository structure

```text
production/Fragments_of_Cinema/  Final source and original functional subdirectories
  01_Project_Code/              Hybrid, archive, SAM, translation, historical Gradio
  03_Notebooks/                 Output-cleared project notebooks
  09_Editable_Montage_Studio/    Editor and project integration
  10_Experiments/               Source benchmarks reused by production
research/                       Earlier prototypes, analysis and development scripts
  original_development/         Dataset scripts, early engines and focused studies
  early_web_gesture/            Initial web collage and hand-gesture study
  original_archive/             Original separate archive implementation
  original_montage_studio/      Original editor package
  work_versions/               Intermediate research versions
data/manifests/                Media-free provenance and licensed text records
environment/                  Observed versions and dependency requirements
third_party/                  Licence notices and dependency attribution
submission/                   Source hashes, notebook changes and completeness inventory
tools/                        Packaging audit and isolated reproduction preparation
```

Directory duplication is deliberate where required to preserve historical imports and functional layouts. Exact duplicate hashes are visible in the source manifest; recursive backups are excluded.

## Known limitations

Procedural geometry is not photogrammetry or inferred metric reconstruction. Semantic forms and unseen anatomy are authored; source colour correspondence is heuristic. Connected worlds require compatible openings, levels and clearance. Qwen constraints may be infeasible and dialogue may contain unsupported statements. Reference-image identity and reuse rights need human review. Historical notebooks and tests may need excluded data, local services, original paths or optional Blender; not every research script is a standalone runnable demonstration.

## Provenance, authorship and acknowledgements

[LICENSING.md](LICENSING.md) separates project code, dependency licences, sourced text and excluded media. Three.js notices are retained. Ultralytics is AGPL-3.0; no blanket MIT licence is applied to this submission. Original project code is licensed under **AGPL-3.0-only**, copyright 2026 Di Wu (Laura Wu). See `LICENSE` and `COPYRIGHT.md` for scope; third-party and data licences remain separate. The public submission repository is https://github.com/LauraWu-ucl/Coding_Fragmentsofcinema_LauraWu . Tutor workshop notebooks without redistribution permission are listed but withheld. Acknowledge Panoramas of Cinema, source film rights holders, credited architectural/text authors, Meta SAM, Ultralytics, PyTorch, OpenCLIP/LAION, Three.js, Ollama, Qwen and the Bartlett teaching workshops. Codex/ChatGPT assisted implementation; generated modelling rules remain inspectable code, not evidence of architectural reconstruction.

Public source submission: https://github.com/LauraWu-ucl/Coding_Fragmentsofcinema_LauraWu . See [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) for exclusions and reproduction limitations.
