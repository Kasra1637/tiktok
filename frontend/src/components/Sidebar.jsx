import { Fragment, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { AccountButton } from "./auth/AuthControls";
import { isClerkConfigured } from "../lib/clerk";
import { useOnboarding } from "./onboarding/OnboardingProvider";
import {
  Sparkles,
  LayoutDashboard,
  Clapperboard,
  Images,
  Smartphone,
  Briefcase,
  History as HistoryIcon,
  TrendingUp,
  X,
  HelpCircle,
  CornerDownRight,
} from "lucide-react";
import { draftHref, readRecentDraft, subscribeRecentDraft } from "../lib/recentDraft";

/**
 * Sidebar navigation model.
 *
 * Ordering follows the working sequence, with one exception at the top:
 * Dashboard leads because it is the home a signed-in user lands on
 * (ADR 0208) — a routing page whose state-aware next action sends a
 * profile-less user to Profile before anything else, so Profile
 * no longer has to lead the list to protect that first step. After it the
 * working sequence stands: Profile, because everything else is made
 * from it and Create refuses to run without an approved one.
 * Create opens the chooser (Kasra's order, Dec 12 2026): two cards —
 * Quick Hook, the HookSnap flow under the name its card gives it,
 * and Full Video, the wizard at /create — so the fast way in stands
 * beside the full one at the app's front door. History
 * records those renders and exports, and Analytics reads the
 * founder's own logged results. Demo + CTA — the finishing step that
 * turns a finished hook into an export — stands in the list as
 * Add Demo (Kasra's order, Dec 18 2026, superseding ADR 0324's
 * no-link seat): it opens the standalone editor at /demo-cta, where
 * a founder starts from their own clips. Its seats inside the
 * flows are unchanged, and its routes are unchanged. The retired
 * Discover / Saved Hooks / Research Archive / Trend Research pages are gone, so
 * there is no Research group and no Insight link. Analytics is last, not an
 * Insight group.
 *
 * Every label is one word (ADR 0324): Dashboard, Profile, Create,
 * History, Assets, Analytics — Add Demo is the one exception, two
 * words by Kasra's Dec 18 2026 order, naming the action its link
 * takes. "App Profile" and "Create
 * Video" named their pages in two words while the rest of the list
 * read in one, and "Hook + CTA" — the page's name since ADR 0244 —
 * listed its parts instead of its promise: HookSnap is Kasra's name
 * for how the page feels next to Create, a short hook plus your
 * demo, done fast. The three page headers carry the same one-word
 * names, so a label and the page it opens never disagree. Body copy
 * still says App Profile where it names the thing itself; the label
 * is the short signpost, not a new term.
 *
 * HookSnap's own entry supersedes its earlier placements: the page
 * had no sidebar link at all (ADR 0248), then rode on the Create
 * entry's chevron pop-up (ADRs 0251/0259; the pop-up's Demo + CTA
 * entry was removed by ADR 0273). Standing in the list on its own,
 * it left the pop-up holding nothing, so the pop-up is gone
 * (ADR 0324) and Create is a plain link like every other entry.
 * Kasra removed the entry itself on Dec 13 2026: the page keeps
 * its route and stands behind the chooser's Quick Hook card alone.
 *
 * This was two labelled groups — "Create" and "Insight" — and both headings
 * are gone. "Insight" sat above exactly one link, so it read as a section with
 * more in it than there was; "Create" named the four links that are simply the
 * app. Removing them also removed the reason the links looked unevenly spaced:
 * the two groups were separated by different rules from the items inside them
 * (a 20px gap between groups, 4px within), so the distance between two links
 * did not match the distance between any other two. One flat list with one gap
 * is the fix, not a tweak to either number.
 *
 * `testId` values are the canonical ones the rest of the app (and the
 * onboarding tour convention) expects — they must stay on the DESKTOP
 * sidebar instance. The mobile drawer renders the same model with
 * `mobile-`-prefixed test ids so the two instances never produce duplicate
 * selectors for `document.querySelector`.
 */
const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, testId: "dashboard-nav-link", hint: "Your work at a glance" },
  { to: "/brand", label: "Profile", icon: Briefcase, testId: "brand-nav-link", hint: "Your unique facts, audience, and basics" },
  /* Create opens the chooser at /choose (Dec 12 2026), not the wizard
     itself. alsoActive keeps this entry lit inside the wizard at
     /create, which the chooser's Full Video card routes to; the draft
     shortcut below keys on this entry's testId rather than its route,
     so it survives the move. */
  { to: "/choose", label: "Create", icon: Clapperboard, testId: "create-nav-link", hint: "Quick hook or full video", alsoActive: "/create" },
  /* Add Demo (Kasra's order, Dec 18 2026): the standalone Demo + CTA
     editor at /demo-cta, where a founder starts from their own clips
     instead of a finished render. It stands directly above History,
     where the exports it saves land. */
  { to: "/demo-cta", label: "Add Demo", icon: Smartphone, testId: "demo-cta-nav-link", hint: "Your own clips, finished here" },
  { to: "/history", label: "History", icon: HistoryIcon, testId: "history-nav-link", hint: "Renders, exports, results" },
  /* Assets sits with the working pages, directly above Analytics: it holds
     the presenter photos the renders above are generated from, and the
     clips and images founders add in Demo + CTA (ADR 0274). "Assets" is
     Kasra's name for the stored files and the place they live. */
  { to: "/assets", label: "Assets", icon: Images, testId: "assets-nav-link", hint: "Your photos and clips, all here" },
  /* Results, last: it is the one page that only means something once the pages
     above it have produced something. Leading with it would open on an empty
     ledger for anyone still setting up. */
  { to: "/analytics", label: "Analytics", icon: TrendingUp, testId: "analytics-nav-link", hint: "Views, verdicts, lessons" },
];

