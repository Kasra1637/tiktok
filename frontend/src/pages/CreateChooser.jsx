import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Clapperboard, Play, Zap } from "lucide-react";
import PageFrame from "../components/PageFrame";
import PageHeader from "../components/PageHeader";
import { IconTile } from "../components/IconTile";
import { Button } from "../components/ui/button";
import { api } from "../lib/api";
import { activeAppFrom } from "../lib/currentApp";

/**
 * The Create chooser (Kasra's order, Dec 12 2026, approved from a mock).
 *
 * The sidebar's Create entry used to land straight on the full video
 * wizard, so the fast way to make a video — HookSnap — only ever stood
 * behind its own sidebar link, and a founder opening Create never saw
 * that there were two ways in. Create now opens here first: one page,
 * two equal cards side by side, each carrying its own short account of
 * what its flow does, and a button into that flow.
 *
 * The left card is the HookSnap flow under the name this page gives
 * it — Quick Hook. The rename lived on this card alone at first; the
 * page it opens now carries the card's name as its own title too
 * (Kasra's order, Dec 13 2026) — its route (/hook-cta) and its
 * behaviour are unchanged, and the wizard's page is titled Full
 * Video the same way. The
 * right card is the full video flow exactly as it stands today at
 * /create — the wizard keeps its route, so every existing deep link
 * (the Dashboard's cards and checklist, History's reopen, Analytics'
 * profile links, the /templates redirect) lands where it always did.
 * Only the sidebar's Create entry changed its target, to this page.
 *
 * Everything visual is the app's standing unified design system, the
 * same elements the other pages use: PageFrame's column and
 * PageHeader's masthead, the .surface panel for both cards, IconTile
 * for the card glyphs, the checklist's filled check chip for the
 * bullets, and the shared Button — the accent pill for the primary
 * way in, the one secondary pill (ADR 0336 retired the outline
 * variant; the secondary pill is the app's outlined face) for the
 * other. The page paints no background of its own: it renders inside
 * AppShell, whose .hero-wash is the page background every in-app
 * page stands on, so this page's background is the other pages'
 * background by construction, not by a copied value.
 */
const CHOICES = [
  {
    testId: "create-chooser-quick-hook",
    icon: Zap,
    title: "Quick Hook",
    subline: "One idea in, a short hook video out.",
    bullets: [
      "Hook and script written for you",
      "AI presenter, demo and cover included",
      "Ready in minutes, made for TikTok",
    ],
    cta: "Start a quick hook",
    ctaTestId: "create-chooser-quick-hook-start",
    to: "/hook-cta",
    variant: "accent",
  },
  {
    testId: "create-chooser-full-video",
    icon: Play,
    title: "Full Video",
    subline: "Build a longer video, scene by scene.",
    bullets: [
      "Full script and scenes, planned by you",
      "Your own footage and voice options",
      "Made for longer, deeper videos",
    ],
    cta: "Start a full video",
    ctaTestId: "create-chooser-full-video-start",
    to: "/create",
    variant: "secondary",
  },
];

function ChoiceCard({ choice, index }) {
  return (
    <section
      className="surface card-enter flex flex-col"
      style={{ animationDelay: `${index * 60}ms` }}
      data-testid={choice.testId}
    >
      <div className="flex items-center gap-3">
        <IconTile icon={choice.icon} size="page" />
        <h2 className="font-display text-base font-semibold tracking-tight">{choice.title}</h2>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{choice.subline}</p>
      <ul className="mt-5 space-y-3">
        {choice.bullets.map((line) => (
          <li key={line} className="flex items-center gap-3 text-sm">
            <span
              aria-hidden="true"
              className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[color:var(--brand-indigo)] text-white"
            >
              <Check className="h-3 w-3" />
            </span>
            {line}
          </li>
        ))}
      </ul>
      <div className="mt-auto pt-6">
        <Button variant={choice.variant} asChild className="w-full">
          <Link to={choice.to} data-testid={choice.ctaTestId}>
            {choice.cta}
          </Link>
        </Button>
      </div>
    </section>
  );
}

export default function CreateChooser() {
  const [profile, setProfile] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    api.getAppProfiles(controller.signal).then((data) => {
      if (!controller.signal.aborted) setProfile(activeAppFrom(data.profiles || []));
    }).catch(() => {
      // The creation routes can still resolve the profile and show a retry.
    });
    return () => controller.abort();
  }, []);
  return (
    <PageFrame className="space-y-7">
      <PageHeader
        icon={Clapperboard}
        title="Create"
        description="Choose how you want to make your video."
        data-testid="create-chooser-header"
      />
      {profile && (
        <p className="text-sm text-muted-foreground" data-testid="chooser-active-profile">
          Working app:{" "}
          <Link className="font-semibold underline" to={`/app-profiles/${profile.id}`}>
            {profile.brand_name || "Untitled app"}
          </Link>
          {" · "}{profile.status === "approved" ? "Approved" : "Approval needed"}
        </p>
      )}
      {/* One row of two equal cards from the first breakpoint that can
          hold them; the grid stretches both to the row's height and each
          card's button rides its bottom (mt-auto above), so the two
          cards read as one pair at any content length. */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2" data-testid="create-chooser-cards">
        {CHOICES.map((choice, index) => (
          <ChoiceCard key={choice.testId} choice={choice} index={index} />
        ))}
      </div>
    </PageFrame>
  );
}
