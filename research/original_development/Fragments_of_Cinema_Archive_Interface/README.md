# Fragments of Cinema · Archive Interface

Standalone archive at http://127.0.0.1:7879/. Run `python3 server.py` from this folder using the existing project environment with FastAPI, Pydantic and Uvicorn.

## Sources and files

The interface reads the existing 400-frame candidate index in ../Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl and joins it to ../Panoramas_Cinematic_Images/metadata/images.jsonl by the existing record_id. Its image endpoint reads the original downloaded files directly. It creates no copies, thumbnails or revised source metadata.

- server.py supplies the read-only catalog, search, detail and media adapter, plus selection exports.
- static/ contains the responsive interface.
- exports/selections/ stores each exported JSON for future Montage Studio ingestion.
- archive-preview.png records the tested desktop interface.

Source files are loaded when the server starts. Restart after an intentional source metadata update.

## Interaction

Combine keywords, place, object, people, face and film filters. Keywords search titles, IDs and recorded tags. Terms combine with AND. The API supports repeated facet parameters with OR within each facet and AND between facets. The current interface uses a single value per facet.

There are 400 local images across 291 provider film IDs. Place tags represent provider search matches. Individual object, people and face tags have not been recorded in the source data. These facets offer Unrecorded and Any recorded label, with accurate counts. They do not infer absence or add guessed labels.

Cards offer a full-detail action and a separate selection button. Selections persist in localStorage across filtering, pagination and reloads. A browser without persistent storage shows an explicit message. The selection tray supports removal and clearing. Click the detail image for an enlarged preview.

The media adapter returns a local preview when the recorded image exists inside the dataset directory. Otherwise it returns an unavailable state and preserves the source link. Genuine loading errors display a message. The known clip remains a provenance link because its playback permission is unverified. A video element is enabled only when an original record explicitly supplies video_playback_permitted=true and an associated URL.

## Exports for Montage Studio

Export selection JSON downloads the file and saves an identical server copy under exports/selections/. It contains the selected IDs, complete scene metadata, source and media index paths, original image paths and hashes. The ID namespace is the existing record_id. selected_scene_ids and selected_record_ids contain those stable keys. The provider scene_id remains null where unknown.

No analysis is performed in this task. analysis_outputs is an empty field reserved for later separately stored results. Existing CLIP/SAM systems can resolve each exported record_id and absolute_image_path without duplicating the dataset. The interface is independent of the running Gradio and Three.js applications.

## Verification

Browser checks covered keyword search, combined film/place/people/face filters, count changes, pagination, selecting across pages, persistence after reload, image enlargement and a downloaded JSON export. A reset bug discovered during validation was corrected and retested. Desktop at 1280 pixels and narrow layout at 390 pixels had no horizontal overflow.

API checks verified 400 records and images, 291 film IDs, 40 staircase matches, OR facet queries, unknown-label behavior, out-of-range page handling and nonoverlapping pages. Adapter checks verified missing images, path bounds and disabled playback for unverified video rights. The downloaded two-scene export was parsed and its local file hashes matched the original metadata.

The interface has not created ML object/face annotations or a Montage Studio editor. Source rights remain unverified. Existing local coursework approval remains recorded in the image dataset.
