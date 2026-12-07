# Fragments of Cinema — Editable Montage Studio

Standalone local prototype. Default URL: **http://127.0.0.1:7882/**

## Run

Use the existing Python 3.12 environment on this Mac:

```sh
python3 server.py --port 7882
```

Or double-click `Start Studio.command`. Stop the service with Ctrl+C in its terminal. Choose another free port with `--port` if needed. This prototype does not start Gradio or Three.js and does not load dataset acquisition code.

Python and Pillow are sufficient for the bundled preset concepts, editing, import and PNG export. The tested versions are Python 3.12 and Pillow 12.3.0. The eight preset concepts contain real precomputed OpenCLIP scores. Custom concepts additionally use this Mac's existing Torch 2.14.1, OpenCLIP 3.3.0 and local ViT-B-32 checkpoint. No checkpoint or dataset downloads occur. On another machine, presets work without the checkpoint; custom prompts return a clear error unless the existing checkpoint path in `fixtures/clip_scores.json` is available. `prepare_ai.py` can recompute the preset scores from an explicitly local checkpoint.

## Edit a study

1. Choose source checkboxes for AI retrieval; enter a concept, composition rule, piece count and seed, then **Arrange**. The initial study is generated automatically.
2. Click a canvas fragment, source card or layer row. Transparent pixels let you select underlying fragments.
3. Drag the fragment to move. Drag a square corner handle to resize proportionally around the opposite corner. Drag the circular handle to rotate; hold Shift to snap to 15°.
4. Use Inspector fields for precise X/Y, rotation, scale or independent width/height. Change authored name, category and notes without overwriting the source category or provenance.
5. Drag layer rows or use ↑/↓ to change stacking. The top row is the front layer. Delete is reversible; use **Deleted fragments → Restore** or Undo. Deleted fragments retain their original transforms, IDs and connections.
6. Undo/Redo buttons and Cmd/Ctrl+Z, Cmd/Ctrl+Shift+Z or Ctrl+Y support the last 100 actions. A drag is one action. Arrow keys nudge by 1 px, Shift+arrow by 10 px; `[` and `]` reorder layers. Escape cancels a gesture or connection selection.
7. Choose **Original / Pixel Mode** and a 4/8/12/16/24/32 px color block. Pixel Mode changes color only; the original SAM alpha is restored exactly. Toggle transparent canvas for a transparent PNG. The ⛶ button expands the editing canvas; Fit and +/- control preview zoom.
8. **Connect** optionally creates passage, adjacency, threshold or sightline edges by clicking two fragments. Use the Connections tab to change their type, enable/disable or remove them. Deleting an endpoint suspends the edge; restoring it resumes the edge. Connections are explicit design decisions. Visual proximity, overlap, stacking and model retrieval never create edges.
9. **Save JSON** downloads a portable study containing all fragment records, original source/mask/cutout bytes, deleted pieces, render settings, authored attributes and connections. **Open JSON** validates it before replacing the current study. Import and generation are themselves undoable. Cmd/Ctrl+S saves JSON.
10. **Export PNG** saves the full 2400×1440 canvas, with original alpha when a transparent canvas is selected. Selection handles and graph guide lines are excluded. The PNG embeds the full structured layout and provenance in the `FragmentsOfCinema` iTXt field.

Current documents also autosave in this browser's local storage. Undo history and temporary UI selection/zoom are session-only; they are not part of the exported world layout.

## Layout contract for the future playable-world generator

See `montage.schema.json`. Version identifier: `fragments-of-cinema.montage/1.0`.

| Field | Meaning |
|---|---|
| `fragment_id` | Stable original segmentation-cache identity; never derived from screen order |
| `source_scene_id` | Original `cinema:filmgrab:…` source ID |
| `architectural_category` | Read-only source category; the author's interpretation is separate |
| `position` | `{x,y}` in canvas pixels, anchored at fragment center, top-left origin |
| `rotation` | Clockwise degrees around fragment center |
| `scale` | `{x,y}` multipliers relative to the original alpha cutout size |
| `base_size` | Original cutout width and height in pixels |
| `layer_order` | Unique contiguous integer, 0 at back; includes deleted fragments |
| `deleted` | Tombstone; world generators must ignore it until restored |
| `source_derived` | Original film provenance, review evidence, segmentation method/prompt/metrics |
| `authored` | Name, interpreted category, notes and extensible `attributes` object |
| `assets` | Source/mask/cutout references, SHA256 checksums, dimensions, original relative paths |
| `connections` | Document-level edges `{id,from,to,kind,origin,enabled,attributes}`; origin is `authored` |
| `asset_bundle` | Portable base64 image bytes, including assets for deleted fragments |

`canvas`, `render`, `generation`, `coordinate_system`, `connectivity_policy` and document-level `authored.attributes` accompany the layout. Source-derived facts remain separate from authored design values. A world generator should use an edge only when it is enabled and both endpoints are not deleted. Canvas pixels are visual design units; no metric reconstruction or physical traversability is inferred. Layer ordering is compositing order, not architectural depth or connectivity.

The prototype accepts its seven verified fixture IDs. This bounded import rule prevents silently replacing provenance with unreviewed material. The portable JSON retains the original bytes for downstream consumers, while this editor verifies their hashes against its bundled fixture catalog.

## Reused existing workflow

- `vendor/spatial_representation.py` is an unchanged copy of the existing pure `build_spatial_graph` layout module. Its seeded positions, category/aspect-based scale and rotation rules are adapted to editable center coordinates. The old module's automatically proposed edges are intentionally **not** imported.
- CLIP text/image normalization and semantic scoring follow `01_Project_Code/app.py`; selection uses the existing relevance and film/category diversity approach in `object_montage.py`. All inference uses the already cached local model.
- `engine.pixelate_color` reuses the premultiplied-alpha BOX/NEAREST algorithm from `01_Project_Code/pixel_mode.py` without importing its Gradio UI.
- Seven exact source stills, SAM masks and cutouts are copied from the existing verified archive. `fixtures/catalog.json` records the source paths, hashes and review notes. No new segmentation is claimed.
- No existing application, dataset, acquisition process or export is modified. Keep the film fixtures local, as recorded by the original project.

## Validation

```sh
python3 -m unittest discover -s tests -v
node --test tests/model.test.mjs
```

Nine Python tests cover real CLIP presets, reproducible layout, immutable provenance, malformed transforms/layers/edges, portable image hashes, authored attributes, deletion/restoration and transparent original/pixel PNG alpha parity. Six JavaScript tests cover transformation history, redo invalidation, layer reordering, explicit connectivity, deletion/restoration and rotated coordinate mapping. `VALIDATION.md` records actual browser interaction and download checks.
