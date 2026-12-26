import { useEffect } from "react";
import { Link } from "react-router-dom";
import {
  AuthedOnly,
  UnauthedOnly,
  SignInTrigger,
  SignUpTrigger,
  AccountButton,
} from "../components/auth/AuthControls";
import {
  Sparkles, Clapperboard, Film, Target,
  FileText, X, Check, Briefcase, ShieldCheck, Video,
  Play, Link2,
} from "lucide-react";
import { Button } from "../components/ui/button";
import { EyebrowPill, MarketingHeader, MarketingFooter, FinalCta, MARKETING_NAV_LINKS } from "../components/Marketing";
import { PhoneMockup } from "../components/PhoneMockup";

const FEATURES = [
  {
    icon: Briefcase,
    title: "Facts you approve",
    description:
      "Drop your page link in once — or paste your page's words if you have no site yet — or type the facts in by hand. The studio pulls the real facts, so every video stays true to your product. Your presenter photos and footage are kept under the profile and reused across your videos.",
  },
  {
    icon: Target,
    title: "One clear outcome",
    description:
      "One buyer, one goal, one clip. Nothing generic, nothing people scroll past — each second is shaped to hold a real viewer's attention.",
  },
  {
    icon: FileText,
    title: "Your voice, one script",
    description:
      "Your hook and script arrive written in your voice, checked for craft before anything is made. Weak lines are flagged — and the grade never blocks you. The opening starts as a plain statement on its own — no shape to pick.",
  },
  {
    icon: Clapperboard,
    title: "Never filmed",
    description:
      "Your photo and script become a finished presenter video in minutes. No camera, no studio, no reshoots — change a line, make it again. Add a short recording of your own voice, and the standard style can speak guided by it.",
  },
  {
    icon: Film,
    title: "Demo, finished",
    description:
      "Your screen recording lands in a clean phone frame — smooth zoom, captions, nine ways for your words to arrive on screen, and a closing message you write. Download one finished video.",
  },
  {
    icon: Video,
    title: "Results that teach",
    description:
      "Post, then log the views, watch time, saves, and shares by hand. Three clips in, the patterns show what holds people and steer your next ones. They measure reach — never sales.",
  },
];

/**
 * Custom step illustrations: one small line scene per step, all sharing
 * the same 200x150 canvas, stroke weight, and indigo tokens. Every scene
 * is built on the step-3 chassis Kasra picked out — three stacked square
 * cards (faint, mid, front) forming one piece — and only the glyph on the
 * front card changes: 1) an app tile and its approved check; 2) a target
 * and the one viewer; 3) a play mark and its fit bar; 4) script lines
 * becoming a render; 5) a phone playing your real demo.
 */
