# HookForge Design Guidelines

Reference for the shipped design system. Everything here is verifiable against
`frontend/src/index.css`, `frontend/tailwind.config.js`, and
`frontend/src/components/`. **If you change a token, update this file in the
same commit.**

> This document previously specified a light lavender-white theme
> (`#F8F7FF` background, light cards). That was never built. The app is and has
> always been a dark studio theme. The spec below reflects the real
> implementation.

---

## 1. Personality

A dark, data-dense **studio** tool for TikTok creators. It should feel adjacent
to the editors creators already live in (CapCut, Premiere, DaVinci) — not like a
generic light-mode SaaS dashboard.

- **Energetic but serious** — creator culture meets analytics.
- **Data-first** — scores, counts and frames are the content; chrome recedes.
- **Tactile** — layered elevation, filmstrips, hairline edges.

**Avoid:** purple-heavy "AI" aesthetics, neon gradients, gradients on small
elements, centered single-column marketing layouts inside the app shell.

---

## 2. Color

Defined in `:root` in `frontend/src/index.css`. Two accents only.

### Brand hues

| Token | Value | Use |
|---|---|---|
| `--brand-indigo` | `#818CF8` | Navigation, selection, active state, links |
| `--brand-indigo-dark` | `#6366F1` | Hover state for indigo surfaces |
| `--brand-coral` | `#FE2C55` | Badges, landing accents, brand artwork — **never a button** |

**The split is load-bearing:** indigo means *"this is selected / where you
are"*; coral was the "this performs the action" colour and is retired from
button surfaces (ADR 0010). Buttons are indigo (`.btn-bevel-accent`) when they
act and the dark studio material otherwise, so a CTA is still unambiguous —
because the loudest thing on the screen is no longer a colour.

> Naming history: these were `--brand-teal`, `--brand-teal-dark` and
> `--brand-mint` even though all three resolved to indigo. They are renamed and
> the two dead tokens (`--brand-mint`, `--brand-red`) are deleted. There is no
> teal or mint in this app.

### Shadcn semantic tokens (HSL, dark)

```
--background 228 14% 7%     --foreground        220 10% 62%
--card       228 14% 10%    --muted-foreground  220 10% 62%
--secondary  228 12% 16%    --border            228 12% 17%
--primary    244 75% 63%    --ring              244 75% 63%
--radius     0.75rem
```