/**
 * A route is active for its own path and for any nested path beneath it.
 */
function useIsActive() {
  const { pathname } = useLocation();
  return (to) => pathname === to || pathname.startsWith(`${to}/`);
}

function LogoMark({ size = "md" }) {
  const box = size === "sm" ? "h-8 w-8" : "h-9 w-9";
  const icon = size === "sm" ? "h-4 w-4" : "h-[18px] w-[18px]";
  return (
    <span
      className={`relative flex ${box} shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] text-white shadow-[var(--glow-indigo)]`}
    >
      <Sparkles className={icon} />
      {/* Lit top edge — reads as a physical, beveled tile. */}
      <span className="pointer-events-none absolute inset-0 rounded-xl bg-gradient-to-b from-white/25 to-transparent" />
    </span>
  );
}

/**
 * The rail's hover card (Kasra's order, Dec 23 2026): the words that
 * left the bar ride here — the label in semibold, the hint under it —
 * sliding out to the right of the rail on hover or keyboard focus.
 * It is aria-hidden because the seat itself already names the label
 * (aria-label on the link or button); the card is the sighted reader's
 * copy of the same words.
 */
function RailTip({ label, hint }) {
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute left-[calc(100%+14px)] top-1/2 z-10 block min-w-[170px] -translate-x-1 -translate-y-1/2 rounded-xl border border-[color:var(--hairline)] bg-[hsl(228_14%_11%)] px-3 py-[9px] text-left opacity-0 shadow-[var(--shadow-xl)] transition-[opacity,transform] duration-200 group-hover:translate-x-0 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:opacity-100"
    >
      <span className="block text-[13px] font-semibold leading-[1.2] text-foreground">{label}</span>
      {hint ? (
        <span className="mt-0.5 block text-[11.5px] leading-[1.25] text-muted-foreground">{hint}</span>
      ) : null}
    </span>
  );
}

/**
 * One rail seat: a 50px icon button, nothing else standing. The icon
 * is 25px (18px in the wide bar it replaces) and turns on hover —
 * rotate(-14deg) scale(1.1) on the mock's spring — where the wide
 * bar's icon only grew a step. Active keeps the standing language:
 * indigo fill, indigo icon, and the 3px indigo bar at the panel edge.
 */
function RailNavItem({ item, active, testId }) {
  const Icon = item.icon;

  return (
    <Link
      to={item.to}
      data-testid={testId}
      aria-label={item.label}
      aria-current={active ? "page" : undefined}
      className={`group relative flex h-[50px] w-[50px] items-center justify-center rounded-[14px] outline-none transition-[background-color,color,box-shadow] duration-200 ${
        active
          ? "bg-[color:var(--indigo-10)] text-foreground shadow-[inset_0_1px_0_0_rgba(129,140,248,0.2),var(--shadow-xs)]"
          : "text-muted-foreground hover:bg-[color:var(--indigo-6)] hover:text-foreground"
      }`}
    >
      {/* Active rail — a 3px indigo bar pinned to the panel edge. The
          seat is centred in the 80px rail, so its left edge stands
          15px in from the panel's. */}
      <span
        aria-hidden="true"
        className={`absolute -left-[15px] top-1/2 -translate-y-1/2 rounded-r-full bg-[color:var(--brand-indigo)] transition-all duration-200 ${
          active ? "h-[22px] w-[3px] opacity-100 shadow-[0_0_10px_var(--brand-indigo)]" : "h-2 w-[3px] opacity-0"
        }`}
      />
      <Icon
        aria-hidden="true"
        className={`h-[25px] w-[25px] shrink-0 transition-[color,transform] duration-[350ms] ease-[cubic-bezier(.34,1.56,.64,1)] group-hover:-rotate-[14deg] group-hover:scale-110 ${
          active ? "text-[color:var(--brand-indigo)]" : "text-muted-foreground group-hover:text-foreground"
        }`}
      />
      <RailTip label={item.label} hint={item.hint} />
    </Link>
  );
}

