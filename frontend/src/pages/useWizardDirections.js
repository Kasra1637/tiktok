import { useEffect, useRef, useState } from "react";
import { api, getErrorMessage } from "../lib/api";

/**
 * Direction dropdown lifecycle: one owner for profile- and angle-keyed options,
 * per-app picks, saved-plan matching and per-field refresh.
 *
 * The option lists are also keyed on the camera setup (ADR 0220): a fixed
 * camera is indoors only (ADR 0219), so the server filters the location
 * list for it, and flipping the setup re-reads the list under the new one.
 *
 * Navigation safety: every load carries a request id, picks reset when the
 * profile changes, and a refresh never destroys the founder's current pick.
 *
 * There is deliberately no Tone or Voice pick here: the plan and the strategy
 * write this video's delivery from its own objective, audience and angle
 * emotion, so voice direction is set per video, never from a control (ADR 0102,
 * superseding 0091). Nor is Lighting a pick: the strategy's scene states it
 * from the video's own context — only Location and Wardrobe stay pickable. A
 * saved tone or voice on an existing project still rides into plan and
 * strategy generation untouched.
 */
export function useWizardDirections({ profileId, project, angle, dispatchDraft, cameraSetup = "", backdropMode = "", onLocationPick = null, wardrobeLocationRef = null, locationPickRef = null, wearer = "", wardrobeMomentRef = null }) {
  const [directionOptions, setDirectionOptions] = useState(null);
  // Whether the options read for the current profile has settled —
  // landed OR failed (ADR 0356). HookSnap's section cascade reads
  // it to know the direction step is done being prepared; a failed
  // read settles too, so the cascade can never wait forever on a
  // read that already answered with an error. The wizard ignores it.
  const [directionSettled, setDirectionSettled] = useState(false);
  const angleId = angle?.id || "";
  const directionRequestRef = useRef(0);

  useEffect(() => {
    const request = ++directionRequestRef.current;
    if (!profileId) {
      setDirectionOptions(null);
      setDirectionSettled(false);
      return undefined;
    }
    setDirectionSettled(false);
    let cancelled = false;
    api.getDirectionOptions(profileId, angleId, cameraSetup, backdropMode, wearer)
      .then((data) => {
        if (!cancelled && directionRequestRef.current === request) {
          setDirectionOptions(data);
          setDirectionSettled(true);
        }
      })
      .catch(() => {
        if (!cancelled && directionRequestRef.current === request) {
          setDirectionOptions(null);
          setDirectionSettled(true);
        }
      });
    return () => {
      cancelled = true;
    };
    // The wearer pick re-reads the lists like a camera flip
    // (Dec 8 2026): a flip re-deals the wardrobe options to the
    // new setting on the spot, and the derivation below drops a
    // wardrobe pick the re-dealt list no longer carries — the
    // server cleared the stored pick in the same save, so the
    // two never disagree.
  }, [profileId, angleId, cameraSetup, backdropMode, wearer]);

  const [dirSel, setDirSel] = useState({ location: "", lighting: "", wardrobe: "" });

  // Set only by a Location or Wardrobe refresh (Nov 30 2026):
  // the fresh set takes over the slider and the pick moves to
  // its first option, but the pick's own save is still in flight
  // when the refreshed list lands — and that list carries the
  // old pick on its last seat, so the saved-text derivation
  // below would restore the old pick over the refresh's pick
  // (for Wardrobe, the saved visual direction still names the
  // old outfit, which the list still carries). The guard names
  // the refresh's pick and its field for exactly that one
  // derivation; the derivation spends it, and a manual pick of
  // the same field clears it.
  const refreshPickRef = useRef(null);

  // Every option shown for each field this session (the variety
  // round, Nov 30 2026): the offered lists as they land and every
  // fresh set a refresh returns, accumulated in shown order. A
  // refresh sends the whole history as its avoid list, so an
  // option shown two refreshes ago — long gone from the standing
  // stops — still never comes back. The list resets with the
  // profile; it is a session memory, not a stored one.
  const shownHistoryRef = useRef({});

  useEffect(() => {
    if (!directionOptions) return;
    const history = shownHistoryRef.current;
    for (const [field, list] of Object.entries(directionOptions)) {
      if (!Array.isArray(list)) continue;
      const seen = history[field] || (history[field] = []);
      for (const option of list) {
        if (option && !seen.includes(option)) seen.push(option);
      }
    }
  }, [directionOptions]);

  useEffect(() => {
    refreshPickRef.current = null;
    shownHistoryRef.current = {};
    setDirSel({ location: "", lighting: "", wardrobe: "" });
  }, [profileId]);

  const savedDirectionsRef = useRef(null);
  savedDirectionsRef.current = {
    visual: project?.visual_direction || "",
    location: project?.location || "",
  };

  const matchedProjectRef = useRef(null);

  useEffect(() => {
    if (!directionOptions) return;
    // A takeover refresh's guard, spent by this derivation: see
    // refreshPickRef above. A guard for another project, for
    // another field, or one whose pick the landed list no
    // longer carries, names nothing for that field and the
    // derivation stands as it always has.
    const refreshPick = refreshPickRef.current;
    refreshPickRef.current = null;
    const refreshFor = (field, list) =>
      refreshPick && refreshPick.field === field && refreshPick.projectId === project?.id
        && (list || []).includes(refreshPick.value)
        ? refreshPick.value
        : "";
    const refreshLocation = refreshFor("location", directionOptions.location);
    const refreshWardrobe = refreshFor("wardrobe", directionOptions.wardrobe);
    // A re-read of the lists (the camera setup flipped, the angle
    // changed) must not clobber a pick the founder just made on this
    // same project before it saved: a pick that is still offered
    // survives the re-derivation. A pick the new list no longer offers
    // — an outdoor place under a fixed camera — falls out instead,
    // which is the section's ineligible-value pattern: the pick reads
    // empty and the section names why (ADR 0220).
    const sameProject = matchedProjectRef.current === project?.id;
    matchedProjectRef.current = project?.id;
    const { visual: savedVisual, location: savedLocation } = savedDirectionsRef.current;
    const matchPart = (text, list) =>
      (list || []).find((option) => text && text.toLowerCase().includes(option.toLowerCase())) || "";
    setDirSel((previous) => {
      const keep = (pick, list) =>
        sameProject && pick && (list || []).includes(pick) ? pick : "";
      return {
        location: refreshLocation || matchPart(savedLocation, directionOptions.location) || matchPart(savedVisual, directionOptions.location) || keep(previous.location, directionOptions.location),
        // No Lighting control reads this slot any more; it is kept so a wardrobe
        // pick recomposes the strategy's own lighting word instead of dropping it.
        lighting: matchPart(savedVisual, directionOptions.lighting) || keep(previous.lighting, directionOptions.lighting),
        wardrobe: refreshWardrobe || matchPart(savedVisual, directionOptions.wardrobe) || keep(previous.wardrobe, directionOptions.wardrobe),
      };
    });
  }, [project?.id, directionOptions]);

  const pickScenePart = (field) => (value) => {
    // A manual pick of the guarded field spends any refresh
    // guard still standing for it: the founder's own choice is
    // the pick now.
    if (refreshPickRef.current?.field === field) refreshPickRef.current = null;
    const next = { ...dirSel, [field]: value };
    setDirSel(next);
    if (field === "location") {
      // HookSnap's Location pick rides its own draft field
      // (hook_location_pick, Nov 30 2026): the host passes its
      // own pick path, and the shared location-field dispatch
      // below is Create's alone.
      if (onLocationPick) {
        onLocationPick(value);
        return;
      }
      dispatchDraft({ type: "edit-field", field: "location", value, omitDefault: true });
      return;
    }
    const composed = [next.lighting, next.wardrobe].filter(Boolean).join(", ");
    dispatchDraft({ type: "edit-field", field: "visual_direction", value: composed, omitDefault: true });
  };

  const [refreshingField, setRefreshingField] = useState("");
  const [refreshError, setRefreshError] = useState("");

  const refreshDirectionField = (field) => async () => {
    if (!profileId || refreshingField) return;
    setRefreshingField(field);
    setRefreshError("");
    try {
      // The avoid list is the field's whole shown history (the
      // variety round): the accumulated record, plus the standing
      // list merged in at send time in case a list landed in the
      // same tick. HookSnap's "App chooses" is composed above this
      // hook and never stands in these lists, so it never enters
      // the avoid list.
      const shownHistory = [
        ...(shownHistoryRef.current[field] || []),
        ...(directionOptions?.[field] || []),
      ].filter((value, index, all) => value && all.indexOf(value) === index);
      const data = await api.refreshDirectionOptions(profileId, {
        field,
        avoid: shownHistory,
        angleId: angle?.id || "",
        cameraSetup,
        // Wardrobe reads the location (Kasra's order, Nov 29 2026):
        // its fresh options are grounded in the current place pick,
        // so an outdoor place never earns sleepwear. No other field
        // sends it. HookSnap passes its RESOLVED location through
        // the ref (Nov 30 2026): the derived or Moment-qualified
        // place the render will show, not the raw pick.
        location: field === "wardrobe" ? (wardrobeLocationRef?.current || dirSel.location || "") : "",
        // The demo backdrop (Dec 2 2026): a wardrobe refresh under
        // the demo pick drops magenta-family options server-side.
        // Only Create passes a backdrop mode; HookSnap sends none
        // and its refresh is exactly as before.
        backdropMode: field === "wardrobe" ? backdropMode : "",
        // The wearer pick (Dec 8 2026): a wardrobe refresh is
        // written and judged for the standing wearer; no pick —
        // or any other field — sends nothing and the grounding
        // is exactly as it was.
        wearer: field === "wardrobe" ? wearer : "",
        // The resolved Moment (Dec 14 2026): a wardrobe refresh is
        // written and judged for the situation the video happens
        // in — its setting and its customs. HookSnap passes its
        // resolved Moment pick through the ref; Create passes none
        // (it carries no Moment pick) and the server resolves the
        // angle's moment instead. No moment — or any other field —
        // sends nothing and the grounding is exactly as it was.
        moment: field === "wardrobe" ? (wardrobeMomentRef?.current || "") : "",
      });
      const fresh = (data?.options || []).filter(Boolean);
      if (fresh.length > 0) {
        // The fresh set joins the shown history at once, so even
        // a second refresh clicked before the merged list lands
        // already avoids it.
        const seen = shownHistoryRef.current[field]
          || (shownHistoryRef.current[field] = []);
        for (const option of fresh) {
          if (!seen.includes(option)) seen.push(option);
        }
        setDirectionOptions((previous) => {
          if (!previous) return previous;
          const pick = dirSel[field] || "";
          if (field === "location" || field === "wardrobe") {
            // Location takes over (Kasra's order, Nov 30 2026,
            // his pick of the recommended behaviour) — and
            // Wardrobe takes over the same way (Kasra's report,
            // later Nov 30 2026: after its New options the first
            // option still showed the old outfit, "Comfortable
            // cream knit", and the set never visibly became new
            // choices): the fresh set becomes the slider's stops
            // in its returned order, and an old pick the fresh
            // set does not carry survives on the LAST seat,
            // displacing the third fresh option — the standing
            // last-seat rule, never a four-stop shape, so the
            // pick is never destroyed. Every other field keeps
            // the standing merge below: the current pick placed
            // first, the pick itself unmoved.
            // The takeover budget is three for every field
            // (Kasra's universal three cap, Dec 11 2026): a pick
            // never stands on more than three options. HookSnap's
            // Location (the onLocationPick host) already budgeted
            // three real options beside its "App chooses" stop
            // (Nov 30 2026); the cap makes the budget universal.
            const seatBudget = 3;
            const standing = fresh.slice(0, seatBudget);
            const merged = pick && !standing.includes(pick)
              ? [...standing.slice(0, seatBudget - 1), pick]
              : standing;
            return { ...previous, [field]: merged };
          }
          const merged = pick && !fresh.includes(pick) ? [pick, ...fresh] : [...fresh];
          return { ...previous, [field]: merged };
        });
        const appChoosesStands =
          field === "location" && Boolean(onLocationPick) &&
          locationPickRef?.current === "App chooses";
        if ((field === "location" || field === "wardrobe") && directionOptions && !appChoosesStands) {
          // The pick moves to the first fresh option through
          // the manual pick's own path (pickScenePart → the
          // draft's edit-field), so it autosaves exactly as a
          // tap or drag would; the guard keeps the derivation
          // above from restoring the saved text's pick before
          // that save lands. HookSnap's "App chooses" is the
          // one exception: refreshing the offered places must
          // not turn the app's choice into a manual pick.
          pickScenePart(field)(fresh[0]);
          refreshPickRef.current = { projectId: project?.id, field, value: fresh[0] };
        }
      } else {
        // An empty success is the failure wearing a 200 (ADR 0257):
        // the endpoint fails loudly when nothing survives its filters,
        // and the hook never swallows an empty list either — the
        // section's error line names it instead of the button dying
        // silently in the founder's hand.
        setRefreshError("AI direction options failed. Please try again.");
      }
    } catch (err) {
      setRefreshError(getErrorMessage(err));
    } finally {
      setRefreshingField("");
    }
  };

  const refreshProps = (field, testId) => ({
    onRefresh: refreshDirectionField(field),
    refreshing: refreshingField === field,
    refreshTestId: testId,
  });

  return {
    directionOptions,
    directionSettled,
    dirSel,
    pickScenePart,
    refreshingField,
    refreshError,
    refreshDirectionField,
    refreshProps,
  };
}
