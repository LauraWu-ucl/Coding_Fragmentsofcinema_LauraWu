# Integrated Montage Studio

Verified 23 November 2026. Open http://127.0.0.1:7883/ for the archive-compatible studio. The unchanged standalone reference is http://127.0.0.1:7882/. Both live under the canonical Desktop project.

## Archive to montage

1. Open the canonical archive at http://127.0.0.1:8880/.
2. Select scenes in the desired order and choose Export selection.
3. Open the integrated studio and choose Import archive selection.
4. Select the downloaded fragments-selection JSON.
5. The images appear as editable scene elements in the exported order. The initial placement follows an authored grid. Each element retains its source record ID, original image reference and provider provenance.
6. Use the existing canvas tools to move, resize, rotate, reorder, delete/restore and undo/redo.
7. Add spatial connections explicitly. Save JSON to retain transforms, source references and connections. Open JSON reloads the saved study. Export PNG renders at the document's canvas resolution.

The imported sources show segmentation pending until a mask is attached. Original image rectangles are intentional at this stage. The seven reviewed fixture cutouts remain available in the source library, and their existing CLIP-assisted arrangements and SAM alpha continue to work.

## Start

From the canonical project root:

```sh
python3 01_Project_Code/start_project.py
python3 09_Editable_Montage_Studio/integration/server.py
```

Run the commands in separate terminals. Alternatively use Start Fragments of Cinema.command and Start Montage Studio.command. The standalone editor can be started separately with python3 09_Editable_Montage_Studio/server.py --port 7882. An occupied port reports an error; it does not replace an existing process.

## Data and compatibility

bridge.py reads the existing ProjectData registry. All 400 primary images remain at their original paths. No image copies or new model downloads are created by import.

- Selection identity is the existing record_id. Provider scene_id remains null where unknown.
- Imported elements use fragment_id = archive: + record_id. That element ID survives edits and mask changes.
- Version 1.0 montage projects and their portable fixture bundles remain supported.
- Version 1.1 projects support up to 400 elements and preserve local image/mask references. They require this dataset and any attached derived masks to remain available on this Mac.
- assets.mask is null for pending elements. assets.cutout references the original image until a mask is attached.
- Source metadata and mask assets are immutable evidence. Human layout changes live in position, rotation, scale, layer_order and authored.
- Connections reference stable fragment IDs and retain authored origin. Overlap and stacking do not generate connections.

See montage.schema.json for version 1.1. Runtime validation additionally checks identity, file availability, source provenance, transformations and connection endpoints.

## Adding masks

Select an imported element and choose Add grayscale mask PNG. Supply an existing grayscale PNG with the same full-frame dimensions as the source. The adapter creates a derived transparent cutout, retains the full-frame coordinate system and preserves position, scale, rotation, layer order and connections. The change joins the editor's undo history.

Derived files are stored separately in 04_Model_Assets/Panoramas_400/manual_masks/. Keep these files with the project for JSON reloads. They are labelled human-supplied masks. This upload route performs no SAM inference and makes no automatic architectural-category or review claims.

## Tests and limits

The resumed run passed 21 archive tests, nine original Python editor tests, six original JavaScript model tests and seven bridge integration tests. The integration tests include all 400 IDs, old project compatibility, original SAM alpha, missing local images, immutable provenance, mask attachment and connection/PNG round-trips.

Browser verification exported THE SHINING followed by WIN WIN from the real archive, imported that exact file and confirmed both images and pending labels in the studio. Live HTTP checks verified original images, edited transforms, stable selection order, saved connections and a 2400 × 1440 pixel PNG with embedded provenance.

CLIP-assisted arrangement still uses the seven reviewed fixtures. The 400-image semantic index, automatic detections, on-demand SAM and playable-world translation remain future work. Large selections are accepted by the contract, but interactive performance and browser storage capacity for 400 simultaneous layers have not been benchmarked.

## Current-project sources and layout controls — 23 November 2026

The left panel now shows the current document's scenes and fragments. It also offers reviewed fragments only when their source IDs exactly match. Unrelated examples live in a collapsed Sample Library. Adding a sample is an explicit action. Pending archive images say Segmentation pending.

| Control | Actual behavior |
| --- | --- |
| Concept / Note | For a pool consisting entirely of reviewed sample fragments, ranks that eligible pool with existing CLIP scores. For archive or mixed pools, saves a study note. It does not rename the project. |
| Layout Rule | Applies the existing authored placement, relative-scale and rotation rules. |
| Pieces to Arrange | Selects 1 to the actual eligible count. Other project elements remain unchanged. |
| Seed | Repeats the same layout for the same eligible inputs and rule. |
| Arrange project | Repositions only eligible elements already in the current project. It preserves source data, masks, layer order and explicit connections. |

Eligibility checkboxes live on current project cards and persist in authored.attributes.layout_included_ids. Deleting an element removes it from eligibility. The UI shows both eligible and active counts. Concept changes no longer silently switch the Layout Rule.

The initial fresh-browser demo remains a labelled Sample study. Loading a previously saved document preserves its actual contents. If the earlier Arrange behavior already replaced archive elements in a saved project, re-import the original archive selection to recover those sources.

The visible 3D plan link opens a planned workflow. See SPATIAL_TRANSLATION_PLAN.md for the handoff fields, authored assumptions, existing-engine integration sequence and acceptance tests. No world-generation route has been added.

## Direct Hybrid project editing

Start Hybrid Workflow on 8890, choose Compose and Open in Studio. Studio opens the current project with its source and mask references. Edit and choose Save Back to Project. Return to Project opens the correct project ID and reads its saved revision. JSON import/export and the standalone Studio URL remain available.

Save requires an unchanged project revision. Conflicts preserve the browser draft; export it before reopening to reconcile. Local sessions expire after 12 hours or a Hybrid restart. Saved project data remains in the existing Hybrid_Projects directory. A browser draft is not a project save.
