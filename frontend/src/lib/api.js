import axios from "axios";
import { isClerkConfigured } from "./clerk";
import { shouldRetryWithFreshToken, shouldForceSignIn } from "./authRecovery";
import { signInPathFor } from "./authRedirect";
import { errorMessageFor } from "./errorMessage";

const BACKEND_URL = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/+$/, "");
const API = `${BACKEND_URL}/api`;

// An empty BACKEND_URL is correct in production (Dockerfile builds with it
// empty so the served bundle calls same-origin), but in development it means
// the dev server was started without frontend/.env and EVERY call 404s
// against the dev server itself. That used to surface as a bare 404 per
// action, so say the remedy once, loudly, where the dev will see it.
if (!BACKEND_URL && process.env.NODE_ENV !== "production") {
  // eslint-disable-next-line no-console
  console.error(
    "REACT_APP_BACKEND_URL is unset, so API calls go to the dev server itself and fail. " +
      'From the repo root run: echo "REACT_APP_BACKEND_URL=http://localhost:8000" > frontend/.env, then restart the dev server.'
  );
}

export const mediaUrl = (path) => {
  if (!path) return null;
  if (path.startsWith("http")) return path;
  return `${BACKEND_URL}${path.startsWith("/") ? path : `/${path}`}`;
};

/**
 * The URL the editor can actually fetch, always the durable copy, never the
 * provider's link.
 *
 * `r2_url` holds the finished clip the app saved: the durable R2 upload when
 * it succeeded, or the /api/media/videos/{id}.mp4 path for a local fallback.
 * `video_url` holds the provider's temporary link, and it is the only place
 * that link floats: the browser can never fetch it, because it requires a
 * bearer token and then expires. Never give a provider link to a fetch or a
 * <video>.
 */
export const durableMediaUrl = (row) => {
  if (row?.playback_url) return mediaUrl(row.playback_url);
  const durable = row?.r2_url;
  if (durable && durable.startsWith("http")) return mediaUrl(durable);
  const local = durable || row?.video_url;
  if (local && local.startsWith("/api/media/videos/")) return mediaUrl(local);
  return null;
};

/**
 * A same-origin URL that saves the clip as a file.
 *
 * The playback href cannot be reused directly. A durable clip usually lives in
 * R2, so `r2_url` is an ABSOLUTE cross-origin URL, and browsers ignore the
 * `download` attribute on cross-origin hrefs -- the button opened the video in
 * a tab instead of saving it. `playback_url` is the signed same-origin app
 * route, which is always preferred here for that reason.
 *
 * The signature is minted server-side from MEDIA_URL_SECRET and cannot be
 * computed in the browser, so the signed path is reused and `/download` is
 * spliced in ahead of the query string rather than re-signed here.
 *
 * Returns null when there is no playable same-origin source, so a caller can
 * omit the button rather than offer one that cannot save.
 */
export const downloadMediaUrl = (row) => {
  const signed = row?.playback_url;
  if (signed) return mediaUrl(signed.replace(/(\.mp4)(\?|$)/, "$1/download$2"));
  const durable = durableMediaUrl(row);
  if (durable && durable.startsWith("/api/media/videos/")) {
    return durable.replace(/(\.mp4)(\?|$)/, "$1/download$2");
  }
  return null;
};

const client = axios.create({ baseURL: API, timeout: 120000 });

// AI generation gets its own limits, because the 120s default is exactly
// ONE server-side model call's budget: ai_service._chat_json runs with
// timeout=120 per attempt and attempts=2 by default, and the generation
// endpoints chain those calls inside a single request (the plan pass is
// a draft + a hook bake-off + editorial attempts; refresh and approve
// run research and then angle generation; the strategy call alone
// retries three 120s attempts). On the default the browser aborted
// healthy work mid-flight and the founder met axios' raw "timeout of
// 120000ms exceeded" — the recurring error of Nov 14. The limits follow
// the two shapes of server work, not the endpoints' typical ETAs:
// - AI_CALL_TIMEOUT: one model-call family, plus the bounded correction
//   or retry it may make (research, goals, templates, opening messages,
//   direction refresh, post kit).
// - AI_CHAIN_TIMEOUT: endpoints that serially chain model calls (plan,
//   plan-and-strategy, strategy, strategy suggestions, angles, the
//   rewrites, and the profile flows that generate angles in-request).
// Ordinary calls — saves, reads, the render submit — keep the default:
// their waits are short, or are the polling progress, not this request.
const AI_CALL_TIMEOUT = 300000;
const AI_CHAIN_TIMEOUT = 600000;
// The one-pass plan+strategy flight's own limit (Dec 14 2026): the
// server caps that pass at a one-minute generation budget, so the
// client waits just past the cap (75s) instead of the chain's ten
// minutes — a stuck pass frees its button right after the minute,
// not ten minutes later. The standalone plan and strategy calls
// keep the chain limit above.
const PLAN_PASS_TIMEOUT = 75000;

