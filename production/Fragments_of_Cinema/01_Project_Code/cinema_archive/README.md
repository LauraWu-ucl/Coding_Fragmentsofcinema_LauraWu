# Fragments of Cinema — Independent Archive

Standalone local interface for the existing 400-frame Panoramas of Cinema metadata index. Python standard library + browser-native HTML, CSS and JavaScript; no Gradio import, npm install, external fonts, tracking, or remote thumbnail requests. All source comments are in Simplified Chinese.

Working URL: **http://127.0.0.1:8876/**

Installed project directory:
`/Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/cinema_archive/`

## Start

Requires Python 3.10 or newer. Double-click `start.command`, or run:

```sh
cd /Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/cinema_archive
python3 server.py --port 8876
```

Keep the terminal running. Stop with Ctrl+C. Port 8876 is separate from Gradio; an occupied port produces an error and leaves the existing service alone. Use `--port 8877` if needed. This is a local-only application, with no hosted deployment or account requirement.

## Source and preservation

The server reads `data/candidates.jsonl` directly from:

`/Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Panoramas_of_Cinema_Archive_Study/`

The 400 records are loaded into an independent in-memory index at startup; `filter_vocabulary.csv` supplies exact provider options for categories without frame-level labels. Nothing writes to the source JSONL, CSV, SQLite database, evidence, or existing project code. Restart after replacing or enriching an index intentionally. A different index can be selected with `--index /absolute/path/candidates.jsonl`.

Source SHA-256:
`9d5d8fb7f6c9b702ed606fb7bf451a1d66dfc683991b3e741d157b5d1e03def7`

## Search, filters and counts

- Free search matches film titles, film IDs, stable record IDs, frame IDs and recorded tags. Words combine with AND; case, accents and underscore separators are normalized. `/` focuses search.
- Multiple values inside one facet combine with OR. Places, objects, people, faces, films and keywords combine with AND across facets.
- Keywords come from recorded tags, currently the 10 place tags. No keywords are inferred from missing pixels.
- Main result count is the exact count after every active filter, before pagination. Each facet count applies all active constraints except its own facet, so it shows available alternatives within that category.
- Unknown/unlabelled means no observation was recorded. It does not mean “no person,” “no faces,” or “no objects.” Positive object, character and face options correctly return zero in the supplied index.
- Results have stable ID tie-breakers. Page sizes are 24, 48 or 96. Invalid/out-of-range pages are validated or clamped.

## Selection and export

The bottom tray retains an ordered multi-selection through search, filtering, page changes, view changes and reloads. Only stable IDs are persisted in this browser's `localStorage`. “My selection” shows selected frames with the same search and filtering controls. The tray preserves collection order even if the grid is sorted by film title. “Select this page” toggles the current page as a group.

“Export selection” downloads `fragments-selection.json`. The server validates each ID and exports:

- `schema`, `schema_version`, UTC export time, original index path and SHA-256;
- ordered `selected_record_ids`, `selection_count` and `filter_snapshot`;
- `selected_scene_ids` containing only actual known provider scene IDs;
- `scenes[]`: selection order, stable `record_id`, nullable provider `scene_id`, complete unchanged original `metadata`, and `media_availability` including exact resolved local paths when available.

**All 400 provider scene IDs and timestamps are unknown.** Therefore `selected_scene_ids` is currently empty and each scene entry retains `scene_id: null`. Use `record_id` as the stable montage input key; do not interpret the frame filename as a scene boundary or timestamp. `example-selection.json` is the verified two-frame browser download from testing, not a preloaded selection.

## Image availability adapter

No source images/videos were included with the 400-frame index. The existing project has a different local dataset, but none of its source image URLs exactly matches these records. Its images are not substituted into this archive.

The adapter checks an explicit sidecar `media_manifest.json`, then `local_image_path` / `local_video_path` in source records. Assets must exist, have the appropriate MIME extension and resolve within an allowed media root. No arbitrary filename/film-title matching is performed. Missing or failed images show “STILL UNAVAILABLE,” alongside exact source links in the dossier. Remote references are never loaded as thumbnails.

Place authorized exact media inside `media/` and map it to the actual stable ID, for example:

```json
{
  "schema_version": 1,
  "assets": {
    "poc:e555d955e1e68b3a14229b3f": {
      "image_path": "media/exact-frame-227896.jpg",
      "video_path": null,
      "video_url": null,
      "playback_permitted": false,
      "permission_evidence": null,
      "provenance": "Replace with evidence connecting this exact file to this record"
    }
  }
}
```

Sidecar paths are relative to the manifest. Paths stored in source metadata are relative to the index directory. Symlinks are resolved before checking roots. For an explicit asset in another directory, add `--media-root /absolute/authorized/media/directory`. Updates to the sidecar are read on the next request; reload the UI to see them.

A video preview requires a local video or explicit HTTP(S) `video_url` in the sidecar, **both** `playback_permitted: true` and non-empty `permission_evidence`. Supply this only after verifying permission and browser-compatible media. HTML5 controls use `preload="none"` and never autoplay. Local byte ranges support seeking. Playback errors produce an explicit message. The single observed provider clip in the current index remains a source reference because permission is unknown.

## API and validation

| Endpoint | Purpose |
| --- | --- |
| `GET /api/summary` | Collection size, film count, media availability and source fingerprint |
| `GET /api/scenes?q=shining&place=corridor&page=1&page_size=24` | Search, exact totals, dynamic facets and pagination |
| `GET /api/scene/{encoded record_id}` | Full metadata and media availability |
| `GET /api/media/{encoded record_id}/image` | Explicit allowed local image |
| `GET /api/media/{encoded record_id}/video` | Explicit permitted local video, including byte ranges |
| `POST /api/export` | `{"record_ids":["poc:…"],"filters":{}}` → JSON download |

Run the regression suite:

```sh
python3 -m unittest discover -s tests -v
```

See `TEST_REPORT.md` for automated and browser results, source-preservation verification and the genuine media limitations. Test fixtures remain temporary and are never mapped into the production archive.