const STEP_ART = {
  "1": (
    <svg viewBox="0 0 200 150" fill="none" stroke="var(--brand-indigo)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="34" y="30" width="108" height="68" rx="10" opacity="0.35" />
      <rect x="50" y="42" width="108" height="68" rx="10" opacity="0.6" />
      <rect x="66" y="54" width="108" height="68" rx="10" fill="var(--indigo-10)" />
      <rect x="82" y="72" width="30" height="30" rx="8" fill="var(--indigo-25)" fillOpacity="0.35" />
      <line x1="124" y1="82" x2="160" y2="82" opacity="0.55" />
      <line x1="124" y1="98" x2="146" y2="98" opacity="0.55" />
      <circle cx="158" cy="112" r="12" fill="var(--brand-indigo)" stroke="none" />
      <path d="M151.5 112 l4.5 4.5 l8.5 -9.5" stroke="#fff" strokeWidth="4" />
    </svg>
  ),
  "2": (
    <svg viewBox="0 0 200 150" fill="none" stroke="var(--brand-indigo)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="34" y="30" width="108" height="68" rx="10" opacity="0.35" />
      <rect x="50" y="42" width="108" height="68" rx="10" opacity="0.6" />
      <rect x="66" y="54" width="108" height="68" rx="10" fill="var(--indigo-10)" />
      <circle cx="102" cy="88" r="16" />
      <circle cx="102" cy="88" r="8" />
      <circle cx="102" cy="88" r="2.5" fill="var(--brand-indigo)" stroke="none" />
      <circle cx="146" cy="79" r="7.5" />
      <path d="M133 105 a13 9.5 0 0 1 26 0" />
    </svg>
  ),
  "3": (
    <svg viewBox="0 0 200 150" fill="none" stroke="var(--brand-indigo)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="34" y="30" width="108" height="68" rx="10" opacity="0.35" />
      <rect x="50" y="42" width="108" height="68" rx="10" opacity="0.6" />
      <rect x="66" y="54" width="108" height="68" rx="10" fill="var(--indigo-10)" />
      <path d="M86 76 l16 9 l-16 9 Z" fill="var(--brand-indigo)" stroke="none" />
      <line x1="114" y1="80" x2="162" y2="80" opacity="0.3" strokeWidth="6" />
      <line x1="114" y1="80" x2="148" y2="80" strokeWidth="6" />
      <line x1="114" y1="100" x2="150" y2="100" opacity="0.5" />
      <circle cx="162" cy="64" r="5" fill="var(--brand-indigo)" stroke="none" />
    </svg>
  ),
  "4": (
    <svg viewBox="0 0 200 150" fill="none" stroke="var(--brand-indigo)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="34" y="30" width="108" height="68" rx="10" opacity="0.35" />
      <rect x="50" y="42" width="108" height="68" rx="10" opacity="0.6" />
      <rect x="66" y="54" width="108" height="68" rx="10" fill="var(--indigo-10)" />
      <line x1="84" y1="74" x2="118" y2="74" opacity="0.55" />
      <line x1="84" y1="90" x2="118" y2="90" opacity="0.55" />
      <line x1="84" y1="106" x2="104" y2="106" opacity="0.55" />
      <circle cx="145" cy="90" r="15" fill="var(--brand-indigo)" stroke="none" />
      <path d="M140.5 81 l11 9 l-11 9 Z" fill="#fff" stroke="none" />
    </svg>
  ),
  "5": (
    <svg viewBox="0 0 200 150" fill="none" stroke="var(--brand-indigo)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="34" y="30" width="108" height="68" rx="10" opacity="0.35" />
      <rect x="50" y="42" width="108" height="68" rx="10" opacity="0.6" />
      <rect x="66" y="54" width="108" height="68" rx="10" fill="var(--indigo-10)" />
      <rect x="86" y="66" width="34" height="44" rx="7" />
      <path d="M98 80 l12 7 l-12 7 Z" fill="var(--brand-indigo)" stroke="none" />
      <rect x="93" y="99" width="20" height="6" rx="3" fill="var(--brand-indigo)" fillOpacity="0.85" stroke="none" />
      <line x1="134" y1="76" x2="160" y2="76" opacity="0.55" />
      <line x1="134" y1="90" x2="152" y2="90" opacity="0.55" />
    </svg>
  ),
};

/**
 * The five steps as a visual strip. Kasra rejected screenshot stills for
 * this section, so each step carries a custom branded illustration from
 * STEP_ART below — one line family, the app's indigo tokens, each scene
 * drawn to show what the step does. Titles, lines, and outcomes are the
 * copy Kasra approved; the strip sits on the plain section background
 * (he also rejected the band that used to sit behind the five cards).
 */
const FLOW_STEPS = [
  {
    step: "1",
    label: "Introduce your product",
    line: "Paste your page link — or your page's own words — and approve the facts once. Every future video starts from them.",
    outcome: "Built from your facts",
  },
  {
    step: "2",
    label: "Pick goal + viewer",
    line: "Choose the exact buyer you want to reach and the result you want from the video — so every video has a clear job.",
    outcome: "One viewer, one outcome",
  },
  {
    step: "3",
    label: "Pick your template",
    line: "Choose from openings scored for your product and your goal, then add one clear photo of the presenter you picked.",
    outcome: "Openings that earn the watch",
  },
  {
    step: "4",
    label: "Review, then make it",
    line: "Read and polish the script and the plan first, line by line and at your own pace — nothing is made until you say go.",
    outcome: "A clip worth posting",
  },
  {
    step: "5",
    label: "Add your real demo",
    line: "Pair it with your real product footage, add the closing message you write, and download one ready-to-post video.",
    outcome: "Your demo stays yours",
  },
];

