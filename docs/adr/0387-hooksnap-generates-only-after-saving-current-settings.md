# 0387. HookSnap generates only after saving current settings

**Status:** Accepted

HookSnap's generator reads the saved draft. Clicking Generate joins any
active autosave and saves settings that changed while it was running, before
requesting a hook. Saves are serialized, and if validation or saving fails,
the model is not called. The error appears beside Generate and the user can
retry without re-entering their settings. A save from a draft the user has
left cannot replace the open draft in the UI.
