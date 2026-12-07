# Fragments of Cinema · The Overlook Staircase

An independent playable study using The Shining, FilmGrab frame `cinema:filmgrab:frame_0003` and reviewed box-prompted SAM fragment `bb062f060d83a9`. Keep this prototype and its copied image assets local for educational use. Source credits and the recorded usage statement are in `dist/assets/source.json`.

## Run

From this folder run `python3 -m http.server 7875 --bind 127.0.0.1 --directory dist` and open http://127.0.0.1:7875/. A WebGL 2 browser is required. The Three.js modules and MIT license are vendored locally. The Gradio build on port 7874 runs independently.

Focus the viewport or press Reset view. Use WASD to move. Walk straight forward from spawn to reach the upper landing, then continue into the passage. Drag or use arrow keys to orbit. Scroll to zoom. The resolution selector changes the number of equal-height steps while preserving the two levels. Density controls the number of upper-landing columns. Changing either control returns the avatar to spawn. Use the inspector button or click a tread to inspect its source. Export OBJ downloads the current architecture as geometry only.

## Source and transformation

The saved spatial graph identifies the source fragment and provides its relative scale and aspect ratio. The prototype maps those fields to a 2.7-unit staircase width. A region inside the reviewed mask supplies the nearest-neighbour tread texture. The three-unit rise, decks, corridor, columns, and collision rules are authored. The source supplies no metric dimensions or calibrated camera. The export records the image and fragment IDs in OBJ comments and omits textures and avatar geometry.

- `dist/index.html`, `dist/style.css` — playable view and source inspector
- `dist/main.js` — WebGL preview, input, source selection and export
- `dist/world.mjs` — assembly, collision and OBJ serialization
- `dist/assets/` — copied source evidence, recorded provenance and derived texture
- `prepare_assets.py` — local asset preparation using the existing reviewed export

This first prototype uses one source fragment. A useful next step is to connect several reviewed fragments through graph edges and expose which connections follow source evidence and which are authored.
