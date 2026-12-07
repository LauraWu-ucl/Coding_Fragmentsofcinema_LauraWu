# Spatial intent feasibility prototype

Isolated, read-only comparison against production snapshot r77. No production code/data changes.

- Preview: http://127.0.0.1:8899/
- Restart preview: `python3 server.py` in this folder; existing 8890 must be running for original render modules/media.
- Repeat inference: `python3 prototype.py --model qwen3:4b` (reads the current saved project).
- Replan the saved model results: `python3 replan.py`.
- Contexts, exact prompts and raw Ollama responses: per-space JSON files and results.json.
- Report: FEASIBILITY_REPORT.json. Initial loose-schema failures are retained in initial_model_results.json and inference logs.
- Qwen3 4B was downloaded with explicit approval (~2.5 GB); no other models or dependencies installed.
- The typed model selects relations and memberships. Authored deterministic handlers place objects, retain locks and dimensions, and reuse production geometry/material/collision functions.
- No Apply/Save action exists. Proposals do not update any saved canvas, library, assembly or corridor configuration.
