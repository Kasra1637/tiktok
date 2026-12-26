const PREFIX = "hookforge.workspace-recovery.v1:";
const MAX_RECORDS = 12;
const MAX_TEXT_LENGTH = 48000;
const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
const tabId = globalThis.crypto?.randomUUID?.() || Math.random().toString(36).slice(2);

const PROFILE_TEXT = [
  "brand_name", "brand_description", "niche", "app_category", "platforms",
  "core_features", "primary_use_cases", "problems_solved", "must_not_show",
  "usage_moments", "proof_moment", "viewer_objections", "desired_outcomes",
  "outcome_statements", "target_audience", "ideal_customer_profile", "icp_segments",
  "differentiation", "tone_voice",
];
const DRAFT_TEXT = ["hook_line", "script", "screen_text", "cover_text"];
const TEXT_FIELDS = { profile: PROFILE_TEXT, "quick-hook": DRAFT_TEXT, "full-video": DRAFT_TEXT };

function ownerPrefix(owner) {
  return owner ? PREFIX + encodeURIComponent(owner) + ":" : "";
}

export function recoveryScope(owner, kind, recordId) {
  const prefix = ownerPrefix(owner);
  return prefix && TEXT_FIELDS[kind] && recordId
    ? prefix + kind + ":" + encodeURIComponent(recordId) + ":"
    : "";
}

export function recoveryText(kind, buffer = {}, confirmed = {}) {
  return Object.fromEntries((TEXT_FIELDS[kind] || [])
    .filter((field) => typeof buffer[field] === "string" && buffer[field] !== confirmed[field])
    .map((field) => [field, buffer[field]]));
}

function readRecords(prefix) {
  const records = [];
  for (const key of Object.keys(localStorage)) {
    if (!key.startsWith(prefix)) continue;
    try {
      const value = JSON.parse(localStorage.getItem(key));
      if (Number.isSafeInteger(value.revision) && value.revision > 0 &&
          value.writtenAt > Date.now() - MAX_AGE_MS && value.text && typeof value.text === "object") {
        records.push({ ...value, key });
        continue;
      }
    } catch {
      // A corrupt browser entry cannot replace the account's saved copy.
    }
    localStorage.removeItem(key);
  }
  return records.sort((left, right) => right.writtenAt - left.writtenAt);
}

export function latestRecovery(scope, kind, confirmed) {
  if (!scope) return null;
  try {
    for (const record of readRecords(scope)) {
      const text = recoveryText(kind, record.text, confirmed);
      if (Object.keys(text).length) return { ...record, text };
      localStorage.removeItem(record.key);
    }
  } catch {
    // Recovery is optional when storage is disabled or full.
  }
  return null;
}

export function preserveRecovery(owner, scope, revision, text) {
  if (!scope || !Number.isSafeInteger(revision) || revision < 1 || !Object.keys(text).length) return "";
  const key = scope + tabId;
  try {
    const encoded = JSON.stringify({ revision, text, writtenAt: Date.now() });
    if (encoded.length > MAX_TEXT_LENGTH) return "";
    localStorage.setItem(key, encoded);
    for (const record of readRecords(ownerPrefix(owner)).slice(MAX_RECORDS)) {
      localStorage.removeItem(record.key);
    }
    return key;
  } catch {
    return "";
  }
}

export function discardRecovery(key) {
  try {
    if (key?.startsWith(PREFIX)) localStorage.removeItem(key);
  } catch {
    // A disabled browser store has nothing available to restore.
  }
}

export function clearWorkspaceRecovery(owner) {
  const prefix = ownerPrefix(owner);
  if (!prefix) return;
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith(prefix)) localStorage.removeItem(key);
    }
  } catch {
    // Signing out still changes the lookup scope.
  }
}