function RailNavList() {
  const isActive = useIsActive();

  return (
    /* One list, one gap — the rhythm rule from the wide bar carries
       over, at the rail's roomier 8px step. No draft shortcut here:
       the rail is icons only, and the line's words live in the
       mobile drawer (see DraftShortcut). */
    <nav className="flex flex-col items-center gap-2" aria-label="Main">
      {NAV_ITEMS.map((item) => (
        <RailNavItem
          key={item.to}
          item={item}
          active={isActive(item.to) || (item.alsoActive ? isActive(item.alsoActive) : false)}
          testId={item.testId}
        />
      ))}
    </nav>
  );
}

/**
 * The wide nav row — the mobile drawer's seat, and the only wide seat
 * left since the desktop bar became the rail (Dec 23 2026). Label and
 * hint stand in full beside the 18px icon, exactly as they did in the
 * wide desktop bar.
 */
function NavItem({ item, active, onNavigate, testId }) {
  const Icon = item.icon;

  return (
    <Link
      to={item.to}
      onClick={onNavigate}
      data-testid={testId}
      aria-current={active ? "page" : undefined}
      className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 outline-none transition-[background-color,color,box-shadow] duration-200 ${
        active
          ? "bg-[color:var(--indigo-10)] text-foreground shadow-[inset_0_1px_0_0_rgba(129,140,248,0.2),var(--shadow-xs)]"
          : "text-muted-foreground hover:bg-[color:var(--indigo-6)] hover:text-foreground"
      }`}
    >
      {/* Active rail — a 3px indigo bar pinned to the panel edge. */}
      <span
        aria-hidden="true"
        className={`absolute -left-3 top-1/2 -translate-y-1/2 rounded-r-full bg-[color:var(--brand-indigo)] transition-all duration-200 ${
          active ? "h-5 w-[3px] opacity-100 shadow-[0_0_10px_var(--brand-indigo)]" : "h-2 w-[3px] opacity-0"
        }`}
      />
      <Icon
        className={`h-[18px] w-[18px] shrink-0 transition-[color,transform] duration-200 group-hover:scale-105 ${
          active ? "text-[color:var(--brand-indigo)]" : "text-muted-foreground group-hover:text-foreground"
        }`}
      />
      <span className="flex min-w-0 flex-col">
        <span className={`text-sm leading-tight ${active ? "font-semibold" : "font-normal"}`}>
          {item.label}
        </span>
        {/* Full --muted-foreground, no opacity modifier: at 12px the /70
            variant fell below the WCAG AA 4.5:1 threshold on this bg.
            Label and hint wrap in full (Kasra's order, Dec 16 2026):
            the Profile hint was cut mid-word ("Your unique facts,
            audience, an…"), so neither line truncates. */}
        <span className="text-xs leading-tight text-muted-foreground">{item.hint}</span>
      </span>
    </Link>
  );
}

/**
 * The Create entry is a plain nav link (ADR 0324). It once carried
 * a chevron pop-up holding the other ways to make a video (ADRs
 * 0251/0259); its last remaining way, the page now named HookSnap,
 * got its own entry in that move, so the pop-up held nothing and
 * was removed whole — component, toggle and menu alike. That
 * entry is itself gone now (Kasra's order, Dec 13 2026).
 *
 * Since Dec 12 2026 (Kasra's order) the link opens the Create
 * chooser at /choose instead of the wizard: a founder arriving to
 * make a video first sees both ways in — Quick Hook and Full
 * Video — and picks one. The link's label, icon and canonical
 * testid are unchanged, and the wizard keeps /create, so nothing
 * that deep-links the wizard moves.
 */

/**
 * The one line in the frame that remembers work.
 *
 * A nav item is a destination; this is a place the founder already is. It
 * sits directly under Create because that is where a draft lives, names
 * the app so the line is recognizable, and renders nothing when there is
 * nothing to continue — an empty wizard is not a draft. The desktop rail
 * is icons only and has no room for the line's words, so it never renders
 * there; it lives in the mobile drawer, where the words fit.
 *
 * The geometry copies a nav row on purpose: same 18px glyph box, same gaps, so
 * the text lines up with the labels above it without a magic indent.
 */
function DraftShortcut({ testIdPrefix }) {
  const [draft, setDraft] = useState(() => readRecentDraft());
  useEffect(() => subscribeRecentDraft(setDraft), []);
  const href = draftHref(draft);
  if (!href) return null;
  return (
    <Link
      to={href}
      data-testid={`${testIdPrefix}continue-draft`}
      title={draft.appName ? `Continue your draft for ${draft.appName}` : "Continue your draft"}
      className="flex items-center gap-3 rounded-lg px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-[color:var(--indigo-8)] hover:text-foreground"
    >
      <CornerDownRight aria-hidden="true" className="h-[18px] w-[18px] shrink-0 opacity-60" />
      <span className="min-w-0 truncate">
        Continue draft{draft.appName ? ` · ${draft.appName}` : ""}
      </span>
    </Link>
  );
}

function NavList({ onNavigate, testIdPrefix = "" }) {
  const isActive = useIsActive();

  return (
    /* One list, one gap, so every link sits the same distance from its
       neighbours. `gap-1.5` rather than the 4px the old within-group spacing
       used: with the headings gone there is nothing marking a break, so the
       rhythm has to come from the spacing itself. */
    <nav className="flex flex-col gap-1.5 px-4" aria-label="Main">
      {NAV_ITEMS.map((item) => (
        <Fragment key={item.to}>
          <NavItem
            item={item}
            active={isActive(item.to) || (item.alsoActive ? isActive(item.alsoActive) : false)}
            onNavigate={onNavigate}
            testId={`${testIdPrefix}${item.testId}`}
          />
          {item.testId === "create-nav-link" ? (
            <DraftShortcut testIdPrefix={testIdPrefix} />
          ) : null}
        </Fragment>
      ))}
    </nav>
  );
}

/**
 * The rail's foot: the account avatar alone and the tour replay as an
 * icon button, each with its hover card. The wide account card and
 * the wide "Show me around" pill left the desktop bar with the rest
 * of the words (Dec 23 2026); both still stand in the drawer below.
 */
function RailFooter() {
  const { hasTourForPage, replayCurrentPageTour } = useOnboarding();

  return (
    <div className="mt-auto flex flex-col items-center gap-2 pb-4">
      {isClerkConfigured && (
        <div className="group relative flex h-[50px] w-[50px] items-center justify-center rounded-[14px] transition-colors hover:bg-[color:var(--indigo-6)]">
          <AccountButton
            appearance={{ elements: { avatarBox: "h-8 w-8 rounded-lg" } }}
          />
          <RailTip label="Your Account" hint="Manage profile" />
        </div>
      )}
      {hasTourForPage && (
        <button
          type="button"
          onClick={replayCurrentPageTour}
          aria-label="Show me around"
          className="group relative flex h-[50px] w-[50px] items-center justify-center rounded-[14px] text-muted-foreground transition-colors hover:bg-[color:var(--indigo-6)] hover:text-foreground"
        >
          <HelpCircle
            aria-hidden="true"
            className="h-[25px] w-[25px] transition-[color,transform] duration-[350ms] ease-[cubic-bezier(.34,1.56,.64,1)] group-hover:-rotate-[14deg] group-hover:scale-110"
          />
          <RailTip label="Show me around" hint="Replay the tour for this page" />
        </button>
      )}
    </div>
  );
}

function SidebarFooter() {
  const { hasTourForPage, replayCurrentPageTour } = useOnboarding();

  return (
    <div className="mt-auto px-4 pb-4 space-y-3">
      {/* User avatar + sign-out. Hidden entirely in no-auth mode, where there
          is no account to manage. */}
      {isClerkConfigured && (
        <div className="flex items-center gap-3 rounded-xl border border-[color:var(--hairline)] bg-secondary/30 px-3 py-2.5">
          <AccountButton
            appearance={{ elements: { avatarBox: "h-8 w-8 rounded-lg" } }}
          />
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold leading-tight">Your Account</p>
            <p className="text-xs text-muted-foreground">Manage profile</p>
          </div>
        </div>
      )}

      {/* Tour replay button — matches the floating help button's style */}
      {hasTourForPage && (
        <button
          type="button"
          onClick={replayCurrentPageTour}
          className="pill-studio flex w-full items-center gap-2 rounded-full border border-[color:var(--hairline)] bg-secondary/30 px-3.5 py-2.5 text-xs font-semibold text-muted-foreground hover:border-[color:var(--indigo-35)] hover:text-[color:var(--brand-indigo)]"
        >
          <HelpCircle className="h-3.5 w-3.5" />
          <span>Show me around</span>
        </button>
      )}
    </div>
  );
}

/**
 * Fixed left navigation rail (desktop / large tablet).
 *
 * Replaces the former sticky top navbar. Since Dec 23 2026 (Kasra's
 * order, from his approved mock) the desktop bar is this icon rail
 * for good: the collapse/expand function is removed whole — buttons,
 * AppShell state and the saved preference — and the width is the one
 * rail width, published to `--app-sidebar-w` by AppShell so other
 * fixed-position chrome can avoid overlapping it. The brand wordmark
 * leaves the bar; the logo tile stands alone at the top.
 *
 * The rail carries no scroll container of its own: its seats are a
 * fixed, compact set, and a clipped overflow box would cut the hover
 * cards off at the rail's edge.
 */
export function Sidebar() {
  return (
    <aside
      className="fixed inset-y-0 left-0 z-30 hidden flex-col items-center border-r border-[color:var(--hairline)] bg-[hsl(228_14%_8%_/_0.86)] backdrop-blur-xl lg:flex"
      style={{ width: "var(--sidebar-w)" }}
      data-testid="app-sidebar"
    >
      {/* Vertical brand sheen down the panel's inner edge. */}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 w-px bg-gradient-to-b from-[color:var(--indigo-35)] via-transparent to-transparent"
      />

      {/* Brand — the tile alone; its title carries the name. */}
      <div className="flex h-[60px] shrink-0 items-center justify-center px-3">
        <Link
          to="/"
          className="flex items-center outline-none"
          data-testid="logo-home-link"
          title="HookForge — go to home page"
        >
          <LogoMark />
        </Link>
      </div>

      <div aria-hidden="true" className="divider-fade-line mb-4 w-11 shrink-0" />

      <div className="flex-1">
        <RailNavList />
      </div>

      <RailFooter />
    </aside>
  );
}

/**
 * Off-canvas version of the same panel for small screens, opened from the
 * top bar's menu button. Uses `mobile-`-prefixed test ids so it never
 * shadows the desktop sidebar's canonical selectors.
 */
export function MobileSidebar({ open, onClose }) {
  // Focus moves into the drawer while it is open and returns to the menu
  // button on close. `inert` keeps the off-canvas panel out of the tab order
  // and the accessibility tree while closed — it stays mounted for the
  // slide transition, so without this keyboard users could tab into it.
  const closeRef = useRef(null);
  const prevFocusRef = useRef(null);
  useEffect(() => {
    if (!open) return;
    prevFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus?.({ preventScroll: true });
    return () => {
      prevFocusRef.current?.focus?.({ preventScroll: true });
      prevFocusRef.current = null;
    };
  }, [open]);
  return (
    /* z-45 deliberately sits above the tour's floating help button (z-40) so
       the drawer isn't punctured by it, while staying below Radix dialogs
       (z-50) and the onboarding tour overlay (z-100/101). */
    <div
      className={`fixed inset-0 z-[45] lg:hidden ${open ? "" : "pointer-events-none"}`}
      aria-hidden={!open}
      inert={!open}
      data-testid="mobile-sidebar"
    >
      <div
        onClick={onClose}
        className={`absolute inset-0 bg-black/60 backdrop-blur-sm transition-opacity duration-200 ${
          open ? "opacity-100" : "opacity-0"
        }`}
        data-testid="mobile-sidebar-backdrop"
      />
      <div
        className={`absolute inset-y-0 left-0 flex w-[272px] max-w-[82vw] flex-col border-r border-[color:var(--hairline)] bg-[hsl(228_14%_8%)] shadow-[var(--shadow-xl)] transition-transform duration-300 ease-out-expo ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
        role="dialog"
        aria-modal="true"
        aria-label="Navigation"
      >
        <div className="flex h-[60px] shrink-0 items-center gap-2.5 px-5">
          <Link
            to="/"
            onClick={onClose}
            className="flex min-w-0 items-center gap-2.5"
            data-testid="mobile-logo-home-link"
          >
            <LogoMark />
            <span className="font-display truncate text-sm font-semibold tracking-tight">HookForge</span>
          </Link>
          <button
            type="button"
            ref={closeRef}
            onClick={onClose}
            aria-label="Close navigation"
            data-testid="mobile-sidebar-close-button"
            className="ml-auto flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-[color:var(--indigo-8)] hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mb-4 divider-fade-line" />

        <div className="flex-1 overflow-y-auto">
          <NavList onNavigate={onClose} testIdPrefix="mobile-" />
        </div>

        <SidebarFooter />
      </div>
    </div>
  );
}

export default Sidebar;