**One branded text color (Kasra's order, Nov 28 2026).** There is no
white text in the app: `--foreground`, `--card-foreground`,
`--popover-foreground`, `--accent-foreground` and
`--secondary-foreground` all stand at `--muted-foreground`'s
220 10% 62% — the inactive sidebar link's color, the same color the
group labels wear — headlines included. Two seats are held by name in
`scripts/check-contrast.cjs`: `--primary-foreground` and
`--destructive-foreground` keep their white on their saturated fills,
where the branded color cannot clear AA (≈1.8:1 / ≈1.7:1); the same
hold covers white text on the light indigo fill (`--brand-indigo`)
and is flagged there seat by seat. Icon glyphs are not font color and
are untouched.

**Error text has its own token.** `--destructive` (0 72% 51%) is fills and
borders only — as text it measures 3.7:1 on card, below AA. Error text uses
`text-destructive-text` (`--destructive-text` 0 85% 70%, 6.3:1 on card).
`--muted-foreground` sits at 62% so its worst surface (`--secondary`) keeps
margin at 5.4:1. Every named text/surface pair is asserted at ≥4.5:1 by
`scripts/check-contrast.cjs` in the `check` chain — a token change that
breaks a pair breaks the gate, on purpose.

### Translucent tints

Use these instead of hand-writing `rgba()`. Suffix = alpha percent.

- Indigo: `--indigo-4` `-6` `-8` `-10` `-15` `-25` `-35` `-45`
- Coral: `--coral-8` `--coral-12` `--coral-25`
- Edges: `--hairline` (6% white), `--hairline-strong` (10% white)
- Dividers (Dec 12 2026): one system everywhere — a box's own border is the solid 1px `--hairline`; every line *between* areas inside a section or panel is the polished fading hairline (1px `--hairline`, fading at both ends, vertical and horizontal alike) via `.divider-fade` (top edge), `.divider-fade-b` (bottom edge), `.divide-fade` (divided stacks) and `.divider-fade-line` (a standalone rule) in `index.css`; `.section-pair` / `.section-trio` and the History card's internal lines wear the same treatment. Never hand-draw a solid divider (`border-t`/`divide-y` hairline utilities) inside a section.

**Rule:** if you are typing `rgba(99, 102, 241, ...)` or
`rgba(254, 44, 85, ...)` in a component, use a token or add one.

### Gradients

Permitted only as section backgrounds and decorative overlays — never on small
UI elements or text-heavy reading areas, never over 20% of the viewport.
The sanctioned ones are `.hero-wash`, `.spotlight-indigo`, `.spotlight-coral`,
`.grid-overlay`, `.noise-overlay`, and the `.text-gradient-*`
headline treatments.

---

## 3. Typography

| Role | Family | Applied via |
|---|---|---|
| Display | Space Grotesk | `h1`–`h4`, `.font-display` |
| Body | Figtree | `body` default |
| Mono | IBM Plex Mono | `code`, `.font-mono` — JSON specs, URLs, IDs |
| Video overlay | Anton + 8 text faces | Demo + CTA canvas captions/end cards only |

Display text carries tight tracking (`-0.02em`, `-0.03em` on `h1`/`.font-display`).

Video overlay faces are canvas paint, not page type: they live outside the
workspace type scale above. Nine options (Anton default + eight
high-legibility text faces), each vendored as latin woff2 with an `@font-face`
rule — a face the browser must fetch is a face the export can lose. Motion is
one of ten named entrances computed from video time only, so the recording
matches the preview; size is a 70–130% multiplier that cannot leave the TikTok
safe area. See ADR 0007.

### Type scale: 4 Sizes × 2 Weights (12px floor)

**Reading text never sits at 12px.** The audience is mobile-heavy and
`--muted-foreground` is already a mid-contrast gray; hints, statuses, errors,
and descriptions read at 14px (`text-sm`) and up. `text-xs` (12px) is reserved
for non-reading chrome — badges, chips, pills, `sm` buttons, tooltips,
eyebrows, dropdown items, dense table cells, tabular readouts, on-media
overlays, and legal fine print. Wizard subtitles moved to `text-sm` for this
reason and the render-smoke suite pins that size.

The workspace shell uses **4 font sizes** and **2 font weights** only. The marketing pages (`Landing`, `Features`, the shared `Marketing` chrome, `LegalPage`) share the same 2 weights and the same `xs`/`sm`/`base` body sizes, plus the display ladder `text-2xl`–`text-6xl` for editorial headings:

- **4 sizes:** `text-xs` (12px — chrome only, never reading copy: badges, chips, pills, `sm` buttons, tooltips, `.eyebrow`, dropdown items, dense table cells, mono readouts, on-media overlays), `text-sm` (14px — buttons, form labels, hints, statuses, errors, descriptions, uppercase kickers like `.section-heading`, picker rows, transient status, wizard subtitles), `text-base` (16px — body copy, text inputs, textareas, selects, OTP boxes, card/tile names, dialog/sheet/drawer titles, `EmptyState` heading), and `text-3xl` (30px — `PageHeader` `h1` and auth wordmark). Do not introduce `text-lg`, `text-xl`, `text-2xl`, or arbitrary pixel sizes (`text-[13px]`, `text-[17px]`, `text-[28px]`) in workspace pages or components. Marketing pages follow the same rule — `text-base` is the largest body size everywhere — with `text-2xl`/`3xl`/`4xl`/`5xl`/`6xl` reserved for editorial headings (pinned by the marketing display-scale smoke check). One named exception: the landing hero headline wears the `fontSize` tokens `text-hero` (46px) / `sm:text-hero-wide` (58px) (ADR 0277, easing ADR 0263's 48/60 down two points; ADR 0263 superseded ADR 0215's 42/50), pinned by the hero headline smoke check.
- Inputs sit at 16px because iOS Safari auto-zooms on focus below 16px; the `h-8` filter pills are the one exception and hold at 14px semibold so the chip stays compact.
- **2 weights:** `font-normal` (400 — reading copy, inputs, inactive nav items) and `font-semibold` (600 — headings, labels, buttons, chips, badges, active nav items, and `PageHeader` `h1`). Do not use `font-medium` (500) or `font-bold` (700) anywhere — Space Grotesk semibold with tight tracking carries display headings without a heavier cut.
- **Ampersands in headings & labels:** Workspace headings, titles, labels, and button copy use `&` instead of `and` (e.g., `Visual & audio direction`, `Choose a template & add your photo`, `What you have & what is left`).
- `.eyebrow` — uppercase tracked-out label, `0.75rem`/600. Don't override its size.
- **Do not stack an opacity modifier on small muted text.** `text-muted-foreground/70`
  at 12px falls below AA on `--background`. Use the full token.

---

## 4. Surfaces and elevation

Composite classes in `index.css`; prefer them over ad-hoc borders and shadows.

| Class | Use |
|---|---|
| `.surface` | Default card — translucent, hairline border, inner top highlight |
| `.surface-solid` | Opaque variant for overlapping/floating panels |
| `.surface-glass` | Blurred chrome that sits over content (sidebar, top bar) |
| `.surface-sunken` | Inset wells (code panels, empty slots) |
| `.surface-interactive` | Adds hover lift; respects `prefers-reduced-motion` |
| `.inset-panel` | The one bordered aside allowed **inside** a card (12px radius, 20px gutter — inside `.surface-step` too since the unified spacing scale, Dec 14 2026) |
| `.inset-panel-strong` | The same aside, one step louder, for a group that carries a state the reader must not miss |
| `.surface-flush` | A card that owns its own inner padding — accordion groups and list rows |
| `.row-pad` | The row rhythm inside a card: 16px gutter, 12px block |
| `.profile-group-bar` | The App Profile group bar's gutter: 12px block, card-rhythm inline (20px, 28px from 768px) — a `SectionGroup` is a top-level card, so its bar starts where its body and sibling `.surface` titles start (unified starting point, Dec 15 2026) |
| `.script-line-group` | The Review per-line rewrite stack: one bordered group (12px radius, 16px inline gutter) holding every script line's row |
| `.script-line-row` | One spoken line + its clearer-line action: grid with 8px gap, 14px block, hairline above every row but the first |
| `.border-gradient` | Masked pseudo-element for a lit top-left edge |
| `.pill-studio` | Raised beveled pill (`Chip`, `AppPicker`) with top specular rim + `-1px` hover lift + icon scale |
| `.filter-control` | The one filter treatment (ADR 0161): every filter dropdown, search input, toggle and disclosure states rest/hover from the pill, focus from `.focus-ring`, open from `aria-expanded` (indigo border), and active — a non-default value (`data-active`) or a pressed toggle (`aria-pressed`) — in the selection treatment: indigo border + tint + lit top rim, so which filters are on reads without opening one |
| `.app-select-menu` | The app-drawn dropdown menu (ADRs 0162/0163, `AppSelect` — every dropdown in the app, filter and form field alike): a panel in the card surface language — popover surface, hairline, 12px radius, large shadow — because a native select's open menu belongs to the browser and ignores the treatment. The chosen option wears the selection treatment inside the menu (indigo tint + a check); the highlighted option is one plain step up from the panel, so chosen reads stronger than highlighted. The rows stand 4px apart (flex column with a gap, the same rule on `.pick-select-menu`) so the highlight never touches the chosen option's fill beside it (Kasra's order, Dec 14 2026) |
| `.tap-chip` | Touch target for a chip-shaped control: 44×44 minimum under `pointer: coarse` only, so desktop density is untouched. Carried by the shared `Chip`, `PILL_SELECT_CLASS` (every filter bar includes `AppPicker`), the wizard progress segments and in-step picks. A new chip control that is not already 44px tall takes it rather than opting out |
| `.card-pickable` | Selectable option card (`aria-pressed`) with lit indigo top rim when selected |
| `.input-well` | Recessed studio field (`Input`, `Textarea`, the `CONTROL_CLASS` dropdown button) with inner top shadow and 3px indigo focus aura |

**Review's cover text is presentation, not a field.** It stands once as plain
text directly under its section subtitle, left-aligned with the hook and
script lines — no 9:16 frame, no box, no in-place editing — wearing the
generated-text highlight, per the rule below. A regenerated
cover arrives as a plain-text suggestion the founder accepts or dismisses;
the words shown are the words that ship (ADR 0145).

**Generated text wears the highlight.** Every generated output — the hook
and script fields, the cover text, the demo brief, the post kit's caption
and cover — reads as plain written text over one very light indigo wash:
`.generated-highlight` for standing text, `.generated-highlight-field` for
an editable line, both on the token `--generated-highlight` (ADR 0258,
superseding the sunken cover frame of ADRs 0186/0191). No border, no
shadow, nothing changes on click; inside a highlighted field the field's
own chrome is stripped and the caret is the only sign of editing, so the
words read as finished lines. The fields, their ids, their live counts
and their typing are untouched.

Elevation ramp: `--shadow-xs` → `--shadow-sm` → `--shadow-md` → `--shadow-lg` →
`--shadow-xl` (layered, not a single flat blur). The indigo glow (`--glow-indigo`)
is for the acting button on a screen and active states **only**; `--glow-coral`
is left with the brand tokens and no button surface uses it (ADR 0010). The
ready Generate's invitation is its own treatment on top of that rule:
`.generate-invite`, a soft breathing indigo glow worn by the render panel's
Generate and — on the Render & result half only — the wizard bar's
Generate-faced button: on the panel it marks the one click that renders,
on the bar the way to it, the bar's click being a scroll since ADR 0169;
`prefers-reduced-motion` turns it off (ADRs
0144/0147/0169).

Radii: cards `rounded-2xl` (16px), asides and rows `rounded-xl` (12px), pills
`rounded-full`. **`.surface` owns its own radius and padding** — do not re-type
`rounded-2xl` or `p-*` on a card; it was re-typed at every call site and a
forgotten utility produced a square card.

Card padding is unified in `index.css`: `.surface` / `.surface-solid` are
`20px` on phones and `28px` from 768px up; `.surface-compact` (cards that are
items in a grid) stays `16px`; `.inset-panel` is `20px`; `.surface-flush` is `0` for a card whose first
child is a full-bleed row. `.surface-step` is the Create Video canvas's step card — one per step, `16px` on phones and `20px` from 768px up (ADR 0285) — and its own `.inset-panel` asides stand at the global `20px` since the unified spacing scale (Dec 14 2026, Kasra's order), which raised the inside of panels app-wide instead of tightening against the double gutter. One step tightens further under `.surface-step-tight` (ADR 0328): the Audience & template step card and its inset panels go to `12px`, trimming the double gutter its cards ended short of the section's edge by; the class spreads to other steps only as the founder approves each one. The Demo + CTA trim timeline's tracks tighten under `.trim-timeline` instead (12px vertical, 14px horizontal), so two tracks fit the preview column's height budget beside the 9:16 frame. Wizard cards and containers carry no hover state (ADR 0328) — `.card-pickable` answers selection through its pressed state alone. A control with two or three options stands side by side as selectable buttons; a dropdown is used only at four or more options (ADR 0329). Do not add `p-*` to card JSX.

**Never nest `.surface` inside `.surface`.** A card inside an identical card
is a box in a box: same fill, same border, same gutter. The level inside a
card is `.inset-panel`.

### Container levels (every sidebar page)

| Level | Built with | Icon | Heading |
|---|---|---|---|
| Page | `PageHeader` | 40px `IconTile size="page"` | page title |
| Section card | `SectionCard` + `SectionHeading` | 16px outline glyph, no tile | `h2`, 14px/600 uppercase, tracked 0.08em, muted |
| Wizard step | one `.surface surface-step` section per step in the studio canvas (at `lg` and up only the active step's section stands — a page, not a rung of the stack; ADR 0141); the header row is the step toggle — number, filled indigo glyph disc (the step's own icon in every state), `text-sm` label, state chip | the state chip names done/blocked; the disc carries identity, never state |
| Group inside a card | `GroupLabel` + hairline divider, never a nested box | 16px glyph on the bar, 12px on the card's own `.eyebrow` | `.eyebrow` (all caps) |
| Aside inside a card | `.inset-panel` (12px radius, 20px gutter, in a wizard step too) | none | 14px semibold, or an `.eyebrow` |
| Disclosure row | `.row-pad` inside one `.surface surface-flush` card, hairline between rows | none, or 16px on an accordion bar | 14px semibold label, or uppercase tracked on the bar |
| Pickable option | its own frame — `rounded-xl border bg-card/70`, bar is `px-4 py-3`, `space-y-2` between them | 16px, its own | `text-sm font-semibold`, sentence case (angle rows) |
| Field / detail row | label + control | none | 14px semibold label |

**Record sections stand solid.** Inside a History record, Post copy and Plan
context are not disclosures (ADR 0151): each is a solid section wearing the
disclosure's old box — a `rounded-xl` hairline border on `bg-secondary/20`,
a static `text-sm` semibold muted header naming its contents — with its
content always rendered in full. There is no summary, no chevron and nothing
to open; the two pair side by side when the card is wide enough (ADR 0153)
and stack in one column below that width, their content filling the record
beside the clip either way.

**A topic-page subtitle is optional, and 54-60 characters when it appears.**
The line under the page title is read at a glance, so where it exists it is
one sentence naming what the page is for, inside the 54-60 character budget so
it never becomes a paragraph that pushes the page's own content below the fold.
App Profile, Demo + CTA and Analytics carry one; Create Video,
Asset Library and Generation History carry none, because a subtitle there would
only repeat the controls the page opens with.
`frontend/scripts/check-render-smoke.cjs` pins each page's intended subtitle and
fails the page that adds a redundant description. A detail page whose subtitle
is the user's own text (App Profile detail renders the researched description)
is exempt: that is the founder's app talking, not page chrome.

**Every wizard subtitle is `text-sm` and fits a 55-60 character budget.** This
is the same rule one level down from the masthead budget above: the helper
sentence under a group label or a field label inside a Create Video step. It
existed because the Template and Presenter photo cards — which sit side by side
in the same step — rendered their subtitles at 12px and 14px while running 53 and
197 characters, so a different size read as a different kind of control and a
two-sentence subtitle pushed its own card's content down. The size was
originally `text-xs`; it moved to `text-sm` because 12px hints were the
smallest reading text in the app and the density critique named them. The
budget did not move: a size change is not licence to write longer sentences.

A subtitle is marked `data-subtitle=""`, and
`frontend/scripts/check-render-smoke.cjs` asserts the size and the band for every
marked line — so a subtitle added later is either in budget or fails, rather than
re-deciding its own length. The marker is what the check selects on: if the
subtitles move, re-mark them instead of deleting the check.

Scope is label-attached helper copy only. Spinner text, error strings and whole
state panels ("The plan didn't generate…") are body copy doing a job of their
own, and padding them to 55 would cost the founder the instruction. They carry no
marker and stay out of the budget. One consequence worth naming: because a
subtitle is now too short to carry a second idea, a second thing that belongs to
the same card gets its own marked line — which is how the outcome card keeps its
"a framing, not a result this video can promise" guardrail after the budget
forced it out of the subtitle.

**App Profile is the reference for workspace section headings.** Every section
uses `SectionHeading`: body family, 14px/600, 22px line-height, all caps,
0.08em tracking and full muted color, beside a 16px unboxed outline glyph.
`GroupLabel` is the smaller 12px counterpart with a 12px glyph. Sections can
carry normal-case descriptions; controls and body copy never become all caps.
Page titles retain their display hierarchy and page-sized icon tile. Options
retain their chevrons and click-target frames.

**The frame is what tells the two apart, and it is deliberate.** A row you
*pick* is an object, so it gets its own border and radius — that frame is the
click target and it is what an in-place expansion opens inside. A row you
*open* is part of a card, so it stays inside one `.surface` and is separated
from its neighbours by a hairline. That is why the angle list draws a box per
angle and `SectionGroup` (App Profile) does not: same bar chrome on both sides
(`.row-pad`, 16px glyph, chevron, indigo hover — `SectionGroup`'s own comment
says it borrows the angle row's chrome), different container. The angle row's
own title is the exception: it is the list's reading text, so it is a
sentence-case 14px semibold name, not the uppercase tracked group label.
`RecommendationCard`'s 2-up grid is the same rule as the angle list: picked
things are objects, so they are framed. Since ADR 0328 the angle list itself
stands in that 2-up grid from `lg` (each card at its own height), its Fit
pill sits beside the title it scores rather than at the row's far right —
only the chevron stands at that edge — and the angle rows' right padding
pulls in to 12px via the scoped `.angle-option-row`; `.row-pad` itself is
unchanged for the bars that share it.

A group's glyph is not decoration: on the App Profile detail page every
`ProfileCard` and `SectionGroup` carries one, and `runIconChecks` fails the page
if any opens text-only (it also pins the page's 10+ cards and exactly 5 groups).
Bars use `h-4 w-4` (16px); the card's own `.eyebrow` uses `h-3 w-3` (12px).
The wizard's step nav is one navigable progress bar (`text-xs` segments,
`rounded-xl`): each segment states its step's cumulative third and the state in
words, and moving to a step walks there — state is never carried by position,
which is the only thing a reader has while a step is unreachable. That chrome
belongs to the wizard bar alone: the picks inside the
Audience & template step are a caption row instead — one `text-xs` line naming
the screen and its count, then plain ticks and labels with no frame — because
two rows of rings and ticks read as two progress bars stacked over each other.
The canvas below shows every step as a
section: the active one expanded, the rest collapsed to a header row with the
same state in words (a done step shows its pick chip). Opening a collapsed
header walks there exactly like its segment — one state machine, never a second
navigation model. That stacked canvas is the shape below `lg`; at `lg` and up
only the active step's section stands, as its own page, and navigation swaps
the page instead of expanding a section in one long scroll (ADR 0141 — the
step machine, the `?step=` mirror and the gates are shared, so the two shapes
never disagree about where the founder is).

Spacing, in these steps and no others:

| Gap | Token | Job |
|---|---|---|
| 28px | `space-y-7` / `gap-7` | between page sections — every sidebar page's `PageFrame` — and between blocks: the labelled groups inside a panel or a wizard step (the unified spacing scale, Dec 14 2026, Kasra's order) |
| 20px | `space-y-5` / `gap-5` | between blocks inside a card (`SectionCard`); between cards in a grid (every card grid — goal, template, angle, chooser and Dashboard destinations alike, since the scale's second pass, Dec 15 2026); a pick card's own padding (`p-5` on the goal and template cards) |
| 16px | `space-y-4` / `gap-4` | between cards in a list; flush accordion bodies; a labelled group's own heading over its content |
| 12px | `space-y-3` / `gap-3` | inside one block: related parts of a single group that are not one stack |
| 8px | `space-y-2` / `gap-2` | items in a list; a label to its control; a field's own stack (label, hint, control) |
| 6px | `gap-1.5` | inline clusters only — a glyph beside its label, two controls in a row |
| 4px | `space-y-1` / `mt-1` | a label to its value; text under a title inside a card |

`mt-*` is for a pair only (a title and the line under it) — never for block
spacing, which is `space-y-*` on the parent. An `mt-*` beside a `space-y-*`
parent is not redundant, it is **32px where 16px was designed**: `space-y-*`
keys off DOM position, so it still reserves the gap for a sibling that renders
nothing (`{cond && ...}`), and the `mt-*` adds a second one. A block that opens
with `border-t` takes `pt-4` for the gutter below its own rule — never `mt-4`
to clear the border. `mt-0.5` is reserved for optical alignment of a small icon
beside text. Loading states
use `Skeleton` blocks shaped like the content, not a spinner line. App
switchers use `AppPicker`; generation status uses `StatusBadge`. All caps is
used on `.eyebrow` group labels and `.section-heading` workspace sections;
page titles, descriptions and user content retain normal case.

**The wizard's blocks share one 28px rhythm** (the unified spacing scale,
Dec 14 2026). The "what's missing" panel a step opens with — a group label,
one helper line, and the action that names the missing choice — stacks its
groups at `space-y-7` like every panel's blocks, so the same ask reads as
the same control wherever the founder meets it. It is blocks, not a field's
own stack: the action is a CTA, not a control the label belongs to. Every step sits in its own `.surface-step` section card on the
canvas, and every aside in it is `.inset-panel`, so the padding is identical on
every canvas step. `frontend/scripts/check-render-smoke.cjs` asserts the shared
token. One aside is a deliberate exception: Review's render panel is a full
`.surface` card of its own, standing below the strategy panel with the normal
section gap between them (ADR 0144), because Review's two halves — read the
strategy, then render — are two sections, not one attached block. Inside that
card the divider-group discipline stands: no boxes in the box.

---

## 5. Layout

### History density

History is one attached card per render: the clip on the left, its record on
the right (stacked on phones, video beside content from 900px via
`.history-row-grid`), with 16px gutters. No expand
step — the video, identity, facts, votes and actions are all visible
together, so a record can never read as a separate section. A card that has
a clip to play leads with a full-bleed stage in the media column, and its
record opens with the identity summary: stacked, the clip is a contained
320px video; side by side the card splits into two columns that
stand equal height — a capped media column and the record taking the wide
share, per the proportion and equal-height rules below (ADRs 0143/0149) —
and the clip's own geometry is the
flush frame described below, never a letterboxed box. A card with
nothing to play keeps a notice in place of the video, because a blank card
explains nothing.

The summary at the head of the record holds the app name, status, date, the
provenance facts (model, attempt, template and script versions) as chips in
the same header row, the hook and the results line. Under it the record
continues with the joined finished → posted line and the whole-video
verdict, then the two solid sections: Post copy and Plan context, paired
side by side when the card is wide enough for both (a 1080px
card-container breakpoint, ADR 0153) and stacked below it. On a standard
card the feedback block — the posted link and the results fields — is not
in the record at all; it rides in the media column under the Work row.
Deep links scroll to the named
card and, when it still awaits its TikTok link, focus that input. The
preview and the stage padding are custom properties on `.history-card`
(`--history-preview-h`, `--history-stage-pad`).

Every playable clip sits flush in its column: `.history-preview-frame`
spans the media column edge to edge at the Download row's width — no
padding, no width cap, at most the card hairline (`--hairline`) for an
edge; no surround, no corner marks (ADR 0137). The height follows the 9:16
width — and since ADR 0149 the desktop media column is capped at 288px,
so that height lands at about half what the old balanced split produced;
the proportion lives in the column, never in a cap on the frame itself.
Compact without-copy cards shrink the frame to its fixed 135px clip
(`width: max-content`) rather than drawing gutters beside it. Cards with no
playable clip keep their notice, and on a regular card the notice stands in
the finished frame's geometry — flush stage, full-width 9:16 frame
(ADR 0143) — so a generating card already occupies the exact footprint the
clip will fill and nothing resizes when it lands; compact cards keep the
notice in the record instead. The History loading skeleton mirrors the
finished card the same way: two columns, full-size frame placeholder, and
placeholder rows for the Download row, the work row and the feedback block
in the media column, with the summary placeholder at the record's head and
its two section placeholders paired — never a lone phone-shaped box.
At desktop widths the card's two
columns stand equal: the row stretches to its taller side and the record
column fills that height — but its blocks keep their natural 20px rhythm
rather than distributing the leftover space between them, so no filler
gaps open up inside the record and any leftover collects at the column's
foot (ADR 0149, refining 0143). The finished clip's native
controls carry `controlsList="nodownload noremoteplayback"` and
`disablePictureInPicture`, so the browser's three-dots overflow menu has
nothing in it and does not render.

Actions sit under the clip in consequence order: the Download row (with
the quieter icon-only Delete beside it — it never floats over the footage),
then the Work with this render row, Demo + CTA and Remix this plan as a
pair, then — on a standard card — the feedback block: the posted-link
form and, once a link is saved, the views and results fields (ADR 0153).
Retry render joins the record's actions on a failed row.
Related-render links are capped at two per card.

- **Shell:** `AppShell` — fixed collapsible left sidebar (264px / 76px collapsed,
  persisted to `localStorage`) plus a mobile-only sticky top bar with a drawer.
  Live width is published to `--app-sidebar-w` so fixed chrome outside the
  subtree can dodge the panel.
- **Content width:** `AppShell`'s `<main>` owns the outer frame —
  `mx-auto w-full max-w-[1400px] px-4 py-6 md:px-6 md:py-8 lg:px-8`. Every page
  inside the sidebar opens with `PageFrame`, which decides only what sits inside
  that frame. One width, and only one:
  - `default` — the workspace column: 1150px, centred. Studio and editor pages
    spend their room on grids, players and lists, and 1150 is the widest column
    this app reads well at; the cap binds only past ~1480px viewports, so
    smaller windows keep the layout a full-width frame gave them. Create Video,
    Demo + CTA, History, Analytics, App Profile and Profile Detail all sit here
    — one value is what stops the column drifting between pages. The unused
    `narrow` token (1150) collapsed into it: it had become a second name for the
    same value, and a second width only lets pages drift apart again.

  **The masthead text caps one step tighter.** `PageHeader`'s title/lede block
  is `max-w-3xl` (768px ≈ 60-70 characters) inside the column, so a heading
  never stretches a 1150px line; the action slot keeps the column's right edge.

  **The width must not change between two pages a reader moves between**, so a
  page belongs to a family rather than to itself: Brand Setup links to Profile
  Detail, and Profile Detail is where an app's photos live. `PAGE_WIDTH_CLASS`
  is exported so a second container that has to line up with the first reuses
  the exact class string instead of re-typing a pixel value that can drift. A page embedded in another page
  (Asset Library inside Create Video's template step) passes `default`: it is
  inside a card, not a frame.

### Settled shapes (ADR 0141)

Three layout questions the Nov 14 2026 desktop audit reserved for the
founder are decided, and are not open questions for the next audit:

- **Review is one column at every width.** Read-the-plan never becomes a
  two-column layout with a Craft-check rail; the single calm column is
  the chosen feel.
- **The wizard is paged at desktop, stacked below.** At `lg` and up only
  the active step stands, as its own page; below `lg` the canvas stacks
  every step as a section (ADR 0099). One step machine serves both.
- **Analytics is a calm ledger.** Its summary/verdict band grids
  two-across at `lg` and the clip ledger keeps the full width; that is
  its final shape, not a dashboard waiting for density.

### Responsive rules

1. **Every multi-column grid needs a mobile fallback.** Start at
   `grid-cols-1` or `grid-cols-2` and add `sm:` / `md:` / `lg:`. A bare
   `grid-cols-3` is a bug.
2. Comparison layouts stack or drop to 2-up below `md`; the *result* image gets
   the full width (`col-span-2 md:col-span-1`) so the payoff is never a third of
   a phone screen.
3. Horizontal chip rails and filmstrips scroll (`overflow-x-auto`,
   `.no-scrollbar`, `.filmstrip-scroll`) rather than wrapping.
4. Button rows use `flex-wrap` with `min-w-[160px] flex-1` on the primary action.
5. The sidebar becomes a drawer below `lg`.

---

## 6. Components

Build on `frontend/src/components/ui/*` (shadcn). Before hand-rolling anything,
check whether a shared primitive already exists. The living owner list is the
frontend table in [docs/architecture.md](docs/architecture.md); this file owns
how the primitives look, not how many exist. The chrome you will reach for most:

`AppShell` · `Sidebar` · `PageFrame` · `PageHeader` · `IconTile` · `Chip` /
`FactChip` / `FitBadge` · `StatusBadge` · `Disclosure` · `EmptyState` ·
`SectionCard` / `SectionHeading` / `GroupLabel` · `AppPicker` · `VideoVerdict` ·
`PageTransition` · `ErrorBoundary` · `LegalPage` · `GenerationPanel` /
`HookContinuityPanel` · `PostKitSection` · `SelectionPanels` / `ReviewPanels` ·
`OnboardingProvider` · `DemoCtaEditor`

### Button variants

All `<Button>` variants in `components/ui/button.jsx` share the `.btn-studio` system in `index.css` (including the marketing `Landing` page — never hand-roll coral/indigo background overrides at call sites):

| Variant | Appearance | Use |
|---|---|---|
| `accent` / `default` | Indigo bevel (`.btn-bevel-accent`) + 1px top specular rim + `--glow-indigo` | The action a screen commits to — including History's onward Demo + CTA (ADR 0011) |
| `brand` | Dark slate bevel (`.btn-bevel-brand`) + indigo hairline | **Selected** state — an active thumb verdict |
| `outline` / `secondary` | Hairline border + `.btn-bevel-neutral` top rim | Neutral actions |
| `destructive` | Dark slate fill + red label, icon and hover | Actions that cannot be undone |
| `ghost` / `link` | No fill, no sweep (`after:hidden`) | Back links, tertiary |

**No warm fills on buttons.** Coral (`#FE2C55`) filled every primary CTA and
made the commit action the loudest surface on its screen, and `destructive`
painted a solid red button. Both are dark surfaces now: `accent` (indigo) is
how a button says "this performs the action", `brand` is how it says "this one
is selected", and `destructive` keeps the red in the label, the icon and the
hover rather than in the fill — the button still reads as destructive without
shouting across the page. `check-render-smoke.cjs` asserts that no variant, the
shared bevel, or the chip's pressed state paints coral or red. Never hand-roll
`bg-[color:var(--brand-coral)]` or `bg-[color:var(--brand-indigo)]` on a
clickable button — use the variant. Coral stays a badge, landing and artwork
accent, and `--glow-coral` stays with the brand tokens, unused by buttons.

**Sizes (roomy inner spacing):** `default` `h-11 px-5 py-2.5`, `sm` `h-9 px-4 py-1.5`, `lg` `h-[52px] px-10 py-3`, `icon` `h-11 w-11`. Header action rows wrap with `gap-x-3 gap-y-3` so wrapped rows clear by 12px top-to-bottom.

**A `<Button>` never carries a positioning utility.** `.btn-studio` sets `position: relative` in `index.css`, which loads after `@tailwind utilities`; both are single-class rules, so the later one wins and `absolute` on a button is silently dropped — the button lands in normal flow instead of floating. This shipped: a play button meant to sit on the preview frame rendered inside the frame's `overflow-hidden` box and was invisible. Position a wrapper (`<div className="absolute inset-0 flex items-center justify-center">`) and leave the button in it. `check-render-smoke.cjs` fails any `<Button>` whose `className` carries `absolute`.

**Hover & press micro-interaction (`.btn-studio`, softer):**
- Hover lifts `-1px` over `300ms ease-out`, drifts a soft 105° sheen (`::after`, 40% width, 0.10 alpha) across the button in `850ms`, and brightens the top bevel rim with a shadow tighten.
- Text and icons never animate: no `svg`/text transforms anywhere in `.btn-studio` or `.pill-studio`.
- Active press settles to `translateY(0)` with no scale snap.
- Disabled and `prefers-reduced-motion` states suppress the lift and sheen sweep.

### Badge variants

`indigo` and `coral` are tinted chips (`--indigo-10` / `--coral-12` fills) —
accents, not buttons. Plus shadcn's `default` / `secondary` / `destructive` / `outline`.

**One pattern per job.** Step progress is the wizard's own navigable bar in
Create Video (`data-testid="studio-progress-segment-*"`): each segment states its
step's cumulative third, moving to a step walks there, and the pill carries the
label and the pick — never in
position, and the rail's collapsed section headers echo the same state in words.
Generation status uses `StatusBadge`. Don't
hand-roll a second progress model beside these.

Progress is scoped to a single screen's steps, not the whole app pipeline —
cross-page position is conveyed by the sidebar's active nav item. An earlier
four-stage pipeline stepper (find → analyze → swap → video) was specified here
but never imported by anything; the shipped model is the one documented above.

### Score tooltips

The Craft check's eight tiles explain themselves through the shared Radix
tooltip, and every layer of it wears one label style: the metric's title and
the "On this clip" evidence heading both use the shared all-caps tracked
label class (the `.section-heading` format and color), so the title never
reads as body copy. Between them sit two short plain sentences of rubric —
how the score is calculated, at a glance — and nothing else; the weighted
maxima and the scoring are the scorer's (`backend/creative_quality.py`), and
the tooltip's words are the rubric's own, so screen and scorer cannot
disagree (ADRs 0140/0145).

### Voice (read aloud)

Read-aloud controls are the `.pill-studio` icon button (`ListenButton`),
placed on the App Profile surfaces (profile cards and section group bars in
`profileUi.jsx`) and on Brand Setup's field rows; one session-level
`ListenDock`, mounted by `AppShell`, owns transport (pause, stop,
0.75/1/1.25/1.5× rate, persisted). No other card carries a listen control. Speech is built from the data model, never
scraped from the DOM, the controls hide entirely where the browser cannot
speak, and nothing autoplays — the dock exists only while a voice is playing
or an error needs naming. See ADR 0088.

---

## 7. Motion

Library: none — every UI motion is a CSS keyframe in `index.css`
(`rise-settle`, `skeleton-fade`, `shimmer-sweep`, `marquee-x`,
`float-slow`/`float-slower`, `tour-fade`), so
the bundle carries no animation library. The reduced-motion preference is the
browser hook `useReducedMotionPreference` (`lib/reducedMotion.jsx`).

Durations: fast `150ms`, base `220ms`, slow `320ms` for transitions.
Entrances are ONE motion (ADR 0165): `rise-settle` — a 7px rise and a
fade over `300ms` on `cubic-bezier(0.16, 1, 0.3, 1)`. Every entrance
class resolves to it — `page-content-enter` (the primary content when
it mounts, including real content arriving where a skeleton stood),
`route-entry`, `card-enter`, `wizard-section-enter` and
`animate-fade-up`. Skeletons shimmer while real work is pending, never
for an artificial minimum; reduced motion leaves both the skeleton and page
content static. On Analytics the resolve crossfades (ADR 0166): the
skeleton fades out over 250ms on the same ease (`skeleton-fade`) while
the content rises, the two sharing one grid cell so nothing shifts;
reduced motion swaps instantly. Pick switches settle with a soft glide
(Nov 27 2026): the PickSlider's knob and fill ease 180ms to the new stop
and the pick's name fades in with them — only when the slider is not
being dragged (a live drag follows the hand directly) and only under
the no-preference gate; reduced motion keeps the instant snap.
Sections that unlock reveal with the Expand (Nov 28 2026): the
container grows open — a grid-rows 0fr-to-1fr expansion over
520ms on the same ease (`.section-reveal` in `index.css`) — the
body inside fading and rising on `rise-settle` itself (480ms,
~90ms in), and the section wearing one soft indigo border glow
for ~900ms. It fires only on the unlock/open transition, never
on page load or re-renders, and under reduced motion the
section simply appears.
Text-based buttons that run a process pulse while it runs
(Nov 29 2026): the one shared `.text-link-busy` class in
`index.css` — a gentle opacity pulse (`text-link-pulse`,
1.6s ease-in-out, dipping to 0.35) worn by the regenerate
and refresh text links, the rewrite triggers and the
shared Button's link face only while their own process is
in flight; the class leaves with the busy state. Filled
buttons keep their busy sweep, and navigation-only links
get nothing. The animation stands only under the
no-preference gate; the seats are disabled while they
run, so reduced motion leaves the link at its steady
disabled opacity.

**Hard rules:**

1. **Never `transition: all`** — it breaks transforms. Enumerate properties:
   `transition-[transform,box-shadow,border-color]`.
2. **Always honor `prefers-reduced-motion`** — in CSS via the media query or
   the `no-preference` gate around every entrance utility, and in JS via
   `useReducedMotionPreference()` (see `PageTransition`, `EmptyState`,
   `TourOverlay`).
3. Hover = 1–2px lift plus shadow tighten. Entrance = the one
   rise-and-settle (fade + 7px `y`, 300ms).
4. Stagger list entrance with a capped delay on the same keyframe
   (≤70ms steps, capped at 8 items).

---

## 8. Async, empty and error states

- **Skeletons must mirror the real layout** — match the actual aspect ratios and
  rail widths so nothing reflows on load. Never a bare centered spinner.
- Multi-stage work narrates in place — the plan's phase line (`PlanPhaseLine`:
  "Writing the hook…") and the tailoring count — never a bare spinner.
- **Images always degrade gracefully.** When a thumbnail or asset cannot render,
  keep the tile's shape with a placeholder glyph (`ImageOff` in Asset Library)
  rather than collapsing the layout.
- Transient errors → Sonner toast. Job failures → persistent `Alert` with retry.
- Empty states use the shared `EmptyState` component.

---

## 9. Accessibility

- WCAG AA contrast minimum. The 12px floor and the no-opacity-on-small-text
  rule in §3 exist to hold this line.
- Global `:focus-visible` ring (`2px` indigo, `2px` offset) — never remove it.
- `aria-pressed` on toggles/chips, `aria-current="page"` on active nav,
  `aria-label` on every icon-only button, `role="dialog"` + `aria-modal` on drawers.
- Filmstrip frames are real keyboard-navigable `<button>`s.
- Escape closes overlays; drawers close on navigation.

---

## 10. Conventions

- `.jsx` only, no TypeScript.
- Components use **named** exports; pages use **default** exports.
- Toasts via `sonner`. Never hand-roll dropdowns, calendars or toasts — use
  `components/ui/*`.
- Icons from `lucide-react`. **Never emoji as icons.**
- `data-testid` on every interactive and key informational element, kebab-case
  and role-based: `create-nav-link`, `brand-nav-link`, `demo-cta-export`,
  `templates-generate`.
- Duplicated instances of one nav model must not produce duplicate test ids —
  the mobile sidebar prefixes its ids with `mobile-`.
