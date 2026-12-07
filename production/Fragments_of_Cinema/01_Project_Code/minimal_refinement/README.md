# Cinematic Minimal — approved direction refinement

Open http://127.0.0.1:8893/#compose. The five-stage navigation links Discover, Extract, Compose, Translate and Explore. Start with `python3 01_Project_Code/minimal_refinement/server.py` from the canonical project root.

## Design decision

Cinematic Minimal is the primary identity. This supersedes the earlier Cinematic Studio recommendation. Near-black #101010, warm gold #C5A47E, warm off-white #F1EEE8 and editorial serif headings unify all five stages. Studio informs compact toolbars, layers and collapsible properties only. Spatial graphics appear only where they describe actual authored connections or a clearly labelled architectural illustration.

The original comparison preview on 8892 and production applications on 8890, 8880 and 7883 remain unchanged. This directory is an isolated review build. No production rollout is authorized until the user approves this refinement.

## Screens and controls

| Screen | Working in this preview | Explicitly planned or illustrative |
| --- | --- | --- |
| Discover | Search/filter 400 existing records, page results, select scenes, inspect provenance, replace the temporary study with an explicit archive selection | New semantic inference is not run |
| Extract | Inspect original images, existing reviewed masks, mask overlays and alpha cutouts; adjust overlay opacity; place/clear interaction markers; continue with full frames | Run SAM is disabled. Markers do not generate or refine masks |
| Compose | Real source-pixel canvas, drag, resize corners, rotation handle, numeric properties, layers, reorder, delete/restore, undo/redo, explicit connections, panels, zoom, grid, original/pixel rendering, transparent PNG export | Save to production is disabled. No project save-back API is called |
| Translate | Source-linked graph, temporary graph dragging, explicit edge removal, authored width/floor metadata and disconnected-node feedback | Geometry generation and traversability validation are not connected |
| Explore | Return to Compose preserves temporary edits; source inspection; open the existing independent staircase reference | The wireframe and proposed movement keys are interface illustrations. Enter current world is disabled |

The initial study explicitly uses four existing reviewed fixture cutouts: The Shining staircase, Suspiria doorway, Last Year at Marienbad corridor and column. All seven reviewed fixture records are available read-only through the preview server. These legacy source IDs are not equated with Panoramas IDs. The initial two connections are authored sample hypotheses, not inferred walkable links.

Discover selections remain separate. Extract selection deliberately replaces the temporary reviewed study with the selected original archive frames and no masks. No unrelated reviewed cutouts are silently mixed in. Reload resets all temporary edits.

## Design details

- Shared brand, five-stage header, editorial heading and warm-gold status language.
- Large film imagery; full source aspect ratios remain available in inspection views.
- Compose uses the existing editor's History and transform helpers read-only. It adds no production dependencies or editing changes.
- Collapsible layer/property panels; properties scroll independently on desktop. Panels stack on narrow screens without deleting their controls.
- Source evidence and authored assumptions remain distinct. Graph view positions are disposable display layout and do not change 2D transforms. Width/floor values are temporary authored metadata, not reconstructed dimensions.
- Point markers use viewport positions for interaction review only, not production SAM prompt coordinates.
- Pixel rendering uses nearest-neighbor color blocks and restores the original alpha. It is a visual experiment, not new inference.
- Motion is limited to short control transitions and disabled for reduced-motion preferences.

## Isolation

The server supports GET only, rejects POST and uses fixed routes plus existing source IDs and a fixture asset whitelist. Original images and masks are read from their current locations without copies or edits. Screenshots and generated preview PNGs are stored separately under validation/. No production registry, API, stylesheet, module, dataset or saved project was modified.

Limitations: preview state is memory-only, graph layout has no portable save format, mobile technical labels need further zoom/accessibility work, and this is not a replacement for production Studio regression validation after eventual styling integration.