// The generation poll gets the save's own limit (ADR 0395): the poll
// that notices a finished render now runs the durable save inside its
// own request — post-response work is starved of CPU on the deployed
// service's request-based billing, which is what stretched plain saves
// past ten minutes — and the server bounds one save at 1,800s
// (_PERSIST_EXECUTION_LIMIT_SECONDS in backend/server.py). The poll's
// limit sits just past that bound so the browser never aborts a
// healthy save mid-flight the way the 120s default once did; the
// answer it waits for is the completed row itself.
const SAVE_POLL_TIMEOUT = 1900000;

/**
 * The session token source, registered once from inside <ClerkProvider> (see
 * components/auth/AuthTokenBridge.jsx). A module slot rather than an import of
 * Clerk state, because this module must stay usable in no-auth mode where no
 * provider exists at all.
 *
 * The registered function receives whatever options object the caller passes
 * through, so the 401 path below can force a fresh token with
 * `{ skipCache: true }` using the same source as the first attempt.
 */
let getTokenFn = null;
let authUserId = null;
let recoveringSession = false;

export function setAuthTokenProvider(fn, userId = null) {
  authUserId = userId;
  getTokenFn = typeof fn === "function" ? fn : null;
}

async function currentToken(forceFresh = false) {
  const opts = forceFresh ? { skipCache: true } : undefined;
  if (getTokenFn) {
    try {
      const t = await getTokenFn(opts);
      if (t) return t;
    } catch {
      // Fall through to the legacy global read below.
    }
  }
  try {
    const clerk = typeof window !== "undefined" ? window.Clerk : null;
    if (clerk && clerk.session) {
      const t = await clerk.session.getToken(opts);
      if (t) return t;
    }
  } catch (e) {
    console.warn("Failed to attach auth token:", e);
  }
  return null;
}

/**
 * Attach the Clerk session JWT to every outgoing request.
 *
 * If no token is available the request goes out without one. In no-auth mode
 * the backend files everything under "anonymous" and that is correct; when
 * auth is configured the backend answers 401, which the response interceptor
 * below handles — never the page-level `.catch(() => setX([]))` handlers.
 */
