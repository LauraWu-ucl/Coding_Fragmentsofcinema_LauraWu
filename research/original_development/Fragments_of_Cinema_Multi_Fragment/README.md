# Fragments of Cinema · Three Connected Fragments

A local playable spatial translation prototype. Keep the film evidence on this machine for classroom use.

From this folder, run `python3 -m http.server 7878 --bind 127.0.0.1 --directory dist`. Open http://127.0.0.1:7878/ in a WebGL 2 browser. Focus the viewport and hold W from spawn to climb the stairs, enter the corridor, pass the doorway, and reach the gallery. Click geometry or use the inspector selector to inspect its film still, reviewed SAM mask and cutout.

| Reviewed film evidence | Zone | Source ID |
| --- | --- | --- |
| The Shining staircase | Approach and stepped connector | cinema:filmgrab:frame_0003 |
| Last Year at Marienbad axial passage | Corridor | cinema:filmgrab:frame_0048 |
| Suspiria framed entrance | Portal and gallery | cinema:filmgrab:frame_0044 |

## Evidence and authored parameters

Reviewed evidence supplies architectural type, source identity, mask aspect ratio and pixel colours for local surface textures. The staircase also uses the width component of its saved montage graph scale. Mask aspect and graph scale pass through a documented clamped design mapping for relative widths in `dist/layout.mjs`. Pixels and graph coordinates supply no metric dimensions. The mask for Suspiria validates the doorway. The room beyond is authored. Zone lengths, rise, placement, wall heights, tread counts, connection declarations and lighting are design rules.

`dist/assets/layout.json` is schema version 1. Each fragment stores its source and fragment IDs, architectural type, XYZ position, Y rotation in degrees, XYZ scale, source-derived fields, authored rules and rights. Connections are reciprocal references keyed by local `start` and `end` ports. The compiler maps each port into world coordinates, checks that the ends coincide and face each other, and simulates the same collision-controlled avatar movement in both directions. Reachability is evaluated from the entry fragment using valid links. Validation samples centerline paths. It does not attempt arbitrary route planning or automatic repairs.

Use **Edit layout JSON** to move, rotate, scale or remove a fragment. If removing a fragment, remove its corresponding link or the compiler reports a missing endpoint. Quarter-turn rotations preserve axis-aligned collision boxes. Geometrically invalid but parseable edits display their generated world with warnings. The editor accepts the three reviewed source identities bundled here. It shows how a future montage editor could pass placements and explicit links into the compiler. It does not automatically import the latest Gradio search.

**Export OBJ** writes the box geometry with fragment and source IDs. **Export layout JSON** writes the current source references, geometry inputs and validation results. The OBJ export contains geometry only. Source textures are available in the local preview assets.

## Implementation

- `dist/layout.mjs` compiles zone geometry and checks links.
- `dist/world.mjs` reuses playable prototype collision, traversal and OBJ export.
- `dist/main.js`, `index.html`, `style.css` adapt the existing Three.js player and add layout and provenance controls.
- `prepare_assets.py` copies the exact reviewed masks and their source files and samples cutout pixels locally. The input masks are matched to existing review prompts and cached segmentation records. It performs no inference.

Browser testing traversed both transitions, checked corridor collision and the Suspiria mask, moved the doorway to trigger a connection warning, and downloaded both exports. Nine voxel and density combinations passed traversal and OBJ checks. Separate edit tests verified that removing, moving or rotating a fragment changes exported geometry. The browser HUD showed 120 FPS during the tested run on this Mac.
