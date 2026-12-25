import {
  Briefcase,
  LayoutTemplate,
  FileText,
  Clapperboard,
  Film,
  Video,
} from "lucide-react";
import { EyebrowPill, MarketingHeader, MarketingFooter, FinalCta, MARKETING_NAV_LINKS } from "../components/Marketing";
import { MOCKUPS } from "./FeaturesMockups";

/**
 * Public Features showcase. Renders outside AppShell like Landing, so it
 * carries its own header and footer. Six curated highlights from Landing's
 * FEATURES list, each row alternating copy and a code-built mockup — no
 * real screenshots, no pixels to keep fresh. Copy reuses the landing
 * descriptions so the page never promises what the product cannot keep.
 */

const ROWS = [
  {
    id: "profile",
    icon: Briefcase,
    eyebrow: "App profile",
    title: "Start with your product's facts",
    body: "Research your website or store listings — or paste your page's words when you have no site yet — then correct and approve the draft. Reuse that profile across your videos, so no video ever starts from zero.",
  },
  {
    id: "templates",
    icon: LayoutTemplate,
    eyebrow: "Templates",
    title: "Find an opening that fits",
    body: "Compare openings matched to your goal by fit score, with the reasons and the watch-outs shown. Choose one, then add a clear presenter photo for the made clip.",
  },
  {
    id: "script",
    icon: FileText,
    eyebrow: "Script",
    title: "Make the script your own",
    body: "Review the free script plan, edit and save the hook, story, and scene directions, then check the craft grade. Nothing is made until the words are yours.",
  },
  {
    id: "render",
    icon: Clapperboard,
    eyebrow: "Hook + Story",
    title: "Start with a photo, not a shoot",
    body: "The final step uses your approved plan and presenter photo to make one opening clip. It never includes your filmed demo, closing message, or on-screen words — those stay yours to add. Behind the presenter, choose a real place, or your own demo playing.",
  },
  {
    id: "demo",
    icon: Film,
    eyebrow: "Demo + CTA",
    title: "Give your footage a polished frame",
    body: "Bring a base clip, add a second clip after it or lay a recording in a phone over it, then adjust looks, words, and framing — nine ways for words to arrive on screen. Download one finished TikTok video.",
  },
  {
    id: "outcomes",
    icon: Video,
    eyebrow: "Outcomes",
    title: "Keep your next idea within reach",
    body: "Revisit clips in History, add posted links, views, and your votes, then compare them in Analytics before reusing a draft. You log the numbers by hand, and views measure reach, not sales.",
  },
];

export default function Features() {
  return (
    <div className="relative min-h-screen hero-wash">
      <div className="noise-overlay" />

      {/* The header list is the homepage's own (Kasra's order,
          Dec 23 2026: the top links do not switch). The section
          anchors name homepage sections, so from here each href
          carries its "/" — the same words land on the sections
          they name. ROWS below is this page's own section data
          and no longer feeds the header. */}
      <MarketingHeader
        navLabel="Features page"
        links={MARKETING_NAV_LINKS.map((l) => (l.href ? { ...l, href: `/${l.href}` } : l))}
      />

      {/* ---------- Intro ---------- */}
      <section className="relative z-10 mx-auto max-w-[1300px] px-5 pb-8 pt-20 text-center sm:pt-24" data-testid="features-intro">
        <EyebrowPill className="mb-3">Features</EyebrowPill>
        <h1 className="font-display mx-auto max-w-2xl text-4xl font-semibold tracking-tight sm:text-5xl">
          Everything between the idea and the clip.
        </h1>
        <p className="mx-auto mt-4 max-w-xl text-base leading-relaxed text-muted-foreground">
          Six highlights, each with what it does and what it looks like. Review
          the message before you turn it into video.
        </p>
      </section>

      {/* ---------- Alternating rows ----------
          Boundary rhythm matches the row rhythm: the intro carries pb-8
          below its copy and the closing CTA starts unpadded, so this block
          brings pt-8 above the first row and pb-16 below the last — 4rem of
          air on every boundary, the same space-y-16 the rows keep. */}
      <main className="relative z-10 mx-auto max-w-[1300px] space-y-16 px-5 pb-16 pt-8" data-testid="features-page">
        {ROWS.map((row, i) => {
          const Mockup = MOCKUPS[row.id];
          const flip = i % 2 === 1;
          return (
            <section
              key={row.id}
              id={`feature-${row.id}`}
              data-testid={`features-row-${row.id}`}
              className="grid scroll-mt-24 items-start gap-8 lg:grid-cols-[2fr_3fr] lg:gap-14"
            >
              <div className={flip ? "lg:order-2" : ""}>
                <span className="eyebrow eyebrow-accent">{row.eyebrow}</span>
                <h2 className="font-display mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">{row.title}</h2>
                <p className="mt-3 text-base leading-relaxed text-muted-foreground">{row.body}</p>
              </div>
              {/* The preview stands container-free on the page at the
                  page's one scale and height (index.css,
                  .features-preview-*), flush to the edge nearest the
                  text: left on a plain row, right on a flipped row,
                  where the element column sits left of the copy. */}
              <div className={flip ? "lg:order-1" : ""}>
                <div
                  data-testid={`features-preview-${row.id}`}
                  className={`features-preview-frame ${flip ? "justify-start lg:justify-end" : "justify-start"}`}
                >
                  <div className="features-preview-scale">
                    <Mockup />
                  </div>
                </div>
              </div>
            </section>
          );
        })}
      </main>

      <FinalCta testId="features-final-cta" />

      <MarketingFooter
        tagline={false}
        productLinks={[
          { to: "/", label: "Home" },
          { to: "/features", label: "Features" },
          { to: "/create", label: "Create Video" },
          { to: "/demo-cta", label: "Demo + CTA" },
        ]}
      />
    </div>
  );
}