/**
 * The hero story: the process in one continuous motion (ADR 0165,
 * restructured by ADR 0168, refined by ADR 0172, the typing
 * restored and the finish polished by ADR 0175; the video moved
 * onto the steps page by ADR 0176; the video's words removed and
 * page one's button unified by ADR 0178). Inside a phone frame
 * the mockup illustrates what a visitor does across two pages in
 * the phone. Page one types the store link into a field lit with
 * the app's focus treatment, character by character behind a
 * blinking caret, while "Research my app" rests dimmed below;
 * once the typing completes the button wakes and is clicked, to
 * get the profile info. Page two: the app's video creation
 * steps — App Profile, Audience & template, Review & submit,
 * Demo + CTA, their exact names in CreateVideo — check off in
 * turn, each check drawing itself in, and "Generate the video"
 * appears only there and is clicked there. The pages slide
 * between beats on the same clock. Then the finished video is
 * generated in page two's own center, in the empty space between
 * the steps and the button: inside its stage the presenter — a
 * filled figure in a small scene, the phone she holds in hand —
 * is the frame's only subject, the play badge seated on her, the
 * progress bar filling across the stage's run; the video carries
 * no words at all (ADR 0178 removed its hook lines and its
 * closing line as not relevant). Nothing follows the video:
 * page two is the last page, the loop holds on the assembled
 * page — steps checked, video composed in its slot, the button
 * in place — and restarts. It is pure CSS on one 13s clock (the
 * hs-* keyframes in index.css), so there is no JS timer and no
 * control of any kind. The base styles are that assembled page
 * two: under reduced motion no stage animation is applied and
 * the page simply stands. The five steps themselves still run,
 * in full, in the How it works section below. The phone's
 * controls mostly mirror the app's real UI (ADR 0173): Generate
 * wears the render panel's accent button, and a done step wears
 * the wizard rail's filled check badge. Research is the one
 * deliberate departure (ADR 0178): the mockup's button wears
 * Generate's accent treatment under its own shorter label,
 * because the mirrored secondary surface read wrong live; the
 * real app's button and label are untouched. The phone itself
 * is the shared PhoneMockup (Kasra's order, Dec 9 2026): the
 * same component the Demo + CTA previews stand in, wearing
 * the one skin in index.css — the hero keeps its size and
 * float through its own classes, and its look is unchanged.
 */
