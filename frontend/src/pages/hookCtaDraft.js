/**
 * The HookSnap page's draft transitions, as a pure module (the
 * wizardDraft.js pattern): the page's one draft — which app it
 * belongs to, the open project, and every unsaved edit and pick —
 * changes only through these transitions, so the invariants are
 * testable without the page. The invariant that matters most: the
 * picker and the open draft can never name different apps.
 */
export function createHookCtaDraft({ profileId = "" } = {}) {
  return { profileId, project: null, edits: {}, picks: {} };
}

export function hookCtaDraftReducer(state, action) {
  switch (action.type) {
    case "discard-edits":
      return { ...state, edits: {}, picks: {} };
    case "profile-selected":
      // A different app is a different draft: the saved row belongs
      // to the profile it was created under, so the draft resets and
      // the create effect starts the new app's draft.
      return createHookCtaDraft({ profileId: action.id });
    case "profile-loaded":
      // The page load names the app it settled on. When that app is
      // not the open draft's app — the load re-runs when the
      // ?project= link that opened the draft is left behind, e.g.
      // the sidebar's plain HookSnap link — the open draft belongs
      // to another app and must not stand under this one's name:
      // its hook, its edits and its render would all keep targeting
      // the original app while the picker shows the new one. Reset
      // to a fresh draft for the named app, exactly as a picker
      // switch does. A draft of the named app is kept whole.
      if (state.project && state.project.brand_profile_id && state.project.brand_profile_id !== action.id) {
        return createHookCtaDraft({ profileId: action.id });
      }
      return { ...state, profileId: action.id };
    case "edit-field": {
      // The wizard draft's field-edit shape (wizardDraft.js), which
      // is what the shared direction hook dispatches: a pick is a
      // local edit until the autosave lands it, and a pick that
      // restates the saved value is no edit at all. The fallback
      // stands in for the saved value only when the row carries
      // none — it is not a second value a pick can restate. This
      // reducer once deleted any edit equal to the fallback even
      // when the saved row held the other value, so a draft saved
      // silent could never be switched back to talking: the tap
      // produced no edit, no save, and no visible change (Kasra's
      // live report, Nov 21 2026 — the repair in ADR 0248). The
      // editors ride the same action, so every unsaved change on
      // the page lives in one edits object and one autosave
      // carries them all.
      const edits = { ...state.edits, [action.field]: action.value };
      if (
        action.omitDefault &&
        action.value === (state.project?.[action.field] || action.fallback || "") &&
        !Object.prototype.hasOwnProperty.call(action.saving || {}, action.field)
      ) {
        delete edits[action.field];
      }
      // The pick record (ADR 0373, the wizard draft's own rule
      // carried over): a pick-shaped edit is remembered as a pick
      // even when it restates the saved value and stores no edit
      // above — the click happened, and editPick below reads the
      // record first. Without it the Character stays silent tap
      // on a draft standing silent since its creation changed
      // nothing anywhere and the pill read as dead, exactly as
      // on Create. Save adoptions keep the record; opening a
      // draft or switching apps clears it, so an untouched draft
      // still shows no pick (ADR 0364).
      //
      // The record — and the restatement test above — key on the
      // pick's presence, never its truthiness (Kasra's live
      // report, Nov 28 2026): a pick whose value is "" (the
      // Focus slider's left stop, "Let the app choose") is a
      // choice the founder made, distinct from no pick at all.
      // The old shape recorded nothing for a falsy value and
      // deleted its edit outright, so over a saved focus line
      // the left stop could never take — no edit stood, the
      // clear never saved, and the read fell back to the saved
      // line and snapped the knob back to it. Now a "" pick
      // restates only when the saved value is itself "", stands
      // as a real edit over a saved line, and is remembered.
      const picks = action.omitDefault
        ? { ...state.picks, [action.field]: action.value }
        : state.picks;
      return { ...state, edits, picks };
    }
    case "draft-opened":
      return {
        profileId: action.project.brand_profile_id || "",
        project: action.project,
        edits: {},
        picks: {},
      };
    case "project-received":
      return { ...state, project: action.project };
    case "picks-saved": {
      // A save flight snapshots `edits` when it starts; a pick that
      // lands while the flight is in the air is newer than the
      // snapshot and must survive the adoption (the wizardDraft
      // plan-accepted rule, carried over).
      const saved = action.savedEdits || {};
      const edits = {};
      for (const [field, value] of Object.entries(state.edits || {})) {
        if (!(field in saved) || saved[field] !== value) edits[field] = value;
      }
      return { ...state, project: action.project, edits };
    }
    default:
      throw new Error(`Unknown hook-cta draft transition: ${action.type}`);
  }
}
