# Fragments of Cinema

*Reconstructing Architecture Through Machine Interpretation* — An individual project by Di Wu (Laura Wu), UCL Bartlett.

The project connects semantic film search, reviewed architectural-element retrieval, pixel-based silhouette montage and authored 3D spatial studies. The montage and corresponding model share source IDs and layout parameters through a spatial graph. The model is a design proxy.

| Folder | Contents |
|---|---|
| 01_Project_Code | Current Gradio source, stylesheet, vocabulary, requirements, Blender integration, dataset and element panels |
| 02_Datasets | 50 cinematic frames, 20 architectural references, 20 sourced descriptions, and provenance |
| 03_Notebooks | Project and workshop notebooks retained as research records |
| 04_Model_Assets | Existing CLIP vectors, reference and text vectors, and reusable SAM and YOLOE caches |
| 05_Exports | Named montage, OBJ, geometry preview and composition exports |
| 06_Research_and_Reports | Archive, retrieval, geometry, provenance and validation reports |
| 07_Class_Presentation | Classroom package, contact sheets, reading preview and comparison material |
| 08_Documentation | Historical project notes. Use this README to launch the organized copy. |

The cinema and reference datasets contain separate image rankings. OpenCLIP also indexes the sourced descriptions. The 30 authored vocabulary rules remain separate in the code directory. Use **Auto** or **Architectural Elements** to check specific visible features, and **Spatial Concepts** for semantic exploration. The **Source Fragments** panel links each accepted mask to its source still; exports record the fragment decisions and graph.

**Keep the package local.** The classroom package directories link to the canonical copies within this folder. Twenty-four FilmGrab frames have course-only restrictions. Other cinematic rights need underlying film-rights verification. Reference and text credits are in their metadata.

## Run on this Mac

Open Terminal in this project folder and use the existing Python 3.12 environment, or install the dependencies in a new environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r 01_Project_Code/requirements.txt
```

Launch the copied build on a free port:

```sh
python3 01_Project_Code/app.py --element-aware --port 7871
```

Open http://127.0.0.1:7871/. The original runs separately on 7870.

The app reads the datasets from this folder. Large pretrained weights were omitted. On this Mac it uses the already installed OpenCLIP ViT-B-32 LAION2B cache and the existing local YOLOE, MobileCLIP and SAM checkpoints. On another installation, provide the same OpenCLIP checkpoint with `--checkpoint /path/to/open_clip_model.safetensors`. Put the original Ultralytics assets in Downloads, or point `CSM_YOLOE`, `CSM_MOBILECLIP`, and `CSM_SAM` to local copies of `yoloe-26s-seg.pt`, `mobileclip2_b.ts` and `sam2.1_b.pt`. The exact files used in this project are documented in the original notes. The [OpenCLIP project](https://github.com/mlfoundations/open_clip) and [Ultralytics](https://github.com/ultralytics/ultralytics) maintain the respective model assets. Blender sending optionally needs the existing local Blender MCP bridge. OBJ files can be imported directly.

## Reproduce the demonstrations

Use seed **42** and Semantic Distance **0**. Test **staircase** in Auto for *The Shining* or use **isolation**, **openness**, **tension**, and **fragmentation** to explore the semantic model. The named scene and research batches can be regenerated with:

```sh
python3 01_Project_Code/app.py --dataset-pilot --montage-demos
python3 01_Project_Code/app.py --dataset-pilot --research-demos
```

New session exports go to `05_Exports/Generated/interactive/`; named batches use subfolders under `05_Exports/Generated/`. Historical exported source paths were made relative to the project root where the corresponding assets are included. Original notebooks and notes retain their historical paths and are not required to run the app.
