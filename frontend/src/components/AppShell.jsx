import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { HelpCircle, Menu, Sparkles } from "lucide-react";
import Sidebar, { MobileSidebar } from "./Sidebar";
import { BackToTopButton } from "./BackToTopButton";
import { ListenDock } from "./ListenDock";
import { SaveSavedIndicator } from "./SaveSavedIndicator";
import { useOnboarding } from "./onboarding/OnboardingProvider";

/* The one sidebar width (Kasra's order, Dec 23 2026): the desktop
   sidebar is a permanent icon rail, so there is no wide width and no
   collapse preference anymore — this single value is what every
   offset below publishes. */
const SIDEBAR_W = 80;

export function AppShell({ children }) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const location = useLocation();

  // Publish the sidebar width on :root so fixed-position chrome rendered
  // OUTSIDE this subtree can offset itself and not sit underneath the panel.
  // Reset to 0 on unmount so the Landing/legal pages — which have no sidebar —
  // get the full viewport back.
  useEffect(() => {
    document.documentElement.style.setProperty("--app-sidebar-w", `${SIDEBAR_W}px`);
    return () => {
      document.documentElement.style.setProperty("--app-sidebar-w", "0px");
    };
  }, []);

  // Close the mobile drawer on navigation so it never covers the page the
  // user just asked for.
  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  // Tour replay for phone founders: the sidebar's "Show me around" lives
  // in the drawer on small screens, so without this the replay is
  // undiscoverable until the drawer is opened. Same gate as the sidebar.
  const { hasTourForPage, replayCurrentPageTour } = useOnboarding();

  // Escape closes the drawer. Registered only while it's open so the tour
  // overlay's own Escape handler stays unaffected the rest of the time.
  useEffect(() => {
    if (!mobileNavOpen) return;
    const onKey = (e) => {
      if (e.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileNavOpen]);

  return (
    <div
      className="relative min-h-screen hero-wash"
      style={{ "--sb-w": `${SIDEBAR_W}px` }}
    >
      {/* Skip link: without it keyboard users tab through the whole sidebar on every page before reaching the content. Visible only on focus. */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-[color:var(--brand-indigo)] focus:px-4 focus:py-2 focus:text-sm focus:text-white"
      >
        Skip to content
      </a>
      <Sidebar />
      <MobileSidebar open={mobileNavOpen} onClose={() => setMobileNavOpen(false)} />
      {/* The one saved indicator (Kasra's order, Nov 27 2026): a
          single green check in the top chrome, app-wide — the
          pages' autosaves signal their completions to it, and no
          page shows save words of its own anymore. */}
      <SaveSavedIndicator />

      <div
        className="flex min-h-screen flex-col transition-[padding] duration-300 ease-out-expo lg:pl-[var(--sb-w)]"
      >
        {/* Mobile-only top strip: hamburger + wordmark. Hidden on desktop
            where the full sidebar is always visible. */}
        <div className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-[color:var(--hairline)] bg-[hsl(228_14%_7%_/_0.78)] px-4 backdrop-blur-xl lg:hidden">
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Open navigation"
            data-testid="mobile-nav-toggle"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[color:var(--hairline)] text-muted-foreground transition-colors hover:text-foreground"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="flex items-center gap-2">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] text-white">
              <Sparkles className="h-3.5 w-3.5" />
            </span>
            <span className="font-display text-sm font-semibold tracking-tight">HookForge</span>
          </span>
          {hasTourForPage && (
            <button
              type="button"
              onClick={replayCurrentPageTour}
              aria-label="Show me around"
              title="Show me around"
              data-testid="mobile-tour-replay"
              className="ml-auto flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[color:var(--hairline)] text-muted-foreground transition-colors hover:text-foreground"
            >
              <HelpCircle className="h-4 w-4" />
            </button>
          )}
        </div>

        <main id="main-content" tabIndex={-1} className="relative z-10 mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 outline-none md:px-6 md:py-8 lg:px-8">
          {children}
        </main>
        <ListenDock />
        {/* The one back-to-top button (Kasra's order, Dec 24 2026):
            seated in the frame so every app page carries it. It is
            fixed at the bottom right, clear of the centred dock. */}
        <BackToTopButton />
      </div>

    </div>
  );
}

export default AppShell;
