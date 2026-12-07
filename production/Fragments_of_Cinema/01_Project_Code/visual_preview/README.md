# Fragments of Cinema — Visual design studies

Standalone preview: http://127.0.0.1:8892/

Run `python3 01_Project_Code/visual_preview/server.py` from the canonical project. No extra dependencies. Stop this process to remove the preview from service. No production files or registry settings were modified.

Use the two selectors to compare three directions across Discover, Compose and Navigation. All directions share the same existing archive and temporary selection. Search by film, place or source ID; filter places, paginate, select scenes, inspect their provenance and compose the selection. Drag images or use the inspector for temporary transforms, undo moves, toggle the grid and example connection lines. The page does not save project state. Refresh resets it.

## Directions

1. Cinematic Minimal — #101010 background, #151515 surface, #F1EEE8 text, #AAA49B secondary and #C5A47E accent. Editorial serif headings, generous imagery and minimal visual chrome. Strong for exhibition browsing, less efficient for dense editing.
2. Experimental Spatial — #171A1C background, #1B2124 surface, #E9EFEA text, #9EAFB1 secondary and #AECBC7 accent. Architectural grids, source ID annotations and uppercase sans-serif headings. Strong research identity, with greater visual texture.
3. Cinematic Studio — #151817 background, #1D2220 surface, #EDECE5 text, #A4AFA7 secondary and #CCD5AB accent. Efficient three-column panels, readable tools and a warm neutral composition canvas. Recommended foundation for the five-stage working application, with Spatial's grid reserved for editing overlays and Minimal's editorial scale for archive introductions.

## Shared system

System sans-serif UI, Georgia editorial headings and system monospace metadata. 4 px spacing base; 8/12/16/24/32/48 px steps. Thin dividers, 2 px corners, fine selected borders, restrained accent buttons and visible focus. Original image aspect ratios are preserved. Status is communicated in text, not color alone. Wide screens use three columns, laptops use two, small screens use one and scrollable stage navigation. Transitions are 160 ms and disabled for reduced-motion users. A modal in the preview compares the current direction's tokens.

## Scope and limitations

The existing ProjectData adapter reads all 400 original records and media references. No media are copied. Place labels come from provider metadata, not new model inference. Initial scenes use actual records for The Shining, Arabian Nights and Cinema Paradiso. Exact record IDs and rights are shown in scene detail.

Full-frame images in Compose are intentional: this is a design review, not new SAM output. Dashed links are clearly labelled authored visual examples, not validated architectural connections. Extract, Translate and Explore are specifications, not working stages. No production APIs, save-back, registry, masks, scene IDs, geometry or application styles are modified. Mobile layouts suppress side inspectors in this concept study; a production version needs an accessible drawer. Metadata type in this dense visual study is smaller than recommended production text and must be enlarged and checked at zoom before adoption. No video preview or new CLIP search is claimed.

Wait for design approval before applying any direction to production.
