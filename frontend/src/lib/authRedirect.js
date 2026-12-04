/**
 * Where sign-in should send the founder afterwards (ADR 0392).
 *
 * A signed-out visitor who opens a deep link — a History card, a shared
 * `/history?q=…#generation-…` URL — must land back on it after signing in, and
 * the value that carries it must never be able to point off this origin.
 * Pure functions, so both rules are unit-tested without a router or Clerk.
 */

export const DEFAULT_AUTH_REDIRECT = "/dashboard";

/** The sign-in path that remembers a location, query and anchor included. */
export function signInPathFor(location) {
  const path = `${location?.pathname || "/"}${location?.search || ""}${location?.hash || ""}`;
  return `/sign-in?redirect=${encodeURIComponent(path)}`;
}

/**
 * The path a `redirect` parameter may send someone to: this origin only.
 *
 * Rejected: anything that is not a path, an absolute URL, a protocol-relative
 * host, a backslash the browser would read as one, control characters, and the
 * sign-in and sign-up pages themselves (which would loop).
 */
export function safeRedirectTarget(value) {
  if (typeof value !== "string" || !value) return DEFAULT_AUTH_REDIRECT;
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return DEFAULT_AUTH_REDIRECT;
  }
  // eslint-disable-next-line no-control-regex -- control characters are the point
  if (/[\u0000-\u001f\u007f]/.test(value)) return DEFAULT_AUTH_REDIRECT;
  if (/^\/(sign-in|sign-up)(\/|$|\?)/.test(value)) return DEFAULT_AUTH_REDIRECT;
  return value;
}