client.interceptors.request.use(async (config) => {
  if (!config._authRetried) config._authUserId = authUserId;
  const token = config._authRetried ? null : await currentToken();
  if (config._authUserId !== authUserId || recoveringSession) {
    throw new axios.CanceledError("The account session changed.");
  }
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * A 401 must never resolve as data.
 *
 * The failure this exists for: a request goes out with a stale or missing
 * token (transient refresh failure, expired session mid-use), the backend
 * answers 401, and the page's error handler converts it to an empty list —
 * so a profile that exists renders as "no apps". First the request is
 * retried once with a forced-fresh token, which heals the transient case
 * invisibly. If that still 401s the session is dead: when the request had
 * actually attempted authentication, the user is sent to sign in again
 * instead of staring at someone else's (empty) state. Requests that carried
 * no credentials — public endpoints, no-auth mode — are left alone so a
 * marketing visitor is never bounced to sign-in by a backend misconfiguration.
 */
client.interceptors.response.use(
  (response) => {
    if (response.config._authUserId !== authUserId || recoveringSession) {
      throw new axios.CanceledError("The account session changed.");
    }
    return response;
  },
  async (err) => {
    const config = err?.config;
    const status = err?.response?.status;
    if (!config || status !== 401 || config._authUserId !== authUserId || recoveringSession) throw err;
    const attemptedAuth = Boolean(config.headers?.Authorization);
    if (shouldRetryWithFreshToken({ status, alreadyRetried: config._authRetried })) {
      config._authRetried = true;
      const fresh = await currentToken(true);
      if (config._authUserId !== authUserId || recoveringSession) throw err;
      if (fresh) {
        config.headers = config.headers || {};
        config.headers.Authorization = `Bearer ${fresh}`;
        return client(config);
      }
    }
    if (
      typeof window !== "undefined" &&
      shouldForceSignIn({ attemptedAuth, clerkConfigured: isClerkConfigured, pathname: window.location.pathname })
    ) {
      recoveringSession = true;
      const target = signInPathFor(window.location);
      // Clerk can still see a session locally after the API rejects its fresh token.
      Promise.resolve().then(() => window.Clerk?.signOut?.({ redirectUrl: target }))
        .catch(() => {})
        .finally(() => {
          if (window.location.pathname !== "/sign-in") window.location.replace(target);
        });
    }
    throw err;
  }
);

// Cloud Run answers any single HTTP/1 request over 32 MiB with a 413 before
// the app runs, and a 30s+ TikTok export at 8 Mbps clears that line. Past
// this size the save goes up in parts: every request stays far under the
// ceiling and the server joins them, so a long export saves like a short one.
export const DEMO_CTA_PART_BYTES = 8 * 1024 * 1024;
const DEMO_CTA_SAVE_TIMEOUT = 300000;

// The library's own ceiling and part size (ADR 0389): a file past 8 MB goes
// up in parts for the same reason the export does, and the Assets page states
// the cap before a file is chosen.
export const ASSET_PART_BYTES = 8 * 1024 * 1024;
export const ASSET_MAX_BYTES = 200 * 1024 * 1024;
const ASSET_UPLOAD_TIMEOUT = 300000;

function newUploadId() {
  try {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
  } catch {
    // Fall through to the Math.random fallback below.
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

function revisionPrecondition(revision) {
  return Number.isSafeInteger(revision) && revision > 0 ? { expected_revision: revision } : {};
}

export const api = {
  // Brand profile / Content Remixer
  getActiveBrand: (preferredProfileId) =>
    client.get("/brand/active", { params: { preferred_profile_id: preferredProfileId || undefined } }).then((r) => r.data),
  getBrand: (id) => client.get(`/brand/${id}`).then((r) => r.data),
  createBrand: (payload) => client.post("/brand", payload).then((r) => r.data),
  updateBrand: (id, payload) => client.patch(`/brand/${id}`, payload).then((r) => r.data),

  // App Profiles (template-studio workflow: research -> review/approve -> refresh)
  researchAppProfile: (payload) => client.post("/app-profiles/research", payload, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),
  getAppProfiles: (signal) => client.get("/app-profiles", { signal }).then((r) => r.data),
  generateOpeningMessages: (profileId, previous) =>
    client.post("/demo-cta/opening-messages", { profile_id: profileId || null, previous }, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),
  getAppProfile: (id) => client.get(`/app-profiles/${id}`).then((r) => r.data),
  // The character's own cloned voice (Dec 21 2026): the seat's state
  // read, the staged sample (multipart: the recording, the agreement
  // affirmation, and the sample's words starting with the agreement
  // line), and the keep / discard / delete calls that settle it.
  getProfileVoice: (id) => client.get(`/app-profiles/${id}/voice`).then((r) => r.data),
  sampleProfileVoice: (id, formData) =>
    client.post(`/app-profiles/${id}/voice/sample`, formData, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  acceptProfileVoice: (id, payload) =>
    client.post(`/app-profiles/${id}/voice/accept`, payload).then((r) => r.data),
  discardProfileVoice: (id, payload) =>
    client.post(`/app-profiles/${id}/voice/discard`, payload).then((r) => r.data),
  deleteProfileVoice: (id) => client.delete(`/app-profiles/${id}/voice`).then((r) => r.data),
  // The presenter's voice reference, sent direct to the video
  // model (Dec 22 2026): the seat's state read, the upload that
  // stands a clip on the character (multipart: the clip alone —
  // the upload is the save), and the delete that removes it.
  getProfileVoiceReference: (id) => client.get(`/app-profiles/${id}/voice-reference`).then((r) => r.data),
  uploadProfileVoiceReference: (id, formData) =>
    client.post(`/app-profiles/${id}/voice-reference`, formData, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  deleteProfileVoiceReference: (id) => client.delete(`/app-profiles/${id}/voice-reference`).then((r) => r.data),
  getProfileDeletionImpact: (id, signal) =>
    client.get(`/app-profiles/${id}/deletion-impact`, { signal }).then((r) => r.data),
  deleteAppProfile: (id, expectedSnapshot) =>
    client.delete(`/app-profiles/${id}`, {
      params: { expected_snapshot: expectedSnapshot },
    }).then((r) => r.data),
  updateAppProfile: (id, payload, revision) =>
    client.patch(`/app-profiles/${id}`, { ...payload, ...revisionPrecondition(revision) }).then((r) => r.data),
  approveAppProfile: (id, applyPending = true, revision) =>
    client.post(`/app-profiles/${id}/approve`, {
      apply_pending: applyPending,
      ...revisionPrecondition(revision),
    }, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  refreshAppProfile: (id, revision) =>
    client.post(`/app-profiles/${id}/refresh`, revisionPrecondition(revision), { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  regenerateEverything: (id, revision) =>
    client.post(`/app-profiles/${id}/regenerate-everything`, revisionPrecondition(revision), { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),

  // Content angles (per App Profile). The camera setup only shapes how
  // the returned angles are DISPLAYED: for a fixed camera the server
  // restates an outdoor angle's places indoors (ADR 0233), because the
  // angles were written before the setup was picked (ADR 0220). It never
  // aims or filters generation, and the stored angles never change.
  getContentAngles: (profileId, cameraSetup = "") =>
    client.get(`/app-profiles/${profileId}/content-angles`, {
      params: { ...(cameraSetup ? { camera_setup: cameraSetup } : {}) },
    }).then((r) => r.data),
  // An objective aims the fresh set at the video already chosen; empty
  // (nothing picked yet) reads exactly as before.
  generateContentAngles: (profileId, { objective, cameraSetup } = {}) =>
    client.post(`/app-profiles/${profileId}/content-angles`, {
      ...(objective ? { objective } : {}),
      ...(cameraSetup ? { camera_setup: cameraSetup } : {}),
    }, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  // Regenerate replaces only the AI-derived angles; hand-written angles are
  // kept server-side, so this is safe to offer on a populated list.
  regenerateContentAngles: (profileId, { objective, cameraSetup } = {}) =>
    client.post(`/app-profiles/${profileId}/content-angles/regenerate`, {
      ...(objective ? { objective } : {}),
      ...(cameraSetup ? { camera_setup: cameraSetup } : {}),
    }, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  // The pre-click half of the regen count (ADR 0198): how many of this
  // profile's drafts a regenerate would cost their stories, readable
  // before anything is deleted so the confirm can name the cost.
  getAngleRegenImpact: (profileId) =>
    client.get(`/app-profiles/${profileId}/content-angles/regen-impact`).then((r) => r.data),
  // Cycle this angle's six goal suggestions to the next deterministic variant
  // order. Free: no model call. Persisted server-side, so reloads keep it.
  regenerateContentAngleGoals: (profileId, angleId) =>
    client
      .post(`/app-profiles/${profileId}/content-angles/${angleId}/regenerate-goals`)
      .then((r) => r.data),
  // Six live video goals for one selected angle, generated from the
  // angle's full context. Billed — the wizard only calls this on the
  // founder's Generate click, never on angle pick.
  generateAngleGoals: (profileId, angleId) =>
    client
      .post(`/app-profiles/${profileId}/content-angles/${angleId}/live-goals`, null, { timeout: AI_CALL_TIMEOUT })
      .then((r) => r.data),
  getContentAngleGoalSuggestions: (profileId, angleId) =>
    client
      .get(`/app-profiles/${profileId}/content-angles/${angleId}/goal-suggestions`)
      .then((r) => r.data),
  createContentAngle: (profileId, payload) =>
    client.post(`/app-profiles/${profileId}/content-angles/manual`, payload).then((r) => r.data),
  updateContentAngle: (profileId, angleId, payload) =>
    client.patch(`/app-profiles/${profileId}/content-angles/${angleId}`, payload).then((r) => r.data),
  deleteContentAngle: (profileId, angleId) =>
    client.delete(`/app-profiles/${profileId}/content-angles/${angleId}`).then((r) => r.data),

  // Direction dropdowns for one profile (the section sits on the
  // Audience & template step, ADR 0220): setting, lighting, wardrobe,
  // voice and tone option lists in the profile's category group, minus
  // anything that contradicts the selected angle's opening moment — and,
  // for a fixed camera, minus any location that is not indoors
  // (ADR 0219). Deterministic mapping, no model call.
  getDirectionOptions: (profileId, angleId = "", cameraSetup = "", backdropMode = "", wearer = "") =>
    client.get(`/app-profiles/${profileId}/direction-options`, {
      params: {
        ...(angleId ? { angle_id: angleId } : {}),
        ...(cameraSetup ? { camera_setup: cameraSetup } : {}),
        ...(backdropMode ? { backdrop_mode: backdropMode } : {}),
        ...(wearer ? { wearer } : {}),
      },
    }).then((r) => r.data),

  // Fresh options for ONE direction dropdown, still profile-shaped: one
  // text model call grounded in the profile and the selected angle, avoiding
  // the options already shown. A wardrobe refresh also carries the current
  // location pick — wardrobe reads the location — and the backdrop pick:
  // with the demo behind her, magenta-family wardrobe is filtered out. A
  // wardrobe refresh also carries the wearer pick (Dec 8 2026): with it
  // standing, the fresh outfits are written and judged for that wearer. A
  // wardrobe refresh also carries the resolved Moment (Dec 14 2026): with
  // it standing, the fresh outfits are written and judged for that
  // situation — its setting and its customs. Create carries no Moment
  // pick, so it sends none and the server resolves the angle's moment.
  refreshDirectionOptions: (profileId, { field, avoid = [], angleId = "", cameraSetup = "", location = "", currentPick = "", backdropMode = "", wearer = "", moment = "" } = {}) =>
    client.post(`/app-profiles/${profileId}/direction-options/refresh`, {
      field, avoid, angle_id: angleId || undefined, camera_setup: cameraSetup || undefined,
      location: location || undefined, current_pick: currentPick || undefined,
      backdrop_mode: backdropMode || undefined, wearer: wearer || undefined,
      moment: moment || undefined,
    }, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),

  // The Voice way's made voice (Dec 5 2026, Kasra's order): one
  // speaking turn's text in, its audio out (a Blob). Any failure
  // rejects, and the walk's standing answer to a failed turn is the
  // device voice — this call is never the walk's only way to speak.
  voiceWaySpeech: (text) =>
    client.post("/voice-way/speech", { text }, { responseType: "blob", timeout: 20000 }).then((r) => r.data),

  // A fresh outcome layer for the profile (ADR 0288): one text model
  // call written from the profile's stored facts, saved over the old
  // outcome_statements and desired_outcomes. Returns the updated
  // profile, so the Focus pick's options are the fresh lines at once.
  // The avoid list carries every outcome line shown in earlier
  // refreshes this session (the variety round, Nov 30 2026): the
  // fresh layer is held against that whole history, not just the
  // layer it replaces. The moment carries the page's resolved
  // Moment pick (Kasra's order, Dec 13 2026): the Result comes
  // after the Moment, so the fresh layer is written and judged
  // as outcomes of that exact situation; an empty moment rides
  // as no pick and the refresh behaves as it always has.
  refreshProfileOutcomes: (profileId, { avoid = [], moment = "" } = {}) =>
    client.post(`/app-profiles/${profileId}/outcomes/refresh`, { avoid, moment }, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),

  // Hook templates. The standalone library is gone: the wizard picks from
  // profile-scoped recommendations. Only the read endpoints the wizard needs
  // survive here.
  getTemplates: (params = {}) => client.get("/templates", { params }).then((r) => r.data),
  getTemplateFacets: () => client.get("/templates/facets").then((r) => r.data),

  // Template recommendations
  getTemplateRecommendations: (profileId, params = {}) =>
    client.get(`/app-profiles/${profileId}/template-recommendations`, { params }).then((r) => r.data),
  // Tailored templates for one profile + objective + angle. Called when the
  // founder clicks Generate (ADR 0087); the set is generated from that angle's
  // Problem, First 3 Seconds Promise and Audience, so `angle_id` is part of the
  // request and of the cached set it returns (ADR 0089).
  ensureObjectiveTemplates: (profileId, payload) =>
    client.post(`/app-profiles/${profileId}/objective-templates`, payload, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),

  // Studio projects (guided creation)
  getStudioProjects: (params = {}) => client.get("/studio/projects", { params }).then((r) => r.data),
  getStudioProject: (id, signal) => client.get(`/studio/projects/${id}`, { signal }).then((r) => r.data),
  getStudioProjectResume: (id, signal) =>
    client.get(`/studio/projects/${id}/resume`, { signal }).then((r) => r.data),
  createStudioProject: (payload) => client.post("/studio/projects", payload).then((r) => r.data),
  updateStudioProject: (id, payload, revision) =>
    client.patch(`/studio/projects/${id}`, { ...payload, ...revisionPrecondition(revision) }).then((r) => r.data),

  // Hook + CTA drafts (ADR 0244): a video project carrying the
  // hook_cta surface marker, created through the page's own endpoint
  // (the wizard's create clamps durations to its 8-second floor and
  // a hook runs 4 or 5). The drafts list is the studio list filtered
  // to the marker — the page's rows live beside the wizard's in one
  // table, and the marker is what tells them apart.
  createHookCtaProject: (payload) => client.post("/hook-cta/projects", payload).then((r) => r.data),
  getHookCtaProjects: (profileId) =>
    client
      .get("/studio/projects", { params: { brand_profile_id: profileId } })
      .then((r) => ({
        projects: (r.data.projects || []).filter((p) => (p.surface || "") === "hook_cta"),
      })),
  // One click writes the draft's hook line and its render direction.
  generateHookLine: (id, payload = {}) => client.post(`/hook-cta/projects/${id}/hook`, payload, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  // The hook renders at its own picked seconds (exact duration).
  generateHookCta: (id, payload) => client.post(`/hook-cta/projects/${id}/generate`, payload).then((r) => r.data),
  // The caption preview (ADR 0353): one click in the Post kit card
  // writes the caption from the hook line; nothing is saved server-side.
  previewHookCtaCaption: (id) => client.post(`/hook-cta/projects/${id}/caption-preview`, {}, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),

  generatePlan: (id, payload = {}) => client.post(`/studio/projects/${id}/plan`, payload, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  // The one-pass form of the two above: the server writes the plan, then
  // builds the strategy from it, and answers once with both. This is the
  // call the Review step's generate action makes; generatePlan and
  // generateStrategy stay for the strategy panel's own rebuild, which is a
  // repair of one half, not the pass that writes both.
  generatePlanAndStrategy: (id, payload = {}) => client.post(`/studio/projects/${id}/plan-and-strategy`, payload, { timeout: PLAN_PASS_TIMEOUT }).then((r) => r.data),
  rewriteHook: (id, hookLine) => client.post(`/studio/projects/${id}/rewrite-hook`, { hook_line: hookLine }, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  rewriteLine: (id, payload) => client.post(`/studio/projects/${id}/rewrite-line`, payload, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  // A fresh cover text for the opening (ADR 0145): a suggestion only —
  // the endpoint saves nothing, and accepting goes through the normal
  // project edit, exactly like accepting a clearer line.
  suggestCoverText: (id, payload) => client.post(`/studio/projects/${id}/cover-text-suggestion`, payload, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),
  markProjectReady: (id, revision) =>
    client.post(`/studio/projects/${id}/ready`, revisionPrecondition(revision)).then((r) => r.data),
  // `duration_seconds` is not sent from here. The length is computed — a template
  // declares a `default_duration` and the project seeds from it — and the plan
  // step clamps the beats it writes to whatever the project already holds.
  // `setProjectExtendIntent` used to sit beside this: the column survives in
  // SQLite but is written nowhere and read by nothing, so a method that patched
  // it would look like it did something and change nothing.
  //
  // `setProjectHookLength` went for a different reason. It was already dead, and
  // the hook boundary is the template's call: the clamp behind it is a safety
  // net for a hand-typed value, not a control the product offers.

  // Video generation. ONE request renders the whole piece — a hook and a middle
  // — in a single pass, and the server answers 400 for a duration past the
  // model's single-pass ceiling rather than splitting or shortening it. There is
  // no `duration_plan` in the response any more, because there is no plan to
  // return: nothing is left to do after this render except the founder's own
  // demo and call to action.
  getStudioVideoModels: () => client.get("/studio/video-models").then((r) => r.data),
  generateVideo: (projectId, payload = {}) =>
    client.post(`/studio/projects/${projectId}/generate`, payload).then((r) => r.data),
  getGenerations: (params = {}) => client.get("/generations", { params }).then((r) => r.data),
  getGeneration: (id, signal) => client.get(`/generations/${encodeURIComponent(id)}`, { signal }).then((r) => r.data),
  pollGeneration: (id) => client.post(`/generations/${id}/poll`, null, { timeout: SAVE_POLL_TIMEOUT }).then((r) => r.data),
  regeneratePostKit: (id) =>
    client.post(`/generations/${id}/post-kit/regenerate`, null, { timeout: AI_CALL_TIMEOUT }).then((r) => r.data),
  updatePostKitCoverText: (id, cover_text) =>
    client.post(`/generations/${id}/post-kit/cover-text`, { cover_text }).then((r) => r.data),
  retryGeneration: (id) => client.post(`/generations/${id}/retry`).then((r) => r.data),
  retryGenerationStorage: (id) =>
    // Not a bare re-upload: when the provider download was what failed there is
    // no local file left, so this re-fetches, trims, rescales and uploads. That
    // is a full render's worth of transfer, comfortably past the 120s default —
    // and a client-side abort would leave the server working on a repair the
    // founder was already told had failed.
    client.post(`/generations/${id}/storage/retry`, null, { timeout: 600000 })
      .then((r) => r.data),
  archiveGeneration: (id) => client.post(`/generations/${id}/archive`).then((r) => r.data),
  setTikTokLink: (id, tiktok_url) =>
    client.post(`/generations/${id}/tiktok-link`, { tiktok_url }).then((r) => r.data),
  setTikTokViews: (id, tiktok_views) =>
    client.post(`/generations/${id}/tiktok-views`, { tiktok_views }).then((r) => r.data),
  // One dated reading of the posted clip's results (ADR 0117): snapshots
  // accumulate server-side and reads show the latest.
  setPerformanceSnapshot: (id, metrics) =>
    client.post(`/generations/${id}/performance-snapshot`, metrics).then((r) => r.data),
  // The founder's one verdict on the whole finished video (ADR 0124):
  // "up", "down", or null to clear. Setting one freezes the bundle of
  // everything that went out with the render, server-side.
  setVideoVerdict: (id, verdict) =>
    client.post(`/generations/${id}/verdict`, { verdict }).then((r) => r.data),

  // App-specific creative direction for the one render.
  //
  // Free — text only, no video. What is left of the old
  // strategy -> hook -> approve -> extend -> assemble chain is this and the
  // single generate above. `generateHook`, `approveGeneration`,
  // `extendGeneration`, `assembleChain` and `getGenerationContinuity` are gone
  // from the server and gone here: a hook-only render, a per-segment approval
  // gate, a repeatable extension, a join, and a seam-continuity readout were
  // five ways of describing a workflow that no longer exists, and every one of
  // them was a button a founder could click to start a render.
  generateStrategy: (id, payload = {}) =>
    client.post(`/studio/projects/${id}/strategy`, payload, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),

  // Before a rebuild, ask whether the saved Visual & audio direction moved
  // since the strategy was built (ADR 0133). Free when nothing changed —
  // the server answers without a model call — and only a real change
  // spends one plan generation on the refreshed words it offers back.
  // Nothing is saved by this call: the panel shows the suggestion, and
  // only the founder's Accept writes it, through updateStudioProject.
  suggestStrategyRefresh: (id) =>
    client.post(`/studio/projects/${id}/strategy-suggestions`, null, { timeout: AI_CHAIN_TIMEOUT }).then((r) => r.data),

  // Asset library (per App Profile)
  getAssets: (profileId, params = {}) =>
    client.get(`/app-profiles/${profileId}/assets`, { params }).then((r) => r.data),
  uploadAsset: async (profileId, formData) => {
    const file = formData.get("file");
    if (!(file instanceof Blob) || file.size <= ASSET_PART_BYTES) {
      return client
        .post(`/app-profiles/${profileId}/assets`, formData, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: ASSET_UPLOAD_TIMEOUT,
        })
        .then((r) => r.data);
    }
    // Past 8 MB the file goes up in parts under one upload id, and the server
    // joins them and stores the result exactly as a single-shot upload
    // (ADR 0389). Every request stays far under the host's 32 MB ceiling.
    const uploadId = newUploadId();
    const total = Math.ceil(file.size / ASSET_PART_BYTES);
    const kind = String(formData.get("kind") || "");
    for (let index = 0; index < total; index += 1) {
      const part = new FormData();
      part.append("index", String(index));
      part.append("total", String(total));
      part.append("profile_id", profileId);
      part.append("kind", kind);
      part.append(
        "chunk",
        file.slice(index * ASSET_PART_BYTES, (index + 1) * ASSET_PART_BYTES),
        `part-${index}.bin`
      );
      await client.post(`/assets/uploads/${uploadId}/parts`, part, { timeout: ASSET_UPLOAD_TIMEOUT });
    }
    return client
      .post(
        `/assets/uploads/${uploadId}/complete`,
        {
          profile_id: profileId,
          kind,
          filename: file.name || "upload",
          content_type: file.type || "",
          label: String(formData.get("label") || ""),
          notes: String(formData.get("notes") || ""),
          rights_confirmed: String(formData.get("rights_confirmed")) === "true",
          total,
        },
        { timeout: ASSET_UPLOAD_TIMEOUT }
      )
      .then((r) => r.data);
  },
  updateAsset: (id, payload) => client.patch(`/assets/${id}`, payload).then((r) => r.data),
  deleteAsset: (id) => client.delete(`/assets/${id}`).then((r) => r.data),
  bulkDeleteAssets: (assetIds) =>
    client.post(`/assets/bulk-delete`, { asset_ids: assetIds }).then((r) => r.data),
  getAssetUsage: (id) => client.get(`/assets/${id}/usage`).then((r) => r.data),
  attachAsset: (projectId, payload) =>
    client.post(`/studio/projects/${projectId}/assets`, payload).then((r) => r.data),
  detachAsset: (projectId, assetId, revision) =>
    client.delete(`/studio/projects/${projectId}/assets/${assetId}`, {
      params: revisionPrecondition(revision),
    }).then((r) => r.data),

  // Native Product Demo + CTA export. The editor lives inside HookForge, so the
  // finished clip is posted as multipart from the same origin. FormData is
  // passed straight through: the client sets the boundary itself, and setting
  // it by hand is what breaks.
  //
  // `generationId` is optional. With one, the export is filed beside that render
  // and inherits its lineage; without one it is saved as a standalone clip, which
  // is the bring-your-own-footage path through the editor.
  //
  // Past 8 MB the file goes up in 8 MB parts with a final complete call,
  // because no single request may trip the host's 32 MB ceiling. Small
  // exports keep the exact single-request path they always had.
  saveDemoCtaExport: async (generationId, blob, filename = "demo-cta.mp4", owner, exportId = newUploadId()) => {
    if (!owner) throw new Error("Sign in to the account that created this export before saving.");
    // The verified server identity must still match the one that owns these
    // bytes, even after a token refresh or between multipart requests.
    const headers = { "X-Export-Owner": owner, "X-Export-Id": exportId };
    const path = generationId
      ? `/generations/${generationId}/demo-cta-result`
      : "/demo-cta-result";
    if (blob.size <= DEMO_CTA_PART_BYTES) {
      const form = new FormData();
      form.append("file", blob, filename);
      return client.post(path, form, { headers }).then((r) => r.data);
    }
    const uploadId = newUploadId();
    const total = Math.ceil(blob.size / DEMO_CTA_PART_BYTES);
    for (let index = 0; index < total; index++) {
      const start = index * DEMO_CTA_PART_BYTES;
      const part = new FormData();
      part.append("index", String(index));
      part.append("total", String(total));
      part.append("chunk", blob.slice(start, start + DEMO_CTA_PART_BYTES, "video/mp4"), `part-${index}.bin`);
      await client.post(`/demo-cta-uploads/${uploadId}/parts`, part, { headers, timeout: DEMO_CTA_SAVE_TIMEOUT });
    }
    return client
      .post(
        `/demo-cta-uploads/${uploadId}/complete`,
        { generation_id: generationId || null, filename, total },
        { headers, timeout: DEMO_CTA_SAVE_TIMEOUT }
      )
      .then((r) => r.data);
  },

  // History
  getGenerationHistory: (params = {}) =>
    client.get("/history/generations", { params }).then((r) => r.data),
  deleteGeneration: (id) => client.delete(`/generations/${id}`).then((r) => r.data),
  bulkDeleteGenerations: (generationIds) =>
    client.post(`/generations/bulk-delete`, { generation_ids: generationIds }).then((r) => r.data),

  // Feedback
  getFeedbackCatalog: () => client.get("/feedback/catalog").then((r) => r.data),
  recordFeedback: (payload) => client.post("/feedback", payload).then((r) => r.data),
  getFeedback: (params = {}) => client.get("/feedback", { params }).then((r) => r.data),
};

/**
 * The message to show for a failed request.
 *
 * The rule lives in lib/errorMessage.js so it can be asserted directly rather
 * than through a duplicated copy in a test harness.
 */
export const getErrorMessage = (err) => errorMessageFor(err);