function HeroStory() {
  return (
    <div
      className="hero-story"
      role="img"
      aria-label="How it works in one motion: type your app or website link, click Research my app to get your profile, step through App Profile, Audience and template, Review and submit, and Demo and CTA, click Generate the video, and the finished video appears right there on the steps page and plays."
    >
      <PhoneMockup className="hero-story-phone" screenClassName="hero-story-screen" ariaHidden>
          <div className="hero-story-page1">
            <div className="hero-story-field">
              <Link2 className="h-3.5 w-3.5" />
              <span className="hero-story-typed">
                <span className="hero-story-typed-text">yourapp.com/start</span>
                <span className="hero-story-caret" />
              </span>
            </div>
            <div className="hero-story-research rounded-full">
              <Sparkles className="h-4 w-4" />
              <span>Research my app</span>
              <span className="hero-story-research-ripple" />
            </div>
          </div>
          <div className="hero-story-page2">
            <div className="hero-story-steps">
              <div className="hero-story-step is-1">
                <span className="hero-story-step-badge"><Check className="h-3 w-3" /></span>
                <span>App Profile</span>
              </div>
              <div className="hero-story-step is-2">
                <span className="hero-story-step-badge"><Check className="h-3 w-3" /></span>
                <span>Audience &amp; template</span>
              </div>
              <div className="hero-story-step is-3">
                <span className="hero-story-step-badge"><Check className="h-3 w-3" /></span>
                <span>Review &amp; submit</span>
              </div>
              <div className="hero-story-step is-4">
                <span className="hero-story-step-badge"><Check className="h-3 w-3" /></span>
                <span>Demo + CTA</span>
              </div>
            </div>
            <div className="hero-story-stage">
              <div className="hero-story-progress"><span /></div>
              <svg
                className="hero-story-presenter"
                viewBox="0 0 200 160"
                aria-hidden="true"
              >
                <defs>
                  <linearGradient id="hs-win-bg" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="rgba(129, 140, 248, 0.24)" />
                    <stop offset="100%" stopColor="rgba(99, 102, 241, 0.06)" />
                  </linearGradient>
                  <radialGradient id="hs-moon-glow" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stopColor="rgba(199, 210, 254, 0.55)" />
                    <stop offset="100%" stopColor="rgba(129, 140, 248, 0)" />
                  </radialGradient>
                  <linearGradient id="hs-top-grad" x1="0.2" y1="0" x2="0.8" y2="1">
                    <stop offset="0%" stopColor="#818CF8" />
                    <stop offset="55%" stopColor="var(--brand-indigo)" />
                    <stop offset="100%" stopColor="var(--brand-indigo-dark)" />
                  </linearGradient>
                  <linearGradient id="hs-hair-grad" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stopColor="#4338CA" />
                    <stop offset="100%" stopColor="#1E1B4B" />
                  </linearGradient>
                  <linearGradient id="hs-skin-grad" x1="0.2" y1="0" x2="0.8" y2="1">
                    <stop offset="0%" stopColor="#E0E7FF" />
                    <stop offset="100%" stopColor="#A5B4FC" />
                  </linearGradient>
                  <linearGradient id="hs-phone-screen" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="rgba(129, 140, 248, 0.35)" />
                    <stop offset="100%" stopColor="rgba(49, 46, 129, 0.5)" />
                  </linearGradient>
                </defs>
                {/* The scene behind her: a lit studio window, soft bokeh, and desk edge. */}
                <rect x="118" y="10" width="70" height="88" rx="12" fill="url(#hs-win-bg)" stroke="rgba(165, 180, 252, 0.16)" strokeWidth="1" />
                <circle cx="154" cy="36" r="20" fill="url(#hs-moon-glow)" />
                <circle cx="154" cy="36" r="9.5" fill="rgba(224, 231, 255, 0.45)" />
                <rect x="118" y="58" width="70" height="2.5" fill="rgba(165, 180, 252, 0.16)" />
                <circle cx="24" cy="28" r="14" fill="var(--indigo-8)" />
                <circle cx="36" cy="116" r="7" fill="var(--indigo-10)" />
                <rect x="0" y="134" width="200" height="26" fill="var(--indigo-8)" />
                <line x1="0" y1="134" x2="200" y2="134" stroke="rgba(165, 180, 252, 0.14)" strokeWidth="1" />
                {/* Her top and neck with soft rim light. */}
                <path d="M36 160 a56 52 0 0 1 112 0 Z" fill="url(#hs-top-grad)" />
                <path d="M40 156 a52 48 0 0 1 104 0" fill="none" stroke="rgba(224, 231, 255, 0.22)" strokeWidth="1.5" />
                <rect x="86" y="82" width="12" height="30" rx="5" fill="#A5B4FC" />
                {/* Her hair, face, and framing fringe. */}
                <ellipse cx="92" cy="58" rx="30" ry="34" fill="url(#hs-hair-grad)" />
                <ellipse cx="92" cy="62" rx="20" ry="24" fill="url(#hs-skin-grad)" />
                <path d="M72 56 a20 24 0 0 1 40 0 a25 10 0 0 1 -40 0 Z" fill="url(#hs-hair-grad)" />
                <circle cx="85" cy="70" r="2.1" fill="#1E1B4B" />
                <circle cx="99" cy="70" r="2.1" fill="#1E1B4B" />
                <path d="M87 78 q5 4 10 0" fill="none" stroke="#312E81" strokeWidth="2" strokeLinecap="round" />
                {/* The phone she holds, with a glowing screen and her hand at its edge. */}
                <circle cx="131" cy="120" r="7.5" fill="url(#hs-skin-grad)" />
                <rect x="130" y="94" width="31" height="50" rx="7" fill="hsl(228 14% 10%)" stroke="rgba(165, 180, 252, 0.45)" strokeWidth="1.5" />
                <rect x="133" y="98" width="25" height="42" rx="4.5" fill="url(#hs-phone-screen)" />
                <path d="M142 112 l12 7 l-12 7 Z" fill="#E0E7FF" />
              </svg>
              <div className="hero-story-play">
                <Play className="h-[18px] w-[18px]" fill="currentColor" />
              </div>
            </div>
            <div className="hero-story-generate rounded-full">
              <Play className="h-4 w-4" />
              <span>Generate the video</span>
              <span className="hero-story-ripple" />
            </div>
          </div>
      </PhoneMockup>
    </div>
  );
}

