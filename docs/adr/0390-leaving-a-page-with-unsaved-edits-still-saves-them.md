# 0390. Leaving a page with unsaved edits still saves them

**Status:** Accepted

The three autosaving pages cleared their pending save timer when they
unmounted, so a founder who typed and then clicked a sidebar link within the
one-second debounce lost the edit with no warning. The browser draft in Demo +
CTA already flushed on leave; these pages did not.

App Profile, Create and HookSnap now flush their unsaved edits on unmount
through the same validated save the timer uses, so an in-app navigation cannot
drop them. A save, plan, research or generation flight already in the air is
left alone: it covers its own snapshot and chains the newer text. Closing or
reloading the tab is the one exit a request cannot be flushed through, so
`useUnsavedChangesGuard` asks the browser to confirm while edits are unsaved
and stays silent otherwise. HookSnap's scheduling already re-saves edits that
land during a slow save.
