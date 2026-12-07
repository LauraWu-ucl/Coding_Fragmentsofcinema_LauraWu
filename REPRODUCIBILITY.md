# Reproducibility and omitted assets

The accepted installation is frozen; submission scripts are copied with their original functional directories. `submission/SOURCE_MANIFEST.json` records original and submitted hashes. Notebook outputs/attachments are the only initial source transformations. No accepted code was edited for packaging.

## Three levels

1. **Source audit:** complete code, schemas, dependency records, media-free dataset manifests and static packaging checks. Available directly from this repository.
2. **Fresh local workflow:** requires separately held permitted Panoramas media and metadata, SAM checkpoint, Python dependencies, and prototype material/config assets used by shared renderers. `tools/prepare_local.py` creates an ignored, isolated working copy. It can copy a separately held private accepted installation; no original files are changed. Its default ports avoid production. `tools/check_local.py` diagnoses key missing assets, index consistency, model/dependency presence and local paths, without starting services or inference.
3. **Exact historical visual demonstration:** additionally requires private project revisions, masks/cutouts, assemblies, NPC profiles/assets and prototype-specific assets. Restore only to the ignored working copy with `--include-saved-projects`; never add these to Git. Browser-only state is not included. The local final accepted recovery checkpoint remains authoritative and is not part of the upload.

## Why a raw clone is not advertised as fully runnable

The original code contains absolute research paths, integrity-locked benchmarks, sample fixture metadata and data-dependent tests. Images, model files, cached CLIP sample embeddings and private projects are intentionally withheld. The preparation tool rewrites paths and benchmark hashes only in its derived ignored runtime and records every rewrite. Original submitted source stays unmodified. It copies model/SAM/cache assets only to local ignored storage, never into tracked source.

The final application itself reuses code from the accepted staircase and later benchmarks, whose external source directory is supplied under `research/original_development/Fragments_of_Cinema_Playable`. Missing `dist/assets/source.json`, textures and private saved assets must be supplied separately. The original research prototypes may depend on specific historical project IDs. They are preserved as evidence and not silently converted into generic demonstrations.

## Dependencies and versions

`environment/requirements-production.txt` lists direct final dependencies at observed versions; `requirements-research.txt` adds historical libraries. `accepted_dependency_inventory.json` records evidence from the installed environment. These are not a fully resolved cross-platform lockfile. Availability of exact versions from package indexes and full clean-machine installation have not been tested during preservation. Blender's `bpy` runs inside Blender; it is not a normal pip prerequisite. Browser gesture studies may load optional CDN resources. Ollama is installed separately; the observed client is 0.40.16 and model tag is `qwen3:4b`.

## Verification scope

Packaging verification parses Python, checks JavaScript syntax where Node is available, parses schemas/notebooks/manifests, compares source hashes, scans common secret patterns and embedded media, checks file sizes, counts and Git ignores, and validates local ES-module references. It does not execute historical patch/migration scripts, alter running services, fetch sources, run inference or claim a full functional reproduction. Some tests need intentionally excluded private fixtures. See `submission/VERIFICATION_REPORT.json` for actual results.

## Safety

Do not execute development repair/patch/checkpoint scripts in `research/` against the accepted installation. They are historical source evidence and can modify the paths they name. Use the documented entry point in an isolated copy. Back up any locally authored work before recovery. No credentials, raw conversation records or production data should be added to Git.