/**
 * Problem / solution contrast. Left is the manual path, right is the product.
 *
 * The two lists are written to similar lengths on purpose. The cards sit side by
 * side in a two-column grid, and unbalanced bullets wrap to a ragged second line
 * on one side only — which makes the slow path look busier than it is and
 * quietly flatters the product.
 */
const WEEK_WITHOUT = [
  "Rewrite your product's story from scratch every time you try to post.",
  "Hunt other brands’ winning posts and bend your product to fit.",
  "Spend hours filming, retaking, and editing instead of shipping.",
  "Post inconsistently with no clear idea which angles actually worked.",
];

const WEEK_WITH = [
  "Start every video from your approved product facts in seconds.",
  "Openings drawn from your own product, reasons and limitations.",
  "Edit a finished script and have it made in minutes — zero filming required.",
  "Ship consistently and let your real post results sharpen the next clip.",
];

/** Full-page cinema aperture arcs behind the entire landing page. Decorative only. */
function LandingBackdrop() {
  return <div aria-hidden="true" className="landing-aperture" />;
}

const PIPELINE_BLOCKS = [
  {
    icon: Clapperboard,
    tone: "coral",
    kicker: "Hook + Story",
    title: "The opening, written to hold",
    body: "One made-for-you clip: a hook built to stop the scroll, followed by the story that earns the click. Your real demo and closing message are never made-up footage. Record them yourself, using the separate brief as a guide.",
  },
  {
    icon: Film,
    tone: "indigo",
    kicker: "Demo + CTA",
    title: "Your footage, centre stage",
    body: "Style a base clip — your recording, or the opening you made. Add a second clip after it, or lay a recording in a phone over it. Set each clip's look, framing, zoom, the words on screen and how they arrive, and an end card you write. Download your finished video.",
  },
  {
    icon: ShieldCheck,
    tone: "indigo",
    kicker: "Your review",
    title: "Nothing ships without your yes",
    body: "Approve your product profile and review the script before anything is made. A craft grade scores the words and names the weakest line, so you know what to fix first. A voice guide can read each step aloud while you tap your answers. Review the finished clip, download it, and choose where and when to publish.",
  },
];

const QUESTIONS = [
  {
    question: "What do I need to get started?",
    answer: "Your product's link and one clear photo of your presenter. No page yet? Paste your page's words instead. The studio studies what you give it, drafts the hook and script from your product facts, and builds the video around your photo — no filming, no blank page.",
  },
  {
    question: "How does my photo become a video that stops the scroll?",
    answer: "Your photo becomes the presenter — a real person on screen, already moving from the first frame, not a still picture that talks. The hook lands in the first two seconds, the story keeps the scene alive around them, and your real demo and closing message finish the job. The whole video is built for TikTok and ready in a few minutes, with no filming or editing from you.",
  },
  {
    question: "What is the short route?",
    answer: "Quick Hook. A four-to-five-second hook is made on its own, then you finish it on the same page with your real demo and closing message. A post kit comes with it — the caption, cover words you can still change later in History or at the download step, and five hashtags picked by how many posts use them. You also pick the hook's tone: catchy, warm, or bold.",
  },
  {
    question: "Does the video use my real face and voice?",
    answer: "Your photo guides the presenter; it is not a recording of you or a copy of your voice. If you add a short recording of your own voice, the standard video style can speak guided by it; the other style speaks in its own voice. Check the likeness and the sound in the finished clip before using it.",
  },
  {
    question: "Does it post or track results for me?",
    answer: "No. Download your videos and publish them yourself. In History, add the posted TikTok link and paste back the results — views, how long people watched, saves, and shares. Analytics lines those numbers up against each clip's craft grade, and from three posted clips the patterns start steering your next videos. Results are logged by hand, not pulled in for you, and views measure reach — they do not prove sales.",
  },
  {
    question: "Can I use footage I already have?",
    answer: "Yes. Open the demo step with your own video, including a screen recording. You don't need a made opening first — the studio finishes what you bring.",
  },
  {
    question: "Will my clip have sound, and how do I get it?",
    answer: "Sound depends on the video style you pick; you can make your video with sound, or silent if you will add your own voice over it. The demo step hands you one finished video file, ready for TikTok, Reels, and Shorts.",
  },
];


