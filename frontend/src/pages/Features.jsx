import { useEffect } from "react";
import {
  Briefcase,
  ChartNoAxesColumnIncreasing,
  Clapperboard,
  FileText,
  LayoutTemplate,
  Smartphone,
} from "lucide-react";
import { EyebrowPill, MarketingHeader, MarketingFooter, FinalCta, MARKETING_NAV_LINKS } from "../components/Marketing";
import FeaturePreview from "./FeaturePreview";

const ROWS = [
  {
    id: "profile",
    icon: Briefcase,
    label: "App Profile",
    title: "Start with your product's facts",
    body: "Research your website or store listings — or paste your page's words when you have no site yet — then correct and approve the draft. Reuse that profile across your videos, so no video ever starts from zero.",
  },
  {
    id: "templates",
    icon: LayoutTemplate,
    label: "Templates",
    title: "Find an opening that fits",
    body: "Compare openings matched to your goal by fit score, with the reasons and the watch-outs shown. Choose one, then add a clear presenter photo for the made clip.",
  },
  {
    id: "script",
    icon: FileText,
    label: "Script",
    title: "Make the script your own",
    body: "Review the free script plan, edit and save the hook, story, and scene directions, then check the craft grade. Nothing is made until the words are yours.",
  },
  {
    id: "render",
    icon: Clapperboard,
    label: "Hook + Story",
    title: "Start with a photo, not a shoot",
    body: "The final step uses your approved plan and presenter photo to make one opening clip. It never includes your filmed demo, closing message, or on-screen words — those stay yours to add. Behind the presenter, choose a real place, or your own demo playing.",
  },
  {
    id: "demo",
    icon: Smartphone,
    label: "Demo + CTA",
    title: "Give your footage a polished frame",
    body: "Bring a base clip, add a second clip after it or lay a recording in a phone over it, then adjust looks, words, and framing — nine ways for words to arrive on screen. Download one finished TikTok video.",
  },
  {
    id: "outcomes",
    icon: ChartNoAxesColumnIncreasing,
    label: "Outcomes",
    title: "Keep your next idea within reach",
    body: "Revisit clips in History, add posted links, views, and your votes, then compare them in Analytics before reusing a draft. You log the numbers by hand, and views measure reach, not sales.",
  },
];

const HOME_NAV_LINKS = MARKETING_NAV_LINKS.map((link) => (
  link.href ? { ...link, href: "/" + link.href } : link
));

export default function Features() {
  // Navigation from the landing footer can arrive with a nonzero scroll
  // position. A direct feature link should instead start at its section.
  useEffect(() => {
    const target = document.getElementById(window.location.hash.slice(1));
    if (target) {
      target.scrollIntoView();
    } else if (window.scrollY) {
      window.scrollTo(0, 0);
    }
  }, []);

  return (
    <div className="features-page relative min-h-screen hero-wash">
      <div className="noise-overlay" />
      <MarketingHeader navLabel="Features page" links={HOME_NAV_LINKS} />

      <main className="relative z-10" data-testid="features-page">
        <section className="features-intro" data-testid="features-intro">
          <EyebrowPill className="mb-3">Features</EyebrowPill>
          <h1 className="font-display text-hero font-semibold leading-[1.12] tracking-tight sm:text-hero-wide sm:leading-[1.05]">
            <span className="text-gradient-headline">Everything between the idea and the clip.</span>
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            Six highlights, each with what it does and what it looks like. Review
            the message before you turn it into video.
          </p>
        </section>

        <div className="features-content">
          <nav className="features-jump-links" aria-label="Jump to a feature">
            {ROWS.map(({ id, icon: Icon, label }) => (
              <a
                key={id}
                href={"#feature-" + id}
                className="rounded-lg text-sm font-normal text-muted-foreground transition-colors hover:bg-[color:var(--indigo-6)] hover:text-foreground"
              >
                <Icon aria-hidden="true" />
                {label}
              </a>
            ))}
          </nav>

          {ROWS.map(({ id, icon: Icon, label, title, body }) => (
            <section
              key={id}
              id={"feature-" + id}
              data-testid={"features-row-" + id}
              className="features-row"
              aria-labelledby={"feature-title-" + id}
              tabIndex={-1}
            >
              <div className="features-copy">
                <span className="eyebrow eyebrow-accent features-label">
                  <Icon aria-hidden="true" />
                  {label}
                </span>
                <h2 id={"feature-title-" + id} className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">
                  {title}
                </h2>
                <p className="text-base leading-relaxed text-muted-foreground">{body}</p>
              </div>
              <FeaturePreview id={id} />
            </section>
          ))}
        </div>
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
