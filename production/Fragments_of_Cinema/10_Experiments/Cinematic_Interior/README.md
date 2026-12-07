# Belle de Jour — A Room Between Frames

Standalone review preview: http://127.0.0.1:8896/

From the canonical project root: `python3 10_Experiments/Cinematic_Interior/server.py`.

Click the scene; WASD/arrows move relative to the camera, drag orbits, wheel adjusts distance, Shift moves faster, E shows evidence and R resets. Reach the drawing room, antechamber and upper gallery. No cross-film corridor is implemented.

Reviewed Belle de Jour chair/cabinet masks and original RGB are read from existing project evidence and hash-verified. Semantic generators, 7875 stair geometry and Explore physics are reused read-only. Rooms, lighting, proportions and arrangement are authored. Architectural texture crops have exposure compensation; furniture keeps exact masked colours. Camera uses five collision probes, an adaptive pitch and near-wall avatar fading. No new dependencies or inference.

Limitations: fixed authored world; compact voxel avatar; no jumping, moving doors or inter-film connections. Not integrated into 8890. Existing projects and benchmarks remain unchanged.
