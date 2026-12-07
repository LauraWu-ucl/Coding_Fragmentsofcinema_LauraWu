# Hybrid workflow shell

Run python3 01_Project_Code/hybrid_shell/server.py from the canonical project, or double-click Start Hybrid Workflow.command. Open http://127.0.0.1:8890/.

Start the existing Archive and Studio separately when needed:
- python3 01_Project_Code/start_project.py → 8880
- python3 09_Editable_Montage_Studio/integration/server.py → 7883

The shell links those modules and persists the canonical shared project state. It creates no copies of source images and starts no ML model downloads.

1. Discover → open Archive, select scenes, export selection JSON and import it here.
2. Extract → use Compose full frames to skip segmentation. Interactive extraction remains planned.
3. Compose → Open in Studio, edit, Save Back to Project, then Return to Project. JSON import/export remains available as a backup.
4. Translate → optionally save authored width metadata. Geometry preview remains planned.
5. Explore → use the independent reference example or Return to Edit. The current project has no generated world.

Export project saves the current envelope and audit history. Project JSON, legacy montage 1.0, montage 1.1 and archive selection JSON can be imported. All local updates are undoable; full undo/redo snapshots remain in 05_Exports/Hybrid_Projects/<project_id>/revisions/. Keep that directory to retain the complete local history.

state.py holds the state and propagation rules. server.py reuses ProjectData and the existing Studio endpoints. Static files provide navigation and explicit actions. Tests use temporary project directories and actual existing source records.

See HYBRID_WORKFLOW_ARCHITECTURE.md at the canonical root for the page specification, data model, editing rules and phased plan. The shared schema is project.schema.json. It documents the envelope; runtime validation additionally verifies source identities, montage provenance and editable parameters.

Direct editing sessions are authorized by an explicit Open in Studio action and last 12 hours or until Hybrid restarts. A stale revision is rejected without losing the browser draft. Export JSON before reopening to reconcile a conflict. Sessions do not automatically merge or save browser drafts into the project.