function SectionHeading({ eyebrow, title, lede, id }) {
  return (
    <div className="mx-auto mb-12 max-w-2xl scroll-mt-24 text-center" id={id}>
      {eyebrow && <EyebrowPill className="mb-3">{eyebrow}</EyebrowPill>}
      <h2 className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h2>
      {lede && <p className="mt-3.5 text-base leading-relaxed text-muted-foreground">{lede}</p>}
    </div>
  );
}

export default function Landing() {
  useEffect(() => {
    // On a full navigation from Features, the browser can look for the
    // fragment before React has mounted the homepage sections.
    const hash = window.location.hash;
    if (MARKETING_NAV_LINKS.some((link) => link.href === hash)) {
      document.getElementById(hash.slice(1))?.scrollIntoView();
    }
  }, []);

  return (
    <div className="relative min-h-screen hero-wash">
      <LandingBackdrop />
      <div className="noise-overlay" />

      <MarketingHeader
        navLabel="Landing page"
        links={MARKETING_NAV_LINKS}
      />

      {/* ---------- Hero ---------- */}
      <section className="relative overflow-hidden" data-testid="landing-hero">
        <div className="relative z-10 mx-auto max-w-[1300px] px-5 pb-24 pt-20 text-center sm:pt-28 lg:grid lg:grid-cols-[1.02fr_1fr] lg:items-center lg:gap-14 lg:text-left">
        <div className="min-w-0">
          <EyebrowPill testId="landing-hero-badge" className="animate-fade-up mb-5">
            From your product's facts
          </EyebrowPill>

          <h1
            className="animate-fade-up font-display text-hero font-semibold leading-[1.12] tracking-tight sm:text-hero-wide sm:leading-[1.05]"
            style={{ animationDelay: "60ms" }}
          >
            <span className="text-gradient-headline">Turn your product's page into a scroll-stopping video in minutes.</span>
          </h1>

          <p
            className="animate-fade-up mx-auto mt-4 max-w-2xl text-base leading-relaxed text-muted-foreground sm:mt-7"
            style={{ animationDelay: "120ms" }}
          >
            No filming, no editing, no blank page — get a tailored video, its caption and hashtags, all written for you.
          </p>

          <div
            className="animate-fade-up mt-6 flex flex-col items-center justify-center gap-3.5 sm:mt-10 sm:flex-row lg:justify-start"
            style={{ animationDelay: "180ms" }}
          >

            <UnauthedOnly>
              <SignUpTrigger>
                <Button
                  variant="accent"
                  size="lg"
                  className="w-full gap-2.5 px-9 sm:w-auto"
                >
                  <Sparkles className="h-4 w-4" /> Create your first video
                </Button>
              </SignUpTrigger>
            </UnauthedOnly>
            <AuthedOnly>
              <Button
                asChild
                variant="accent"
                size="lg"
                className="w-full gap-2.5 px-9 sm:w-auto"
              >
                <Link to="/create"><Sparkles className="h-4 w-4" /> Create your first video</Link>
              </Button>
            </AuthedOnly>
          </div>

          <UnauthedOnly>
            <p className="mt-5 text-sm text-muted-foreground">
              Already have an account?{" "}
              <SignInTrigger>
                <button className="font-semibold text-[color:var(--brand-indigo)] hover:underline">Sign in</button>
              </SignInTrigger>
            </p>
          </UnauthedOnly>

          <div
            className="animate-fade-up mt-6 flex flex-nowrap items-start justify-center gap-x-3 text-sm text-muted-foreground sm:flex-wrap sm:items-center sm:gap-x-5 sm:gap-y-2 lg:justify-start"
            style={{ animationDelay: "220ms" }}
          >
            <span className="flex flex-1 flex-col items-center gap-1.5 text-center sm:flex-none sm:flex-row sm:text-left">
              <Check className="h-3.5 w-3.5 text-[color:var(--brand-indigo)]" /> Review before anything is made
            </span>
            <span className="flex flex-1 flex-col items-center gap-1.5 text-center sm:flex-none sm:flex-row sm:text-left">
              <Check className="h-3.5 w-3.5 text-[color:var(--brand-indigo)]" /> Keep your real demo
            </span>
            <span className="flex flex-1 flex-col items-center gap-1.5 text-center sm:flex-none sm:flex-row sm:text-left">
              <Check className="h-3.5 w-3.5 text-[color:var(--brand-indigo)]" /> Publish on your terms
            </span>
          </div>
          </div>
          {/* The story itself: one continuous CSS animation — a store
              link drops into the phone frame and a finished video
              assembles inside it (ADR 0165). The hero carries no video
              bytes, no JS timer and no controls. Under reduced motion
              the loop never runs and the finished frame stands. At lg
              the grid stands the figure beside the pitch; below lg it
              stacks after the whole pitch, centered at its stacked
              measure (ADR 0177, superseding ADR 0158's hide rule;
              .hero-shot in index.css). */}
          <figure
            className="hero-shot animate-fade-up mx-auto mt-12 w-full max-w-[360px] lg:mx-0 lg:mt-0 lg:max-w-[400px]"
            style={{ animationDelay: "280ms" }}
            data-testid="landing-hero-shot"
          >
            <div className="relative aspect-[471/710] w-full">
              <HeroStory />
            </div>
          </figure>
        </div>
      </section>

      {/* ---------- How it works ---------- */}
      <section className="relative z-10 mx-auto max-w-[1300px] px-5 py-24" data-testid="landing-how-it-works">
        <SectionHeading
          id="how-it-works"
          eyebrow="How it works"
          title="From your product's facts to a video worth posting"
          lede="Five steps, one flow — your facts in, a finished opening and story out, and a demo that stays unmistakably yours."
        />

        {/* Visual strip: one branded illustration per step, a badge, one
            short line, and an outcome label, on the plain section
            background — no band behind the five. On phones the strip
            scrolls sideways with a faded edge; on wide screens it is a
            five-column grid. Layout lives in index.css (.how-*). */}
        <div>
          <ol className="how-steps">
            {FLOW_STEPS.map((s) => (
              <li
                key={s.step}
                className="how-step surface-interactive animate-fade-up"
                style={{ animationDelay: `${Number(s.step) * 60}ms` }}
              >
                <div className="how-art">
                  {STEP_ART[s.step]}
                </div>
                <div className="how-head">
                  <span className="how-badge font-display" aria-hidden="true">{s.step}</span>
                  <h3 className="font-display text-sm font-semibold tracking-tight whitespace-nowrap">{s.label}</h3>
                </div>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{s.line}</p>
                <span className="how-outcome">{s.outcome}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* ---------- Your week: problem / solution ---------- */}
      <section
        className="relative z-10 mx-auto max-w-[1300px] px-5 pb-24"
        data-testid="landing-your-week"
      >
        <SectionHeading
          id="your-week"
          eyebrow="The difference"
          title="Your week, with the blank page removed"
          lede="Founders don't stop posting because they run out of ideas. They stop because every video starts at zero — this studio makes sure it never does."
        />

        <div className="grid gap-5 lg:grid-cols-2">
          <div className="surface surface-interactive shimmer-on-hover rounded-2xl">
            <span className="eyebrow">Starting from scratch</span>
            <ul className="mt-5 space-y-3.5">
              {WEEK_WITHOUT.map((line) => (
                <li key={line} className="flex gap-3 text-sm leading-relaxed text-muted-foreground">
                  <X className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* `.surface` is un-layered CSS, so it beats any Tailwind border or
              background utility placed on the same element. The gradient hairline
              is a masked pseudo-element instead, which nothing can override. */}
          <div className="border-gradient relative rounded-2xl p-[1px]">
            <div className="surface surface-interactive shimmer-on-hover rounded-2xl">
              <span className="eyebrow eyebrow-accent">With the studio</span>
              <ul className="mt-5 space-y-3.5">
                {WEEK_WITH.map((line) => (
                  <li key={line} className="flex gap-3 text-sm leading-relaxed text-muted-foreground">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-[color:var(--brand-indigo)]" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* ---------- Features ---------- */}
      <section className="relative z-10 mx-auto max-w-[1300px] px-5 pb-24" data-testid="landing-features">
        <SectionHeading
          id="features"
          eyebrow="What you get"
          title="Everything between idea and posted"
          lede="Not a video maker with a text box. A working studio that remembers your product, your choices, and what your audience actually watched."
        />

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="surface surface-interactive shimmer-on-hover group rounded-2xl text-center"
            >
              <div className="relative mx-auto mb-5 flex h-[52px] w-[52px] items-center justify-center rounded-2xl bg-gradient-to-br from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] text-white shadow-[var(--glow-indigo)]">
                <f.icon className="h-5 w-5" />
                <span className="pointer-events-none absolute inset-0 rounded-2xl bg-gradient-to-b from-white/25 to-transparent" />
              </div>
              <h3 className="font-display text-base font-semibold">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ---------- Pipeline ---------- */}
      <section className="relative z-10 mx-auto max-w-5xl px-5 pb-24" data-testid="landing-capabilities">
        <SectionHeading
          id="pipeline"
          eyebrow="Your control"
          title="You direct. It produces."
          lede="The opening is written and made for you. Your product, your footage, and your judgment stay exactly where they belong — with you."
        />

        <div className="space-y-4">
          {PIPELINE_BLOCKS.map((block) => {
            const isCoral = block.tone === "coral";
            return (
              <div
                key={block.title}
                data-testid={`landing-capability-${block.kicker === "Hook + Story" ? "generation" : block.kicker === "Demo + CTA" ? "editor" : "review"}`}
                className="surface surface-interactive rounded-2xl"
              >
                <div className="flex flex-col gap-5 sm:flex-row sm:gap-5">
                  <div
                    className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border ${
                      isCoral
                        ? "border-[color:var(--coral-25)] bg-[color:var(--coral-12)]"
                        : "border-[color:var(--indigo-15)] bg-[color:var(--indigo-8)]"
                    }`}
                  >
                    <block.icon
                      className={`h-5 w-5 ${
                        isCoral ? "text-[color:var(--brand-coral)]" : "text-[color:var(--brand-indigo)]"
                      }`}
                    />
                  </div>
                  <div className="min-w-0 flex-1">
                    <span
                      className={`eyebrow ${
                        isCoral ? "text-[color:var(--brand-coral)]" : "text-[color:var(--brand-indigo)]"
                      }`}
                    >
                      {block.kicker}
                    </span>
                    <h3 className="font-display mt-1 text-base font-semibold">{block.title}</h3>
                    <p className="mt-2.5 text-sm leading-relaxed text-muted-foreground sm:text-base">
                      {block.body}
                    </p>
                  </div>
                </div>
              </div>
            );
          })}

          <div className="surface rounded-2xl" data-testid="landing-questions">
            <h3 className="font-display text-base font-semibold">A few things worth knowing</h3>
            <div className="mt-5 divide-fade">
              {QUESTIONS.map((q) => (
                <details key={q.question} className="py-4">
                  <summary className="cursor-pointer font-display text-sm font-semibold text-foreground">
                    {q.question}
                  </summary>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{q.answer}</p>
                </details>
              ))}
            </div>
          </div>
        </div>
      </section>

      <FinalCta testId="landing-final-cta" secondary />

      <MarketingFooter
        productLinks={[
          { to: "/features", label: "Features" },
          { to: "/create", label: "Create Video" },
          { to: "/history", label: "Generation History" },
          { to: "/brand", label: "App Profile" },
          { to: "/demo-cta", label: "Demo + CTA" },
        ]}
      />
    </div>
  );
}
