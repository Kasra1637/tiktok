import { useEffect, useRef } from "react";
import { useAuth } from "@clerk/clerk-react";
import { setAuthTokenProvider } from "../../lib/api";
import { forgetCurrentAppId } from "../../lib/currentApp";
import { forgetDraft } from "../../lib/recentDraft";
import { clearWorkspaceRecovery } from "../../lib/workspaceRecovery";
import { AccountOwner } from "./AccountOwner";

/**
 * Registers Clerk's session token source with the API client, and scopes
 * client-side identity lifetime to the signed-in user.
 *
 * Two jobs, one component, both requiring hooks inside <ClerkProvider>:
 *
 * 1. Token source. The axios request interceptor cannot call useAuth(), so it
 *    reads through the module slot this registers. Passing options through
 *    lets the 401 path force a fresh token with { skipCache: true }.
 *
 * 2. Identity remount. The subtree is keyed by userId, so signing out and in
 *    as someone else remounts the app instead of showing the previous user's
 *    state (or a stale empty list) to the new identity. Signing in as the
 *    same user keeps the same key and nothing remounts. On sign-out the
 *    remembered "current app" and the remembered draft are forgotten, so the
 *    next identity never opens on the previous user's default and the sidebar
 *    never offers a link into someone else's work — the resolver guards the
 *    default, and the draft shortcut has no such guard to lean on.
 */
export function AuthTokenBridge({ children }) {
  const { getToken, userId, isSignedIn } = useAuth();

  useEffect(() => {
    setAuthTokenProvider((opts) => getToken(opts), userId || null);
    return () => setAuthTokenProvider(null);
  }, [getToken, userId]);

  useEffect(() => {
    if (!isSignedIn) {
      forgetCurrentAppId();
      forgetDraft();
    }
  }, [isSignedIn]);

  const owner = isSignedIn ? userId || null : null;
  const previousOwner = useRef(owner);
  useEffect(() => {
    if (previousOwner.current !== owner) clearWorkspaceRecovery(previousOwner.current);
    previousOwner.current = owner;
  }, [owner]);

  return <AccountOwner.Provider value={owner}><div key={owner ?? "signed-out"}>{children}</div></AccountOwner.Provider>;
}

export default AuthTokenBridge;
