# AGENTS.md — HookForge (TikTok studio)

Dark-studio web app: FastAPI backend (`backend/`) + CRA frontend (`frontend/src/`).
One render path, single-pass video generation via OpenRouter.

## Commands (run from repo root)

- Backend tests: `python -m pytest backend/ -q` (media cases need ffmpeg/ffprobe
  on PATH; a missing ffmpeg is a setup failure, not a reason to skip).
- Frontend gates: `yarn --cwd frontend run check` (imports, logic, demo-cta draft,
  contrast gate, render smoke, tour targets — not Jest or the build). Focused smoke:
  `SMOKE_ONLY='wizard' node frontend/scripts/check-render-smoke.cjs` — a filter
  that selects zero checks verifies nothing.
- Frontend tests/build: `CI=true yarn --cwd frontend test --watchAll=false` /
  `yarn --cwd frontend build`.
- CI runs both sides for every pull request, and a push to `main` deploys only
  after that revision passes the backend suite, the frontend gates, the frontend
  tests and the frontend build (ADR 0393).
- Match your harness's shell (Git Bash or PowerShell); preserve failure exit
  status when redirecting/piping. In PowerShell chain with `; if ($?) { ... }`.
- Local setup: `README.md`; ownership: `docs/architecture.md`; change/test
  matrix: `CONTRIBUTING.md`; incidents/deploy/rollback: `docs/operations.md`.

## Architecture (ownership map)

- `backend/server.py` — composition root (ADR 0111): includes the domain
  routers, re-exports their helpers, and owns the render lifecycle.
  `_submit_generation` is the ONLY render path; `_studio_identity_references`
  resolves the photo. Keeps the mutable DB config the tests rebind.
- `backend/db.py` + `backend/schema.py` — SQLite/Turso primitives, the
  versioned schema (recorded baseline plus numbered steps, ADR 0120) and the
  jobs-queue claim/lease helpers; `db.py` reads config through a `_server`
  back-reference. Domain
  routers (`routers/brands.py`, `routers/studio.py`, `routers/assets.py`,
  `routers/history.py`, `routers/hook_cta.py`, `routers/post_kit.py`,
  `routers/health.py`, `routers/media.py`) own their endpoints and resolve test-patched `server`
  names at call time via `_cfg`; none may import `server` back (ADR 0111).
- `backend/ai_service.py` — all OpenRouter calls; `VIDEO_MODELS` is the model
  catalog; `generate_video` submits, `describe_provider_refusal` classifies.
  Pure clusters live in `ai_spoken.py` (spoken budgets/trimming/story
  checks), `ai_strategy.py` (strategy normalization), `ai_text.py`
  (HTML→text) and `ai_media.py` (image data URIs) and are re-exported here
  (ADR 0112); the transport + chat flows stay, so the patched
  `_chat_json`/temperature/config names keep resolving on this namespace.
- `backend/angle_policy.py` — pure normalization, source grounding and lexical
  diversity. `backend/template_recommendations.py` — pure fit/shared notes and
  Problem/Promise relevance. `backend/character_policy.py` — pure identity rule:
  the on-screen person is never given a gender, role or pronoun (ADR 0089).
  Same pure contract — no HTTP, AI, auth or persistence imports; `test_architecture.py`
  parametrizes the 5 it imports — for `backend/scene_consistency.py` (ADR 0092 /
  0103 / 0104: `reconcile_scene`; Movement ≥600 is advisory, Props stays a hard
  block), `backend/final_beat.py` (ADR 0093 / 0097: selfie strip; spoken words
  never rewritten), `backend/opening_move.py` (ADR 0090: validate / repair the
  opening move), `backend/angle_scene.py` (ADR 0084), `backend/face_crop.py`
  (YuNet crop + defocus, fallback to the original image), and
  `backend/hook_prompting.py` (extracted prompt builders, re-exported by
  `server.py`). `backend/observability.py` + `backend/routers/health.py` own
  `/api/metrics` — process-local counters, observability only, never a gate.
  Old adapter names are compatibility aliases.
- `backend/video_providers.py` — capability source of truth (limits, identity
  routing, prompt ceilings). Swapping providers is env config, not redesign.
- `backend/generation_planning.py` — prompt assembly + `is_recoverable_error`
  (retry policy). Prompt budget + sacred-script rule live here.
- `frontend/src/components/GenerationPanel.jsx` — the render panel; errors via
  `lib/errorMessage.js`. Its own Generate is the only one that submits: the
  panel registers its ready/flight faces with the page for the wizard's
  sticky bar (restored by ADR 0229, superseding 0218), and the bar's click
  only scrolls to the panel (ADR 0169); the model,
  resolution and render handler live here and nowhere else. Card
  padding/spacing tokens live in `index.css`.
- `frontend/src/demoCta/` — canvas overlay system; `overlays.js` motion is a
  pure function of video time (export matches preview), faces come from
  `OVERLAY_FONTS` (vendored woff2 only). See ADR 0007. The second slot also
  takes an image sequence (ADR 0237): `imageSequence.js` composes its
  frames (each still's picked motion — still by default, ADR 0354 — plus
  crossfade, pure in sequence time) and `imagePlayer.js`
  stands in the append element's place for transport; the export
  synthesizes that segment instead of decoding a track.
- `frontend/src/pages/CreateVideo.jsx` — four-step wizard orchestration:
  App Profile → Audience & template → Review & submit → Demo + CTA (the
  finishing step renders the Demo+CTA editor loader on the project's newest
  finished render; ADR 0121). At desktop widths the wizard stands one step
  at a time, as pages; below, the canvas stacks (ADR 0141). Selection UI lives in
  `components/studio/SelectionPanels.jsx` (the only `AngleSelector`); the Visual
  & audio direction section renders on the Audience & template step, below the
  angle and goal picks (ADR 0220), and its dropdowns and plan-phase narration
  live in `ReviewPanels.jsx`. Project writes stay
  in the page. `pages/wizardDraft.js` owns coupled draft transitions;
  `hooks/useWizardTemplates.js` owns recommendation/tailoring state,
  `hooks/useWizardAngleStep.js` owns the angle-step lifecycle (ADR 0112).
  Other steps navigate to the angle control, not a second selector.
  Review/editor siblings: `components/studio/HookLineEditor.jsx` (spoken-line editor),
  `pages/useWizardDirections.js` (stale-request guard), `pages/PendingSaveCard.jsx` (storage retry),
  `lib/vitals.js` (LCP/INP/CLS, window-exposed, no sink), `lib/recentDraft.js`
  (sidebar draft link), `pages/DemoCtaStudio.jsx` (starts blank ADR 0082).
- `frontend/src/pages/GenerationHistory.jsx` (+ `historyPolling.js`,
  `historyRepair.js`) — confirmed row snapshots, per-row polling that
  never retires a row still awaiting the provider (ADR 0174, extending
  0171's panel rule: failures back off, the row resolves on its own,
  no dead-end state) and durable-save recovery; a stopped browser
  check is not a provider failure.
  The generating skeleton mirrors the finished card. At desktop widths the
  media column is capped (288px) so the clip stands at about half its
  former height and the record takes the freed width; the columns stand
  equal, and the record fills by its natural spacing rhythm, never by
  distributing filler between its blocks (ADR 0149, refining 0143). The
  identity summary rides at the head of the record, not under the clip —
  the media column carries only the stage, Download and Work rows
  (ADR 0150). Post copy and Plan context stand in the record as solid
  sections — always rendered in full, never disclosures (ADR 0151).
  On a full standard card the two sections pair side by side (the
  pair template engages at a 1080px card-container breakpoint) and
  the feedback block rides in the media column under the Work row,
  so a standard card renders no Results & actions disclosure;
  compact cards keep their feedback in the record (ADR 0153). The
  pair is a property of the two slots, not of the kit's presence:
  a finished kit-less render's empty post-copy panel stands in
  the Post copy column beside Plan context (ADR 0184).
  A view toggle switches the list between the full cards and
  compact scan rows (ADR 0159): a scan row carries the hook,
  status and the verdict in the row, mounts the full card when
  opened, and the choice persists via `lib/historyView.js`. In
  Post copy and Plan context the field labels stack above their
  values (`.post-kit-row-stacked`); Plan context carries no listen
  control, and the post kit carries no written-for line.
  `components/PostKitSection.jsx` + `backend/routers/post_kit.py` own post
  kits; routers receive DB functions from `server` and never import it back.
- `backend/feedback.py` — the whole-video verdict bundles and their
  prompt section, plus the posted-performance record math (dated
  snapshots, the craft score frozen at submit) (ADRs 0055/0070/0071,
  0117's record half, 0124).
- Persistence: Turso refuses local SQLite writes on a configured outage
  (ADR 0083). `backend/storage_service.py` + `backend/media_signing.py` own R2
  durability and signed playback — a provider URL is not a durable link, and a
  finished render can still carry `storage_error`.
- Other surfaces: `backend/auth.py` (Clerk; authz stays at HTTP/DB entry
  points), and onboarding tours in `components/onboarding/` +
  `lib/onboarding/tours.js`. The Video Upscaler is removed (ADR 0152); the
  single-segment audio passthrough it shared with the Demo + CTA export
  lives at `frontend/src/demoCta/audio.js` under the export's ownership.
  Schemas: `backend/models.py` owns `STUDIO_EDITABLE_FIELDS` and row
  serialization; `backend/template_library.py` + `backend/recommendation_tags.py`
  own curated vocab / tag matching. Operator tooling — NOT a render path:
  `backend/repair_failed_saves.py`, `backend/recovery_report.py`,
  `backend/live_sample.py`, `backend/mp4_samples.py`, and the Media
  offload (`backend/pipeline.py`, `backend/posters.py`,
  `backend/modal_worker.py`). `_submit_generation` stays the sole submit.
- `frontend/src/pages/Landing.jsx` — the public marketing page. The
  "Everything between idea and posted" grid carries SIX feature cards
  (ADR 0156) — facts, aim, plan, render, demo, results; the templates
  and craft-grade beats fold into the plan card, whose description
  carries all three. Card descriptions sit in a 130–135 char band
  (ADR 0380, superseding ADR 0156's uniform 160), smoke-pinned with
  the six exact titles; titles are short and no
  longer share one length. The hero figure carries the story
  animation (ADRs 0165/0168, refined by 0172/0175/0176/0178) — inside a
  phone frame the process plays across two pages (page one
  types the store link into its field — ADR 0175 restored the
  typing after Kasra saw page one live without it; the field
  is lit with the input-well's focus treatment while the link
  types and "Research my app" rests dimmed until it wakes for its
  click; page two checks off the four video creation steps,
  each check drawing itself in, and carries the only Generate
  the video click; then the finished video is generated in
  page two's own center, between the steps and the button, as
  one framed stage — the filled presenter in her scene as its
  only subject, the play badge seated on her, the progress
  bar filling across its run — the video carries no words at
  all: ADR 0178 deleted its hook lines and its closing line
  outright, as not relevant — and nothing follows it: page two is the last
  page, the loop holds on it assembled, and reduced motion
  rests on it (ADR 0176, which retired the full-screen video
  stage and its separate end card)), pure CSS on one 13s
  clock, the phone carrying depth (weighted shadow, indigo
  glow, glass sheen) and the beats sliding and scaling
  between pages — and the phone's controls mostly mirror the
  app's real UI (ADR 0173): Generate the render panel's accent button,
  a done step the wizard rail's filled check badge, smoke-pinned
  so the mockup follows whenever the real treatments change —
  Research is the one deliberate departure (ADR 0178): the
  mockup's button wears Generate's accent treatment under its
  own shorter "Research my app" label, because the mirrored
  secondary surface read wrong live; the real app's button
  and label are untouched —
  under ADR 0177's placement rule (`.hero-shot`, shown at every
  width — beside the pitch at lg, stacked below the whole pitch
  under it; superseding ADR 0158's hide rule); the How it works
  strip below keeps the five steps. Every
  entrance in the app is the one rise-and-settle (ADR 0165).
- `frontend/src/components/AppPicker.jsx` (`PILL_SELECT_CLASS`) +
  `formControls.js` (`CONTROL_CLASS`) — the shared control skins. Every
  filter control in the app wears the one filter treatment (ADR 0161):
  `.filter-control` in index.css states the rest, hover, focus, open and
  active states, an active filter (a non-default value, a pressed toggle)
  wears the selection indigo via `data-active` / `aria-pressed`, and the
  app picker marks active only in its filter form, never as a page's app
  switcher. Every dropdown in the app is app-drawn
  (`frontend/src/components/AppSelect.jsx`, ADRs 0162/0163): a native
  select's open menu belongs to the browser and ignores the page, so
  the History copy/status/sort dropdowns, the app picker and the
  form-field dropdowns alike (the render panel's model and resolution,
  the camera setup, the direction picks, the Demo + CTA video fit)
  render a button plus the app's own listbox, whose chosen option wears
  the same selection indigo. Form fields are not filters — they keep
  `CONTROL_CLASS` as the button's skin instead of the pill — but they
  draw their menus the same way; no native `<select>` remains.
- Voice: `frontend/src/lib/listen.js` + `ListenDock` (mounted by `AppShell`) —
  browser `speechSynthesis` only (no text leaves the device), text built from
  the data model, never the DOM. See ADR 0088.

## Conventions

- Conventional commits, imperative, with a why-body on non-trivial changes.
- Commit or push only when requested — a push to `main` can deploy production.
- Spacing tokens live in `frontend/src/index.css` (`.surface`, `.inset-panel`);
  never add `p-*` to card JSX. Token changes update `design_guidelines.md`
  same-commit.
- Layout reset (Nov 27 2026, Kasra's order): one title spacing and one equal
  alignment inside containers — group headings carry the same 0.5rem gap below
  them (`.eyebrow` in index.css), section titles take the shared SectionCard
  rhythm, and everything inside a container starts at the container's inset.
  Nothing inside a container is centered; ADR 0381's app-wide centering is
  removed. The `.section-pair` start line and ADR 0364's divider geometry stand.
- Bare sections + direction trio (Nov 27 2026, Kasra's order): HookSnap's
  Choose an app and Render the hook stand bare (`bare` on SectionCard — no
  `.surface` chrome; heading, testid and the ADR 0356 collapse stand
  unchanged), its Place and wardrobe lays Voice, Location and Wardrobe on one
  line in `.section-trio` (the pair mechanism carried to three areas;
  `.section-pair` itself untouched), and the voice pick's long talking-mode
  line is removed whole on both pages (the silent note stays).
- Hook picks as sliders + the Opening pick (Nov 27 2026, Kasra's order): on
  HookSnap only, Tone and Shape render as drag sliders (`picksAsSliders` on
  HookPicksControl; the default pill rendering is unchanged) and a third
  pick, Opening (App's choice / Action / Feeling), joins them in the trio.
  Opening rides the draft as `hook_opening` (migration step 12, closed set
  validated in the update path) into `_hook_steering_block`: "action" opens
  on the verb in motion, "feeling" on the felt sensation, "auto" steers
  nothing — every existing hook rule stands.
- Direction groups as sliders (Nov 27 2026, Kasra's order): HookSnap's trio
  groups wear the same slider (`asSlider` on VoiceModeControl and
  DirectionSelect; Create converted too by the unified spread below) —
  Voice's two choices are the
  stops (the knob rests on the standing mode while no pick stands, ADR
  0361), Location and Wardrobe carry their two standing picks as stops
  (ADR 0365's last-seat rule included), and New options still reveals the
  full set as pills.
- The unified toggle + the saved check (Nov 27 2026, Kasra's order): every
  pick-one-of-a-few control wears the one PickSlider groove — a fixed-width
  track, a dot per stop, the indigo grip-pill knob, a tint fill to the knob,
  and only the current pick's name under it (no stop-names row, no smaller
  duplicate line). It stands on HookSnap (Focus included — the pop-up form
  stands only in the control's unused default rendering), Create's Camera
  setup and direction section, both render panels' resolution (768p still
  the default value), the Demo + CTA editor's five pick groups, and
  History's copy and status filters; the sort stays a dropdown and the
  verdict thumbs stay. A setting's note (the Voice silent note) shows only
  after the user changes that slider this session, never for a standing
  pick. Autosave writes no words anywhere: each completed save fires
  `signalSaved()` and the one green check in the top chrome
  (SaveSavedIndicator) remounts and pulses anew; a failed autosave still
  names itself in the old seats.
- Left defaults + slider explainers (Nov 27 2026, Kasra's order): every toggle
  rests on its left stop by default — a fresh project (both creates) is born
  with the voice on talking, superseding ADR 0248's silent start; a stored
  pick is never rewritten, only the unset state resolves left. Every
  PickSlider carries one brief explainer per stop (`lib/pickExplainers.js`,
  fixed texts 55–65 chars, smoke-pinned), shown only after the user changes
  that slider this session; the silent stop's explainer replaces the long
  silent-voice sentence, and the note that remains on HookSnap is the
  text-to-speech handover alone.
- The pick text's quiet face (Nov 27 2026, Kasra's order): the pick's name
  (`.pick-slider-value`) and its explainer (`.pick-slider-explain`) stand in
  one matched voice everywhere the PickSlider stands — the same 0.875rem
  size, both at regular weight 400 (the name's old bold 600 is gone), the
  name in the foreground tone and the explainer one tone quieter in the
  muted foreground, smoke-pinned in the hook-picks slider check. The
  explainers themselves stay — a toggle like Focus means nothing with no
  word on what it selects.
- Seat explainers, not pick restatements (Nov 27 2026, Kasra's order): the
  five label seats (Location, Wardrobe, environment, backdrop, animation)
  no longer repeat the pick's name — each carries one fixed line in
  `lib/pickExplainers.js` explaining what the seat controls (45–70 chars,
  exact texts smoke-pinned); the label argument is accepted and ignored.
- Demo + CTA library picker + second-clip sequence (Nov 27 2026, Kasra's
  order): both clip slots' add doors open the Assets library pop-up
  (`demoCta/LibraryPicker.jsx`, the pop-scrim portal shell) listing the
  active screen recordings and screenshots as tappable thumbnails. The
  base takes one video pick (replaces; images shown, never pickable);
  the second slot's media model is now one ordered sequence of entries
  (`demoCta/appendSequence.js`) mixing clips and stills — multi-pick in
  the pop-up, reorder by strip drag or arrows, remove from inside the
  pop-up, and per-sequence settings stay per-sequence so a one-entry
  sequence behaves exactly like the old single second clip (one video
  still plays through the real element; stills keep the ADR 0237
  player; mixed runs play and export through per-item segments painted
  as the second clip). Pre-sequence drafts (appendMedia/appendImages)
  migrate to entries at restore. Files dropped on the second clip's
  area insert at the hovered tile's seat and file to the library like
  any device add; sequence rows are named Item 1, Item 2, … with the
  kind carried by the row's icon, never by the slot's name.
- Demo + CTA editor fit (Nov 27 2026, Kasra's order): the preview column
  fits at working heights with no scrollbar of its own — the frame
  spends the column's full leftover height (no 0.75 factor) from a
  176px floor, and `--demo-cta-chrome` budgets the player's real height
  (trim timeline included) instead of the 144px bar it grew from. The
  column and the scrubber strip share one 8px inset, so the seek knob
  and ticks — centred on their percentage — land whole at 0%/100%
  instead of being halved by the player's `overflow-x-clip`. Trim
  tracks wear the `.trim-timeline` density of `.inset-panel`, and the
  second clip's sequence stands as a wrapping row of item tiles.
- Posted link, full-card History, switch glide, HookSnap score (Nov 27
  2026, Kasra's order): the render panel carries the History card's
  verdict + TikTok link section (`components/PostedLinkSection.jsx`)
  directly below the Demo + CTA button — one row of verdict toggles,
  link field and Save link on the same `setVideoVerdict` /
  `setTikTokLink` saves, so a winner reads the same everywhere.
  History is full cards only: the Full/Compact toggle, the compact
  scan rows and their CSS are removed (ADR 0159 superseded;
  `lib/historyView.js` stands orphaned until a deletion round).
  PickSlider switches settle with a 180ms glide on knob and fill,
  gated on not-dragging and on reduced-motion no-preference. HookSnap
  shows Create's Craft card (`components/CraftCheckCard.jsx`, shared)
  beside the hook line; the /hook response scores the hook alone with
  the model evaluator, exactly as the studio single-project GET does.
- History one list + filter row (Nov 27 2026, Kasra's order): the copy
  filter is removed whole — the `copy` URL param is read and written
  nowhere, the two copy sections and their per-side counts are gone,
  and every render the search and server filters leave stands in one
  run of full cards; `hasCopyContext` still drives everything inside
  the cards. The status slider's All statuses stop carries no
  explainer (the line was removed; the other five stand). The top
  filter row holds only the search, the app picker and the sort,
  adjacent in that order; the status slider stays in the secondary
  group, and the More filters button reads active off it alone. The
  unified-toggle note above now covers History's status filter only.
- Second clip add door (Nov 27 2026, Kasra's order): the sequence row
  in the Demo + CTA editor carries item tiles only — the "Add more
  images" tile that stood beside the items is removed, and the Second
  clip's top row (beside "Add another clip") is the only add door.
  The hidden images input stays: the library pop-up's upload door
  drives it.
- Four stops on every setting toggle (Nov 27 2026, Kasra's order):
  every fixed setting PickSlider carries exactly four real choices.
  Shape gains Command (an imperative dare, steered and gate-charged
  like question/statement) and Opening gains Reaction (the hook
  opens on the presenter's facial reaction), both wired through
  the hook generator and the clearer-hook rewrite. Camera gains
  App's choice — resolved per angle at generation by
  `generation_planning.resolve_camera_setup` (the angle's own setup
  wins, else handheld; strategies and generation rows record the
  resolved setup, never the pick) — and Walking (a selfie take
  while the presenter walks, carried through plan, strategy schema
  and prompt); Fixed stays indoor-only exactly as before. Voice
  gains App's choice (talking unless the angle/profile/strategy
  carries a silent direction) and Voiceover: the presenter renders
  silent-lipped and the line is delivered as the video model's own
  native-audio narration over the segment (`generate_audio` forced
  on, a VOICEOVER prompt direction in place of the silence one, a
  plain refusal on a model with no native audio, and the resolved
  mode recorded on the generations row) — the app has no other
  audio path. The Demo + CTA second clip gains Propped: the phone
  rests propped on a surface inside the room scene, painted by the
  shared preview/export painter over the environment plate, with
  the room picker and Phone size standing for it. Every new stop
  carries an explainer in the 55–65 band. The slider track keeps
  its one fixed width, now capped at its seat's width so four
  stops never overflow a narrow seat.
- History sort face (Nov 27 2026, Kasra's order): the sort control
  never wears the active-filter face — picking Most viewed no
  longer flips it into the indigo selected treatment. It keeps the
  one plain toggle face before, during and after any pick; the
  sort's options and behavior are unchanged.
- Voice handover note removed (Nov 27 2026, Kasra's order): the
  TikTok text-to-speech handover line under Voice is gone whole —
  it duplicated what the silent pick already says.
- Location and Wardrobe stand on four (Nov 27 2026, Kasra's
  order): four standing picks by default, superseding ADR 0365's
  two; a saved pick outside the four takes the fourth seat, and
  New options beside each label is unchanged.
- The 3–4 range + Focus in the row (Nov 27 2026, Kasra's order):
  every toggle in the pick area carries three to four selections.
  The Focus slider's standing stops cap at four (App's choice +
  three complete lines; a chosen line takes the fourth seat; the
  pop-up menu keeps the full list), and Focus stands in The
  Hook's pick row as its first group — Focus, Tone, Shape,
  Opening on one line (`.section-trio.section-quad`).
- Voiceover removed (Nov 27 2026, Kasra's order): Voice stands on
  three stops — App's choice / Character talks / Character stays
  silent — superseding the Voiceover stop in the four-stop entry
  above (TikTok itself offers a voiceover). A project stored as
  "voiceover" heals to talking on read and at generation; the
  generations row records the resolved mode.
- Explainer lines removed (Nov 27 2026, Kasra's order): no
  explainer sentence stands under any toggle — the pick's name
  is the whole information. `lib/pickExplainers.js` is deleted
  and the PickSlider renders no explainer; this supersedes the
  explainer lines in the rounds above.
- Unlock reveal (Nov 28 2026, Kasra's order, his pick from a
  live mockup): a section that unlocks grows open — the
  `.section-reveal` grid expansion (520ms, rise-settle's ease),
  the body rising inside it, one indigo glow — on HookSnap's
  collapsed sections and Create's wizard bodies, replacing the
  wizard's plain rise. It fires only on the unlock, armed by
  the founder's first interaction so a page load never
  animates, and reduced motion stills it.
- Focus left stop fixed (Nov 28 2026, Kasra's report): the
  Focus slider's "Let the app choose" ("") could never take
  over a saved line — both draft reducers keyed the pick
  record and the restatement test on truthiness. They key on
  presence now: a "" pick is a real pick, overrides the saved
  line, and its clear saves.
- Spoken-line heading deleted (Nov 28 2026, Kasra's order):
  The hook's spoken-line area loses its "The spoken line"
  heading and the subtitle under it, whole, no replacement.
- Pick icons + info circles (Nov 28 2026, Kasra's order): Tone
  wears a sound wave, Shape an outline shapes glyph, Opening a
  spark; beside each hook pick's title an Info circle shows
  one overview line on hover, focus or tap — on demand only,
  never a standing line under the toggle.
- The hook container shortened (Nov 28 2026, Kasra's order):
  The hook's card covers the four pick groups only; the
  spoken-line area and the generate row stand bare below it
  under the same gate, with the same unlock reveal.
- No white text (Nov 28 2026, Kasra's order): the app's one
  branded text color is the inactive sidebar link's —
  `--muted-foreground` (220 10% 62%) — and `--foreground`,
  `--card-foreground`, `--popover-foreground`,
  `--accent-foreground` and `--secondary-foreground` all stand
  at it, headlines included; no `text-white` stands outside the
  seats `scripts/check-contrast.cjs` names. Held by name there:
  `--primary-foreground` and `--destructive-foreground` keep
  white on their saturated fills, and white text on the light
  indigo fill (`--brand-indigo`) is held seat by seat — the
  branded color measures ~1.8:1 / ~1.7:1 / 1.07:1 on those
  fills and cannot clear the gate's AA floor. Icon glyphs are
  not font color and are untouched.
- Button fills restored (Nov 28 2026, Kasra's order): a later
  fills round deepened the indigo fills so the branded text
  could read on them — Kasra never ordered any fill change
  (his example: the Assets page Upload button changed color).
  Every fill and on-fill word stands back at the state above:
  `--primary` 244 75% 63% and `--destructive` 0 72% 51% with
  white foregrounds, the light `--brand-indigo` seats and the
  Clerk primary button included; an order about text color
  never authorizes changing a fill.
- Hook card height (Nov 28 2026, Kasra's order): The hook's
  card matches Place and wardrobe's exactly — both pick bodies
  carry `.hook-snap-pick-body` (index.css), one shared
  min-height (7.1875rem) from the pick rhythm, from 1024px
  where the trio and quad stand on one line; neither card's
  content is shrunk.
- Base clip & look stands bare (Nov 28 2026, Kasra's order):
  the Demo + CTA editor's Base clip & look section loses its
  container whole (`bare` on its EditorSection) — heading,
  toggle, testid and content insets unchanged, only the card
  face goes; Second clip and every other editor section keep
  their containers. The uploaded clip's row hugs its content:
  the clip's name no longer stands on a flex-1 filler, so no
  blank area stretches to the right of it.
- Pick hint wears the eye (Nov 28 2026, Kasra's ruling):
  the PickInfoHint beside each hook pick's title wears the
  lucide Eye, superseding the info circle in the pick-icons
  entry above — same button, same seat, same one-line
  overviews on hover, focus or tap; the Info glyph stands
  nowhere in the control.
- New options never switches the face (Nov 28 2026, Kasra's
  order): on asSlider surfaces DirectionSelect stays the
  PickSlider through the whole New options flow — the fresh
  set becomes its stops under the standing four-stop rule
  (a current pick outside the four takes the fourth seat),
  and the reveal-to-pills path is gone there; hosts without
  asSlider keep the reveal exactly as before. This
  supersedes the reveal half of the direction-sliders entry
  above.
- Craft check leaves HookSnap (Nov 28 2026, Kasra's order):
  the CraftCheckCard beside the HookSnap hook line is
  removed whole, superseding the Nov 27 2026 entry that
  placed it there. Create's Craft check, the backend
  evaluation and the quality_report payload are untouched.
- Stale focus pick clears instead of failing the save
  (Nov 28 2026, Kasra's live autosave failure): the studio
  PATCH no longer 400s when the incoming hook_focus is a
  line the profile no longer carries — the pick stores as
  cleared and every other field in the patch saves. A pick
  in the current list still saves; an empty pick still
  clears; an ungrounded line is never stored, so it never
  steers.
- Demo + CTA and Post kit hidden until the video (Nov 28
  2026, Kasra's order): on HookSnap both sections render
  only on hookFinished — no card, no heading, no
  placeholder, no blank space before that (the Demo + CTA
  "Render the hook above first" paragraph is removed). In
  the flow of work they appear with the Expand unlock
  reveal (SectionCard's revealOnAppear, armed by the
  page's first interaction); a project that loads finished
  shows them standing, unanimated. The post kit's
  open-on-the-hook rule waits behind the same gate; the
  sections' insides are otherwise unchanged.
- Render the hook loses its title (Nov 28 2026, Kasra's
  order): HookSnap's render section drops its all-caps
  title and icon whole — no replacement; the bare section,
  its collapse and everything inside it stand as before,
  and the region keeps an aria-label.
- Saved check fades out (Nov 28 2026, Kasra's order): the
  top chrome's green check no longer stands forever after a
  save — it pops as before, holds ~2s, then fades out over
  ~600ms (`.save-check-fade` in index.css) and leaves the
  seat empty until the next save, the Google Docs / Notion
  pattern. A save during the hold or fade restarts the
  cycle at full strength; reduced motion skips pop and
  fade alike. Save logic and call sites are untouched.
- HeyGen audio field never sent (Nov 28 2026, Kasra's
  order): the live provider refused `generate_audio` with
  a 400 on talking renders though the listing shows it
  accepted, so `supports_native_audio` stands False on
  heygen-video-1 — the field is never sent and the
  provider applies its own audio handling, the way
  renders worked before. Same model, no switch (Kasra's
  standing rule); the silent pick's explicit false from
  the frontend is untouched.
- Presenter photo actions land on the first click (Nov 28
  2026, Kasra's live report): attach/detach answers carry
  the project's resulting assets and the library hands
  them to the page for adoption on the click
  (`onProjectAssetsChanged`) — the Attached state no
  longer waits on the follow-up project read, which pays
  a model call on HookSnap and fails in silence. Delete
  and archive await their list reload the same way.
- Presenter photo stands flat (Nov 28 2026, Kasra's
  order, approved from a mock): on HookSnap and Create
  the section's own card is the only box — the upload
  panel adds no card, the photo stands as one row under
  a hairline (`flat` on PresenterPhotoControl). Fonts,
  colors, wording and button faces unchanged.
- Template flow reads in decision order (Nov 28 2026,
  Kasra's order, approved from a mock): Create's Visual
  & audio direction section opens with the video goal,
  stands the direction picks under it, and the Generate
  tailored templates button stands last inside the
  section — the goal and direction feed the template,
  so they are picked before it is generated. Placement
  only: toggles, wiring and payload unchanged, and
  tailoring still starts only from the button's click.
- Post kit section removed from HookSnap (Nov 28 2026,
  Kasra's order): the section is off the page entirely —
  no state renders it, and its caption preview (ADR
  0353), the page's kit watch and the tour step went
  with it. Backend behavior unchanged: the kit is still
  written at render completion and History still shows
  it; Demo + CTA's editor keeps its own kit as before.
- Render area unified and cleaned (Nov 28 2026, Kasra's
  order, approved from his mock): the HookSnap render
  area takes the carded sections' inset (.hook-render-
  area: the .surface gutter as inline padding), the
  finished video stands beside the controls
  (.hook-render-layout: preview first in the stack,
  side column from 1024px), the progress bar is a
  rounded pill with the elapsed time in its own pill,
  and the preview is just the video in its frame — the
  platform toggle and zone lines are gone from this
  page only; Create keeps PlatformPreview whole.
- Demo + CTA editor matches mockup v3 (Nov 28 2026,
  Kasra's order, his "Build it like this" on the
  recovered Nov 27 2026 mockup): the player stack is
  transport row directly under the frame, scrubber and
  locked-segments disclosure in that cluster, then the
  two trim cards — one `.inset-panel` face apiece, a
  title row with the kept pill, a pill trim bar, and
  one full-width In/Out row with time chips; the time
  ruler is gone. The transport's mute stays in the row
  (the mockup has no seat for it; no function drops).
  The second clip's sequence stands as one row of short
  tiles inside its section, ending in the dashed add
  tile (superseding the later Nov 27 2026 no-tile
  order); the top row stands as the one other add door,
  and a still's hold and motion controls stand under
  the row. The look controls (Style / Transition /
  Animation) stand in one aligned row in the same card
  face; choices and defaults unchanged.
- Trim targets grow, trim bar quiets (Nov 28 2026,
  Kasra's "get it to 9" order): the In/Out sliders wear
  `.trim-range` — an 8px pill track and a 22px knob —
  with more vertical room in the row, on both trim
  cards; and the pill trim bar is a muted track with
  the indigo shown only across the kept range, computed
  from the same clip window the sliders send, so the
  bar tells the truth about the trim.
- Presenter photo hidden until the hook line (Nov 28
  2026, Kasra's order): on HookSnap the presenter photo
  section renders only once the hook line exists — no
  card, no headline, no collapsed shell, no placeholder
  before that — superseding its ADR 0356 collapse seat
  in the cascade. The gate is the line alone: an
  attached photo does not stand it early (the photo
  stays on the project and the render still opens on
  it). In flow it appears with the unlock reveal
  (revealOnAppear on PresenterPhotoControl, armed by
  the page's first interaction); at first paint with a
  line on file it stands unanimated. Create's section
  is unchanged.
- Silent renders perform, not speak (Nov 28 2026,
  Kasra's report): the prompt builders take the
  resolved voice mode — a silent prompt restates the
  performance as acting (the line is the moment lived;
  gesture, posture and expression carry it; no spoken
  framing, no voice audio rule), superseding the
  server-side tail append of ADR 0246's direction,
  which the model read after every instruction it had
  to override. The no-phone rule covers the whole
  clip: the silent performance section states it, and
  the selfie final beat's guard states it whole-clip
  on every selfie render, talking included. Talking
  prompts are otherwise byte-for-byte what they were;
  the silent section is priced in the builders' fit
  floors, so the 4,090 fit guarantee stands.
- Demo + CTA editor: no inner scroll, no Lock, no frame
  selection (Nov 28 2026, Kasra's round-2 order): neither
  editor column caps or scrolls inside itself — the page
  scrolls, the settings column stands in its flow, the
  preview column sticks, and the frame's height budget
  is re-measured off the real player (472px below xl,
  424px at xl; 140px floor). The Lock controls are gone
  whole (+ Lock, Clear, the locked-segments
  disclosure); stored zoom locks still resolve in
  preview and export, read back on the scrubber strip
  alone. The device frame selection is gone from the
  second clip too; a stored frame pick heals to the
  default at restore.
- App's choice stop removed from every toggle (Nov 28
  2026, Kasra's order): Voice stands on two stops
  (talking / silent), Camera, Shape and Opening on
  three, Tone on three, Focus on its lines alone — no
  toggle offers the app's choice, and every toggle
  opens on its first real pick. A value stored before
  the removal heals on read to the first standing
  pick (the voiceover heal's pattern); the removed
  values no longer save. Generation steers with the
  standing picks: an unpicked or stale focus steers
  with the profile's first complete line, and the
  delegations the dead stop carried (per-angle
  camera, silent-by-direction voice) are gone — only
  an explicit pick steers a render silent or fixed.
- Landing hero round (Nov 29 2026, Kasra's order):
  "Create your first video" is the hero's only button
  (the "See how it works" hero button is removed; the
  #how-it-works section stands). On mobile the
  headline–subtitle–button gaps tighten (mt-4 / mt-6,
  restoring mt-7 / mt-10 from sm), the three points
  under the button stand as one row of equal stacks
  (Check on top, words below, centered; inline face
  from sm), and the headline breathes at
  leading-[1.12] below sm so the gradient span's
  background-clip:text no longer cuts wrapped lines
  (sm:leading-[1.05] stands).
- Hero button wording unified (Nov 29 2026, Kasra's
  order): the hero's and FinalCta's signed-in faces
  read "Create your first video" too — the AuthedOnly
  /create links no longer read "Create Video", so the
  one button reads the same in every auth face. The
  footer's "Create Video" product link is a different
  seat and stands.
- One-object hook rule (Nov 29 2026, Kasra's dictated
  sentence): the shared spoken-line block gains ONE
  OBJECT, VERBS THAT FIT — the middle names a plain
  picturable effort, one object is held from start to
  end, every verb fits it literally, and a middle that
  needs a second read is rewritten inside the same
  generation. The same bullet carries his universal
  structure (the 8.5 pattern): a body signal grounded
  in time, a verb in motion, one object, a live-race
  end — the Tone, Focus, Shape and Opening picks
  modulate it and never break it; the structure wins.
  It rides the block into every prompt that writes a
  hook (HookSnap + bake-off, rewrite, plan + bake-off,
  strategy); no scorer, no new loop. The strategy
  ceiling test moves measured to 52,750.
- Finished hook's one home (Nov 29 2026, Kasra's orders):
  the render area's own finished-video player is removed
  whole — the completed hook stands only in Demo + CTA as
  its base clip. The render area's completed face is a
  done state at full width: Resolution and the Completed
  badge on the top row, one done line, the full bar, the
  three steps in one row, and one action row (re-run,
  Download MP4, model and duration chips); the running
  face is unchanged. The storage alert now names the copy
  standing below in Demo + CTA. The export explainer line
  under the editor is removed. The library pop-up's
  loading face is skeleton tiles only — no header, helper
  line or loading words — and the editor's base clip
  paints its Real Video frame exactly as decoded, with
  the loop's one blur filter staying the floating phone's
  ground shadow.
- Spoken-line area inset (Nov 29 2026, Kasra's order):
  the bare hook-editors area under The Hook's card
  carries the cards' inline inset (.hook-editors-area:
  20px, 28px from 768px — the .surface values, the
  .hook-render-area pattern), so the hook line and its
  Generate row align with the presenter photo row.
  The area stays bare; nothing inside it changes.
- Craft judgment stored on the project (Nov 29 2026,
  Kasra's order): the model craft report is stored on
  the project row under a stamp of the exact inputs it
  judged (migration step 13), written by the generations
  that already pay for it (HookSnap hook, Create plan)
  and by the single-project read's judge-once fallback;
  the read serves the stored report while the words
  stand instead of a live evaluation per open. A failed
  evaluation stores nothing — the deterministic mirror
  stays the fallback and a later read retries. Scores
  for unchanged words are identical.
- Export ready player capped (Nov 29 2026, Kasra's
  order): the Demo + CTA editor's Export ready video
  stands capped at max-w-[300px] and centered instead
  of the column's full width, which made the 9:16
  player tower over its card; the height follows the
  ratio and w-full under the cap shrinks it with the
  column on tablet and phone. The cap is this player's
  alone — the preview stage and every other player
  stand as they were.
- Your week columns share one hover (Nov 29 2026,
  Kasra's order): the landing's Starting from scratch
  card carries the With HookForge card's hover
  treatment (`.surface-interactive` lift +
  `.shimmer-on-hover` light sweep), so both columns
  behave the same on hover. The scratch side's flat
  rest face and the HookForge side's gradient
  hairline wrapper stand — hover behavior only.
- One rounded family (Nov 29 2026, Kasra's order):
  buttons and sections share one rounded-corner
  system — buttons on the shared Button's rounded-xl
  (12px; the sm size's rounded-lg is the same
  --radius), sections on the `.surface` 16px
  (rounded-2xl), asides on 12px, pills full-round.
  The audit found the app already standing on that
  family everywhere but one seat: the marketing
  FinalCta panel's rounded-3xl (24px) now stands at
  rounded-2xl like every other section. Shape only;
  the smoke suite pins the family.
- Hook line 60 cap enforced on HookSnap (Nov 29 2026,
  Kasra's order): generate_hook_line's character budget
  is the spoken budget capped at 60 — Kasra's standing
  hook limit, the Craft rubric's hook ceiling — so a
  61–75 character line the 5-second spoken budget
  (~75) used to pass is charged by the hard gates and
  rewritten inside the generation, never trimmed; the
  prompt, the bake-off and the craft correction hold
  the same number. The word budget already stands at
  the rubric's 12 (5s) / 9 (4s) and does not move.
  Create's plan and every other surface keep their
  budgets.
- Crossed direction pair uncrossed + generation wardrobe
  (Nov 29 2026, Kasra's live bug): a wardrobe pick autosaves
  as visual_direction alone, and the studio save's Location
  mirror treats that as a place edit — the outfit landed in
  the location column, the scene was built crossed (location
  = outfit, wardrobe = the same outfit), the render filmed a
  blank wall in a tight crop, and History showed the outfit
  as LOCATION with no wardrobe anywhere. HookSnap's scene is
  now built and rebound from the uncrossed pair
  (`scene_consistency.uncross_direction_pair`: location holds
  a place, wardrobe an outfit; a plain cross swaps whole, a
  mirrored outfit empties the location seat for the hook
  call's own place, a mirrored place empties the wardrobe
  seat), the submit's plan copy is uncrossed before the
  render guard reads it, and the generations row stores the
  wardrobe beside the location (migration step 14) so
  History's Plan context shows a Wardrobe row whenever the
  render carries one; older rows carry none and show none.
- Primary buttons pill, Archive off the presenter photo, Catchy
  tone, HookSnap runner-ups, Base clip container (Nov 29 2026,
  Kasra's orders): the shared Button's two bluish filled variants
  (default, accent) are full-round at every size — the pill is
  restated in compoundVariants so it stands over the sm/lg size
  radii — and the raw filled primaries match (Clerk's
  formButtonPrimary, the editor's filled transport button, the
  landing mockup's two drawn buttons); brand and destructive
  keep rounded-xl, secondary was already the pill. The presenter
  photo row (the library's embedded usage, HookSnap and Create)
  renders no Archive — Delete stays, and the Assets page keeps
  its Archive untouched. Tone's first stop is Catchy, replacing
  Plain: stops catchy/warm/bold, a stored "plain" heals to
  catchy on read and no longer saves, and generation steers
  catchy by name (a small flip or balance in the wording; no
  tone scorer exists — tone is prompt steering only). HookSnap
  stores the bake-off's top two gate-passing runner-ups on the
  project row (migration step 15, `hook_alternates`) and shows
  them under the hook as "More from this generation": a tap
  swaps through the studio PATCH, which exchanges the lines
  server-side; a hand edit clears them; a swap leaves the
  stored craft report to the read's stamp re-judge, like a
  hand edit. Demo + CTA's Base clip & look wears the same
  `.surface` container as the other four editor sections,
  superseding the Nov 28 2026 bare entry above.
- Wardrobe reads the location (Nov 29 2026, Kasra's order):
  wardrobe options are offered against the picked place, first
  generation and New options alike — no pajamas for an outdoor
  place. The refresh request carries the current location pick
  on wardrobe only; the prompt names the place and holds every
  outfit to it, and `template_library.wardrobe_setting` (the
  home-only classifier beside `location_setting`) filters
  sleepwear and at-home-only options out of the reply when the
  pick classifies outdoor, feeding the endpoint's bounded
  retry and its loud 502. An indoor or unclassified pick
  filters nothing. The static first offer pairs the same way
  (`pair_wardrobe_with_locations`, inside
  `direction_options_for_profile`): home-only wardrobe drops
  only when every offered location classifies outdoor, and
  never if dropping would empty the list.
- Text links pulse while their process runs (Nov 29 2026,
  Kasra's order, the first mockup version after he reversed
  a slower/softer variant): every text-based button that
  runs a process wears the one shared `.text-link-busy`
  pulse (index.css: `text-link-pulse`, 1.6s ease-in-out,
  dipping to opacity 0.35, no-preference gate) while its
  own busy state stands, and stands still the moment the
  output lands. Wired at the shared seats: the ADR 0382
  regenerate links (angles, Shuffle, templates, plan),
  the post kit's Regenerate, HookSnap's Generate a new
  hook, the Focus refresh's two faces (New options and
  Buffet) in HookPicksControl, the DirectionSelect refresh
  (Location and Wardrobe, both pages), the rewrite
  triggers (Suggest a clearer hook, Remake the script)
  and the shared Button's link face on its busy prop.
  Filled buttons keep their sweep; navigation-only links
  get nothing; the seats are disabled while they run, so
  reduced motion leaves a steady disabled opacity.
- HookSnap opening angle, accurate background, further-back
  framing (Nov 29 2026, Kasra's orders): every HookSnap
  generation rolls one of five natural selfie opening angles
  at random (three-quarter left/right, chin turned with eyes
  back, just looked up, straight-on as one of five) in
  `generation_planning.pick_hook_opening_angle`, rolled once
  per build and carried to the starting-shot seat; the shared
  selfie framing — and every Create prompt — is unchanged.
  The hook framing holds the camera a little further out
  (about a metre and a half) and names the tight
  head-and-shoulders close-up as what to avoid; its condensed
  form drops the gesture-room/crop clauses the camera move
  and final beat already carry. The scenery statement names
  the exact selected place as its own real setting, and the
  assembler's Location clip is absolute so the place stands
  whole at every tier; a render whose plan copy lost its
  place takes the guarded strategy scene's place at submit.
  A condensed hook build carries the tightest opening text
  (its two dropped clauses are the ones the hook's sections
  and heading already carry), which is the room that lets
  the new statements stand whole under the 4,090 ceiling.
- HookSnap hooks stay inside the app's coverage (Nov 29 2026,
  Kasra's order): a hook line's pain, moment and object belong to
  the app's coverage as its profile records it — problems,
  outcome statements as linked outcome-plus-feature pairs,
  outcomes, use cases, features, description and the recorded
  usage moments — in the app's own words, its recorded voice
  (tone_voice) and its audience's own phrasing
  (viewer_objections, ideal_customer_profile) included; the
  must-not-show list bounds it from the negative side,
  off-coverage by definition; a bare body signal by itself
  establishes nothing. The rule is
  stated in generate_hook_line's draft prompt, its bake-off
  context and the craft correction, and enforced after them:
  one batched coverage judgment (the craft evaluation's
  machinery, a strict verdict schema) over the winner and the
  runner-ups — a judged off-coverage runner-up is dropped, a
  judged off-coverage winner is charged by name and rewritten
  in a bounded loop, exhaustion raises and nothing is stored.
  A profile recording no coverage stands the judgment down; a
  judge that cannot speak leaves the package standing, logged.
  Create's plan and the hook rewrite are untouched.
- HookSnap's place brings one moving element (Nov 29 2026,
  Kasra's order): beside the real-scene and scene-motion
  statements in `generation_planning`, the scenery assembly adds
  one statement asking for exactly one small element of the
  exact selected place in gentle motion for the whole take —
  the model picks it from the place itself (no catalogue,
  nothing hardcoded), the founder selects nothing, and Create
  prompts are unchanged. The fit floor counts the statement in
  both its forms, and the place name's second slot with it;
  redundant phrases in the sibling statements and their
  condensed forms gave way so the hook's fixed passages
  stand whole together under the 4,090 ceiling.
- Tone pick removed entirely (Nov 30 2026, Kasra's order):
  the Tone slider, its label and its eye hint leave The Hook's
  pick row — Focus, Shape and Opening stand as they were, on
  the plain trio (the quad variant is gone from index.css) —
  and the backend stops steering by tone: no TONE line in
  `_hook_steering_block`, no tone handed to the clearer-hook
  rewrite. The profile's recorded voice is generation's voice
  now (the coverage round). No schema change and no file
  deletions: the tone column stays — on hook rows a write is
  accepted and stored (an old client must not start failing),
  reads back as stored with no heal, and stays out of the
  content keys so it can never bump a version; wizard rows
  keep their free-text plan tone untouched.
- Focus lines stay inside the app's coverage (Nov 30 2026,
  Kasra's order): the hook coverage method now governs the
  outcome lines the Focus pick offers, at both seats that write
  them — `generate_outcome_refresh` and the first research
  (`analyze_app_profile`). The writer's facts carry the five
  fields it never read (tone_voice, viewer_objections,
  ideal_customer_profile, usage_moments, must_not_show as the
  negative bound), the rule is stated to the writer (at the
  research seat as a tie to the fields the same reply records),
  and the finished layer is judged against the coverage before
  it can stand: an off-coverage line is charged by name and
  rewritten in a bounded loop; exhaustion raises, so the
  refresh endpoint 502s and the old set stands, and a research
  run fails its own way. A silent judge leaves the layer as the
  form checks settled it; the direction-options refresh
  (location, wardrobe) is untouched.
- HookSnap render fidelity (Nov 30 2026, Kasra's bug report):
  the selected wardrobe now also stands in the render prompt
  as an exact requirement — name and colour words verbatim,
  this outfit only, clipped absolute at every tier — beside
  the scene lock, whose wardrobe field is absolute too; the
  submit rebind takes the row's current wardrobe with its
  place, so a re-pick after generation reaches the render.
  The no-phone rule states its reason (the camera IS the phone
  recording the take; her hands hold no phone) in the final
  beat and the silent performance, and the moving element is
  fenced to the place itself — never a held object, never a
  phone, camera or device. The hook camera move starts at the
  further distance, sharp from the first frame (the starting
  shot states it), with at most one slight, soft move closer
  ending at a comfortable distance — no pull-back, no zoom or
  focus ramp, never a tight face-filling end — superseding
  ADR 0323's land-close on this surface. Wardrobe suitability
  verified end to end: the GET first offer now pairs wardrobe
  against the final offered locations (after the angle fit and
  fixed-camera filter), as the refresh already did.
- First post-kit caption held to the regenerate's bar (Nov 30
  2026, Kasra's order): the frozen kit written at completion
  and a Regenerate are the same call — one materials loader,
  one generator — so the first attempt's weakness was the
  shared caption instruction, not missing context. The caption
  spec now lives in one builder (`_caption_spec`) interpolated
  by both the kit and the HookSnap caption preview, and it
  carries Kasra's two rules beside the sell-the-watch
  doctrine: the caption is built from THIS clip's own moment
  and chase — the same effort and the same object the hook
  names — and it names the felt moment in words a stranger
  recognizes from their own life, so a cold reader sees why
  the closing question is being asked. The 50–80 band, the
  closing question and the hashtag field stand as before.
- Moment pick on HookSnap (Nov 30 2026, Kasra's own idea):
  HookSnap gains a Moment pick — its own pick beside Location
  in the direction row (the row stands on the quad variant
  again), never merged into Focus or any toggle, and Create
  does not carry it. Its options are the selected app's own
  recorded usage moments (`profile_moment_options`: the
  profile's order, blanks and repeats dropped, four standing),
  shown as complete situation lines on the unified slider —
  the Focus lines' pattern, never the direction labels'
  25-character trim. It rides the project as `hook_moment`
  (migration step 16), saved and cleared under the hook_focus
  rule (an unresolvable line stores as cleared, never a 400),
  and rests on the first standing moment: an unstored or
  stale pick resolves to it at generation
  (`hook_moment_pick`), the Focus heal's shape. New options
  rides the direction refresh with field "moment" — its own
  complete-situation prompt rule, no place filter on the
  reply — and lives in page state merged with the standing
  pick, like the direction refreshes. Steering runs at both
  ends: the steering block names the picked moment as the
  generation's situation, the coverage block and its judgment
  state it as coverage by definition, the hook strategy's
  scene freezes it beside the place and the wardrobe (a
  STRATEGY_SCENE_FIELDS field, so it survives normalization),
  the submit rebinds it from the row's current pick, and the
  render prompt states it as an exact requirement at every
  tier, counted in the fit floor with its length in
  hook_extra. A pick test proves moment A and moment B each
  change the draft prompt and the render prompt
  (backend/test_hook_moment_pick.py).
- Assets bulk delete (Nov 30 2026, Kasra's order): the
  standalone Assets page gains select mode — a Select button
  turns on a checkbox on every tile (photos and videos alike),
  a tile click ticks it, and one Delete selected removes the
  ticked items after one confirm that names the count and
  states it cannot be undone. The embedded presenter sections
  and the library picker carry no select mode. Backend:
  POST /assets/bulk-delete loops single delete's own helper
  (`_delete_one_asset`, factored out of the DELETE endpoint
  unchanged at that time), so ownership, the in-use rule (draft use
  warns; ADR 0385 blocks deletion of a running render's backdrop)
  and file
  cleanup (row, local file, R2 object) match item for item;
  one bad id fails that item alone with single delete's
  reason, and an empty selection is refused whole.
- Significant trade-offs add or supersede a record in `docs/adr/` same-commit
  (see `docs/adr/README.md` for the rules).
- Fail loudly, never silently: no fallback model, no invented lookalike, no
  generic take. A refusal must name the next step. A gate that cannot
  act names what's missing in words instead of dying silently — in the
  wizard, the rail segments and the sticky bar do the navigating (ADR 0229).
- No claim-safety system exists (ADR 0119): wording is never checked,
  reported on, or refused anywhere in the app; the angle's bounded-by lines
  are prompt guidance for the generator only, never a gate on a result.
- The strategy drift gate diffs raw values only (ADRs 0142/0146): the
  frontend helper (`frontend/src/lib/strategyStaleness.js`) mirrors the
  server diff over the payload's `direction_saved` — the saved direction
  before any display transform — and the two sides must never disagree.
  `_public_project`'s location display transforms (scene fill, object-clause
  strip, fragment repair) must never feed a comparison.
- A claimed persist execution is bounded (ADR 0148): every path (detached,
  inline, startup drain) executes through `_execute_claimed_persist_job`,
  which runs under `_PERSIST_EXECUTION_LIMIT_SECONDS` (1800). A bound-expired
  save fails its job through the ordinary bookkeeping and lands on the row
  as a named `storage_error` — completed, retry offered — never an eternal
  `generating`. The detached heartbeat extends the lease only inside the
  bound; it protects a slow save, it cannot keep a hung one alive.
- The wizard's sticky bar is back (ADR 0229, superseding 0218 and
  restoring the bar rules of 0144/0147/0169): the rail segments and
  the bar own step navigation, and each section's own buttons own its
  actions — nothing inside a section jumps the user to another step
  (gap panels name the gap in words instead). The render panel's
  Generate, beside the model and resolution, is the only button that
  submits: the bar wears its face on the render half but its click
  only scrolls (ADR 0169), the Review halves switch by their own
  tabs, and a render in flight is narrated by the panel and the bar's
  registered flight face alike. The strategy and render panels
  register their bar actions with the page; the finish step carries
  no Back arrow (ADR 0217), and the bar stands down there over a
  finished render.
- The craft scorer (`backend/creative_quality.py`) rewards first person and
  penalizes only diary framing; the story arc ends open, the demo completes
  it, and the cover text is scored with the hook (ADR 0145). Since ADR 0312
  the rendered report is the text model evaluating the pair against this
  checklist's own rubric (dimensions, cues, reachable caps); the
  deterministic scorer is the fallback and still serves list/mutation
  payloads and generation's internal comparisons. Generation
  prompts follow the same doctrine — 'I' is the goal, never a ration. The
  plan drafts `cover_text` to the shared cover best-practice rules; Review
  shows it as plain text and regenerates it only as a suggestion the founder
  accepts — never auto-saved, never hand-edited in place — and the post kit
  ships the accepted cover verbatim. Generated text wears one highlight,
  never a box (ADR 0258, superseding the cover frame of ADRs 0186/0191):
  the hook and script fields beside it stand in `.generated-highlight-field`
  (index.css, token `--generated-highlight`) around the unchanged fields,
  so the spoken words read as finished lines, and the same wash
  (`.generated-highlight`) backs every generated output — the post kit's
  caption and cover, Review's cover value, suggestion previews, History's
  demo brief and the legacy kit's texts. The highlight family carries no
  quotation marks and shows nothing on click (ADR 0191's rules, carried
  over), and the demo brief stands in the same wash; History's own hook
  (the card's title) and Plan context's picked facts stay plain text.
  The wash stands only where words are (ADR 0264): the field seats
  render only for a non-blank value (an empty field is a plain field,
  placeholders never earn the wash), the highlight hugs its text
  (fit-content; the hook seat shrink-wraps), and the wash merges in
  half a second after the words land — a background-only fade on the
  same signature ease, declared only inside the reduced-motion
  no-preference gate.
- Settled layout decisions are not open questions (ADR 0141): Review stays
  one column at every width, Analytics stays a calm ledger (its Clip
  results and Renders cards stand at one height, its Clip results read
  as stacked entries whose short fields never wrap (ADR 0209), Renders per week reads as one row per week with a dot per
  render under a plain busiest-week sentence, and the expanded Clip
  results ledger scrolls inside its bound rather than growing the
  pair, ADRs 0159/0160; Clip results stands open and never collapses,
  and the Analytics skeleton fades into the content it gives way to,
  ADR 0166),
  and the wizard is paged at desktop widths, stacked below. Render progress is narrated in
  words with an elapsed clock — never a staged percentage (ADR 0140) —
  and its three stages name the real backend phase (ADR 0170):
  'submitted' is "Sending your approved script", 'generating' is
  "Rendering your hook + story", and 'generating' with the row's
  persist_in_flight flag set is "Saving your finished video"; the
  checklist alone carries them (no header line, no headline stage
  line, the timer beside the bar).
- Feedback learning is one verdict on the whole video (ADR 0124): a single
  thumbs up or down per finished video on its History card, with the whole
  bundle (spoken words, post kit, opening visual, audio identity) frozen
  at verdict time — that bundle is the only signal that steers the plan
  and strategy prompts, fits the goals (ADR 0126), and ranks the templates
  (ADR 0127: the scorer reads verdict bundles only, and the presented set
  prefers structurally distinct templates). The plan's hook must carry the
  certified outcome's key terms, enforced in the editorial loop (ADR 0127).
  Per-element ratings were removed because neither
  the founder nor TikTok can attribute a posted result to one element of
  the video; do not reintroduce them. Posted snapshots and the craft
  score frozen at submit are the record (ADR 0117), never steering.
- Review autosave is a validated server write; the Demo + CTA editing document
  is browser-local — never call browser storage a cloud backup.
- The render panels and both finishing steps read a project's latest
  **provider render**, never the Demo + CTA export filed beside it
  (`exclude_segment_role=demo_cta` on `GET /generations`, ADR 0388);
  exports stay in History.
- A library upload of 8 MB or less is one request; past that the browser
  sends parts under one upload id and the server joins them before the
  single store path (ADR 0389). The Assets page states the 200 MB cap and
  refuses a larger file before uploading.
- A page with unsaved edits saves them when it is left: App Profile, Create
  and HookSnap flush on unmount, and ask before a tab close while edits are
  unsaved (`useUnsavedChangesGuard`, ADR 0390).
- A profile read answers only for the newest request: the Assets list and the
  App Profile page drop an answer for an app the founder has already left
  (ADR 0391).
- The sign-in gate carries the destination it interrupted
  (`/sign-in?redirect=…`, validated to this origin by `lib/authRedirect.js`),
  and an address that matches no app route renders the not-found page
  (ADR 0392).
- One logical change per commit. A behavior or default change is an explicit
  product decision named in the message, never bundled inside a fix; copy
  sync rides in its own commit so behavior stays reviewable and revertable.
- Red before green: a behavior fix ships with a regression check that fails
  without it. Suites staying green proves nothing changed, not that the new
  behavior works.
- Wizard subtitles carry `data-subtitle`, stay `text-sm` and 55–60 chars,
  enforced by the smoke suite. Loading indicators narrate fresh work and
  unmount on settle *and* error; lists arrive staggered, collapsing to
  instant under reduced motion.
- `memory/` is an empty stub, not a system. `memory/PRD.md` is the historical
  Unified Location spec (ADR 0090), implemented. `test_reports/` holds committed
  review evidence; scratch logs stay untracked.

## Before changing provider behavior

Read `docs/adr/README.md` first. Three hundred and ninety-four decisions (0001–0394; two
share the number 0263, written in parallel on Nov 21–22 2026) now
exist; `docs/adr/README.md` index is the source of truth if this line drifts.
the submit-path canon is 0001–0006 (identity, temperature, single-pass, prompt
ceilings, Grok retirement, no silent fallback), joined by 0053 (generation
orbit), 0061 (429 is throttling), 0063–0064 (camera setups, conflicts refused
pre-render), 0083 (database durability), 0090 (Location is the single source
of truth; the hook opens on a visible move), 0187 (the opening movement
enacts the story, rapid and mid-motion, on this video's own channel —
hand, face, mouth, body or camera — and the close carries the opening's
energy), 0092 (Render & result scene
fields agree — fix or block) and 0097 (a selfie never shows a phone, a reach
toward the lens, or a second free hand); 0099 stacks the wizard as one canvas.
Post kits follow 0100 as amended by 0139: the model proposes a 12–15
hashtag candidate pool, post counts are researched best-effort
(`backend/hashtag_volume.py`, cached 7 days), and exactly five are selected
by size — about three at 10k–50k posts and two at 100k–500k, never
million-plus, never bait; a lookup outage falls back to the pool's first
five on wording alone, so a kit never breaks.
`provider_capabilities.py` compares
the catalog to OpenRouter's live listing at boot as a warning only — never a
gate. Frontend design constraints live in `design_guidelines.md`.
- Location New options takes over (Nov 30 2026, Kasra's
  order, his pick of the recommended behaviour): a Location
  refresh's fresh set becomes the slider's stops in its
  returned order, the pick moves to the first fresh option
  through the manual pick's own path (pickScenePart → the
  draft's edit-field, so it autosaves like any pick), and an
  old pick the fresh set does not carry survives on the last
  seat, displacing the fourth fresh option — the standing
  last-seat rule, never a five-stop shape. The old merge
  (current pick placed first, the rest sliced off at four)
  made a successful refresh leave the face identical; it
  stands unchanged for Wardrobe and every other field. A
  refresh guard in useWizardDirections names the moved pick
  for the one derivation the refreshed list triggers, so the
  saved-text match cannot restore the old pick (which the
  list still carries, on the last seat) before the pick's
  own save lands.
- Text cover export + the Moment as its source (Nov 30 2026,
  Kasra's orders): Export Ready carries one Download cover
  button beside the video Download — the cover is built in
  the browser at click time from the finished video the card
  holds (no re-export, no render, no model call): candidate
  frames just past the burned-in hook window are scored by a
  luma Laplacian heuristic on a scratch canvas, the sharpest
  is painted at 1080x1920, and the cover text goes over it
  through the editor's own hook painter at its settled state,
  centred at 70% of the frame height, downloaded as the
  video's export name plus "-cover.png". The text is the
  cover as it stands — the saved kit's cover first, else the
  project's own cover_text (one project read on mount); with
  none standing, the button delivers the plain sharp frame.
  On the HookSnap surface the kit's cover is built from the
  picked Moment: generate_post_kit resolves the pick with
  hook_moment_pick (stored pick, else first standing) and,
  only there and only when no approved cover stands, adds a
  COVER FROM THE MOMENT block directing a sharpened rewrite
  — the moment is the source, never the copy: never word for
  word, never a truncation, inside the standing 3-5 word /
  30-35 character band, still judged by _cover_text_issues.
  Create's cover generation is byte-identical (the surface
  gate), and the kit loader now hands over surface and
  hook_moment beside the fields it already read.
- Result rename, direction takeovers, the Moment pick fix and
  moment length (Nov 30 2026, Kasra's orders): the Focus pick
  is renamed Result — every label the founder reads (group
  heading, pop-up title and list, slider aria name, hint
  label) says Result; hook_focus, the testids and internal
  names are unchanged. Wardrobe's New options takes over like
  Location's (fresh set stands, first fresh becomes the pick
  through the manual path, old pick on the last seat), with
  the refresh guard generalized to cover it — the saved visual
  direction's derivation had the same restore risk as
  Location's. The Moment toggle's revert is fixed at its root:
  a moment refresh now writes its fresh set onto the profile
  as the recorded usage moments (the outcome refresh's shape),
  returning the standing set with the current pick on the last
  seat, and HookSnap's pick moves to the first fresh moment —
  before the write, refreshed moments were never the profile's,
  so the studio PATCH stored every refreshed pick as cleared
  and the pick fell back to the first standing moment.
  Recorded moments below the standing four stay on the profile
  as facts. Generated moments are capped at 60 characters at
  both seats: the refresh brief and the research drafting
  rules carry the cap, the refresh endpoint drops an over-cap
  reply into its bounded retry like every field's
  rule-breakers, and research drops one at acceptance beside
  the outcomes filter — dropped whole, never clipped. Stored
  profile moments are not rewritten.
- History bulk delete (Nov 30 2026, Kasra's order): History
  takes the Assets select-mode pattern whole — a Select button
  in the count row that heads the list; in the mode every card
  carries a checkbox in its Download row, a click on the card
  ticks it and a click on any of the card's own controls never
  does, and picked cards wear the indigo ring; one Delete
  selected removes the ticked renders after one confirm naming
  the count and carrying single delete's consequence (the
  picked renders, their video files and post copy go; project
  plans stay untouched). The bulk endpoint loops single
  delete's factored helper, so a render's row, its
  video_assets and video_verdicts rows, its R2 video and
  poster and its local files go item for item, while the
  project it came from and the dated performance snapshots
  are spared; one bad id fails alone with single delete's
  reason, and an empty selection is refused whole. A partial
  failure keeps the failed cards standing and names the count
  and the reasons above the list.
- Presenter usage line shortened (Nov 30 2026, Kasra's order,
  shorten-or-remove delegated): in the presenter photo section
  (the embedded AssetLibrary usage, HookSnap and Create alike)
  the line under the photo's uploaded date now reads as the
  count alone — "Used in N projects" — because each name it
  appended is a project's whole hook line, so a much-used photo
  ran off the row and was cut mid-word. The count is the fact
  the section needs; the names still stand on the Assets page's
  rows and drive the delete warning, which reads used_in
  directly. Two smoke pins hold the count-only reading on both
  pages.
- "Generating video" busy wording (Nov 30 2026, Kasra's order):
  the HookSnap render CTA's busy face reads "Generating video"
  — it renders the video, and the wait he sat through said
  "Generating hook". The Play icon stands in both faces, as it
  already did. The line-writing button's "Writing the hook"
  busy face is a different seat and stands.
- The cover words stand in Export Ready (Nov 30 2026, Kasra's
  fault report): the Export ready card carries a "Cover text"
  line under its download row naming what the cover button
  will paint — the same resolved text the cover build uses
  (the kit's cover first, else the project's own). With none
  standing the line says the cover downloads as the plain
  frame. Display only; the kit section below owns the copy.
- The editor's two columns share one height (Nov 30 2026,
  Kasra's order, both states approved from mockups): the
  Demo + CTA grid stretches both columns to the row's height
  and each column is a flex column filling it. While editing,
  the preview stage grows to fill its column — the frame is
  the largest 9:16 the stage holds, measured in container
  units against the stage as a size container — and the
  transport row and trim card close the column's foot. After
  export, the settings column's End Card section anchors at
  its foot (mt-auto), so the Your looks block at its tail ends
  on the same line as the Export ready column. The Nov 28
  2026 sticky seat and viewport height budget are gone whole:
  a column that matches its neighbour's height cannot also be
  the viewport's. No inner scroll returns; below lg the panel
  stacks as before on the frame's 52vh width token.
- Page-load bundle (Nov 30 2026, Kasra's orders): every lazy
  page's chunk fallback now mirrors its own page — the generic
  three-block PageLoading is gone, and components/
  PageSkeletons.jsx stands each page in its PageFrame column
  (the width strings imported, not re-typed) with its masthead,
  first sections and arrangement in the shapes the pages' own
  data-loading skeletons already use, so chunk load and data
  load read as one shape and nothing jumps. EditorLoading and
  the pages' internal skeletons are untouched. Deep-link loads
  fire together: HookSnap's and Create's project reads name
  their project outright, so they start beside the profile list
  instead of queueing behind it (a guard catch keeps a project
  failure from surfacing unhandled when the list fails first;
  the visible errors are unchanged). Create's angles read still
  waits for the project — it reads the draft's profile and
  camera setup — and the reads keyed on a resolved id (HookSnap's
  drafts and profile detail, Assets' list, Analytics' scoped
  reads) stay sequential for the same reason. The wizard's step
  reveal is off the loading path: the step the load lands on
  primes the glow/grow pair without firing it and stands bare at
  first paint, like HookSnap's sections; only a step change
  after the settle reveals.
- Location gains "App chooses" and syncs to the Moment (Nov 30
  2026, Kasra's orders): HookSnap's Location stands on exactly
  four stops with "App chooses" first — a deliberate
  Location-only exception to the App's choice removal; Create's
  Location gets no such stop. The pick rides the project as
  `hook_location_pick` (migration step 17), stored verbatim like
  the Moment pick, and rests on "App chooses". Under it the
  place derives from the picked Moment: at hook generation the
  hook call's own place (split to its bare place) wins, with a
  deterministic derivation over the profile's offered locations
  as the standing fallback; at submit the frozen derived place
  stands while its Moment stands, and a Moment change
  re-qualifies it. A manual pick is qualified by the Moment's
  own time/situation phrase in the scene, the stored location
  and the slider's label alike ("Balcony chair" under a night
  Moment reads "Balcony chair at night"); a Moment carrying no
  such phrase leaves the place plain. A Location refresh under
  "App chooses" refreshes the offered places without moving the
  pick; under a manual pick the takeover stands at a
  three-real-seat budget.
- History round (Nov 30 2026, Kasra's orders): a card's clip
  source attaches only when the card nears the viewport — the
  poster stands in the frame from the first render, a press on
  the frame attaches too, and preload="none" still keeps the
  file for Play — because fifty mounted cards attaching at once
  flooded the page's first paint. The Plan context / Post copy
  pair fills one height inside the boxes too: both sections are
  flex columns whose content areas grow to the foot. Plan
  context closes with a Goal line — the plan's stored objective
  read through OBJECTIVE_OUTCOMES, carried on the list payload
  as `goal`; no stored objective, no line.
- Add an app door (Dec 1 2026, Kasra's order): the Profile
  header carries an "Add an app" button beside the app picker,
  standing at every profile count — the picker hides at one
  profile, which is exactly when a second app gets added. The
  door lands the research flow in a new-app state (?add=1):
  blank box, the open profile never loaded into the page, and
  a line at the box saying the open app's profile stays
  exactly as it is. The ordinary page's box states it belongs
  to the app that is open and points at the door. Research
  itself is unchanged — it always did fork a separate draft.
- Refresh variety (Dec 1 2026, Kasra's order): a New options
  refresh never re-offers what was already shown. The pages
  accumulate each field's shown options and Result's shown
  lines for the session and send the whole history as the
  avoid list (Moment refreshes also union the profile's
  recorded moments server-side; Result's current layer stays
  allowed to stand again). The briefs require a spread across
  kinds per field, and a deterministic near-duplicate guard
  re-asks inside the same refresh when a reply rewords a
  shown option or a sibling — a set that cannot stand clean
  fails loudly like any failed refresh.
- History kind filter (Dec 1 2026, Kasra's order, mock 2 of
  three — filter only, no badges): the secondary filters group
  gains a kind slider beside the status slider (All videos /
  Renders / Demo + CTA exports), separating the plain renders
  from the Demo + CTA exports that reuse the same first clip
  and hook. The kind is the row's segment_role, already on
  the list payload; the filter is a `kind` URL param applied
  client-side into the same visible set the search feeds, so
  it composes with search, app, status and sort, and Select
  mode's count and pruning follow the filtered set. More
  filters reads active off either secondary filter. An empty
  kind names itself in the no-rows line.
- Talking renders speak; two arms only (Dec 1 2026, Kasra's
  report): a HookSnap render with Voice on "Character talks"
  came out silent — the pick, the submit resolution and the
  audio path all carried talking faithfully, but a talking
  prompt's speech direction was scattered labels and one
  clause while the silent prompt carries a headed performance
  block, so the model performed the physical acting and
  dropped the speech. A talking build now carries a headed
  TALKING PERFORMANCE block at the silent block's seat in both
  builders (every tier of the segment builder; the single-pass
  fallback's tightest tier gives way, ADR 0327's precedent),
  superseding the Nov 28 2026 entry's "Talking prompts are
  otherwise byte-for-byte what they were". The same render
  showed three hands: a hook build's prompt now also carries
  a TWO ARMS ONLY rule beside its framing (exactly two arms;
  at most one hand to her head, face or hair; the other arm
  is the camera arm, low and out of frame) at the condensed
  and tightest tiers. Create takes the shared framing, not
  the hook framing that is the rule's seat, and does not
  carry it. The tightest tier pays for both statements from
  its own redundancy (the opening's voice clause, the shared
  and fixed framings' tightest forms, the hook framing's
  face-fill sentence, the hook move's manner adverbs, the
  final beat's split-second hold) — every standing pin on
  the full and condensed forms holds.
- Script shift stands as its own sentence (Dec 1 2026, Kasra's
  order): rated scripts kept losing ground at the emotional
  shift — merged into the final sentence in one, absent in
  two — so the script arc now states the ending as a hard
  two-sentence structure everywhere it is written: the
  second-to-last sentence carries one concrete felt change
  alone, and the last sentence carries only the open wonder
  the demo answers (ADR 0311/0348 stand). A model judge
  (`_judge_script_shift`, the coverage judge's contract —
  silent judge means the script stands) enforces it in the
  plan generation and in the whole-script remake, each in a
  bounded correction loop that fails loudly on exhaustion;
  the strategy seat carries the instruction only, since
  wording never fails a strategy draft. The deterministic
  checklist cannot carry the rule — its resolution cues
  collide with the judged shapes — so it contributes only
  the sentence split the judge reads. Each script
  generation also receives the profile's most recent judged
  scripts with the exact loss each one dropped
  (`recent_script_lessons`, read off the stored model craft
  report under its stamp; unjudged or stale rows are simply
  absent), steering the script only, never the hook line.
- Exported settings column stacks naturally (Dec 1 2026,
  Kasra's order): the Nov 30 2026 shared-height round filled
  the settings column (flex-1) and bottom-anchored its last
  section, the End Card, with mt-auto so both columns ended on
  one line after export. In the Create wizard the exported
  preview column runs far taller (Export ready plus the post
  kit), so the anchor left a long dead stretch mid-column.
  The fill and the anchor are gone: the settings column takes
  its natural height in every state, the End Card follows
  Story Text in plain flow, and free height lands below the
  last section. The editing half stands untouched — the
  preview stage still grows so transport and trim close the
  preview column's foot. One editor component serves both
  seats (Create wizard and HookSnap), so both take the fix.
- Cover text controls (Dec 1 2026, Kasra's order): the
  Download cover image's painted words carry their own
  standing picks — coverFont, coverAccent, coverScale in
  useOverlayTaste, beside the caption/CTA taste — set from
  controls standing with the Cover text line in the Export
  ready card, reusing the text sections' own components
  (the OVERLAY_FONTS tiles, the AccentPicker swatches, the
  overlay size slider and its presets). The picks govern
  the downloaded cover alone: downloadCover reads them,
  the video's on-screen overlays never do, and the shared
  textStyle treatment still applies. Until a cover pick
  is stored, each one starts from the hook's standing
  value, so an untouched project downloads the identical
  cover it did before. The picks ride both standing paths:
  the remembered overlay taste and the edit snapshot /
  restoreEdit setters (draft parity pins the pair). The
  frame choice and the cover text itself are unchanged,
  and the picks stand outside the saved looks — a look is
  the clip's styling, the cover is a download.
- Desktop closing beat (Dec 1 2026, Kasra's order): a
  fixed-camera Create render for a NON-mobile profile ends
  at a computer, not a phone — she walks to it and sits
  down, hands at the keyboard, in place of the phone
  handoff, at all three prompt tiers, in the header's end
  line, and in the single-pass fallback's ending clause;
  each desktop form is no longer than the phone form it
  replaces, so the fixed floors do not move. The kind comes from the
  research extraction itself (`profile_platform.py`, pure):
  store URLs / read store sources / mobile platforms are
  mobile, desktop-only extracted platforms are desktop, a
  bare website cannot tell and keeps the phone ending.
  Research writes `platform_kind` (migration: baseline +
  ALTER list) from those facts — it is not an editable
  field — and profiles researched earlier heal at read
  from their stored facts. Mobile, unknown, non-fixed and
  every HookSnap prompt stay byte-identical.
- Demo backdrop for Create (Dec 2 2026, Kasra's order):
  a Backdrop pick beside Voice — the place behind her
  (default; everything byte-for-byte as before) or the
  demo behind her. Demo mode renders against a flat
  MAGENTA screen (the prompt's WHERE section is swapped
  for the magenta statement at every tier, priced into
  the floors; green/blue are wardrobe colours, magenta
  is in no wardrobe list), the demo is picked BEFORE
  the render from the app's screen recordings, and at
  persist the presenter is cut out with Robust Video
  Matting (`backend/matting.py`, vendored ONNX model)
  and composited over the demo at the picked size,
  position and fit (`overlays.composite_over_demo`).
  Picks ride migration step 18 (project columns +
  generations freeze at submit, closed sets in the
  studio PATCH); before spending, ADR 0385 verifies that the chosen
  recording decodes and protects it from library deletion while the
  render is active. Wardrobe steering drops the
  pink/magenta family while the demo stands. A failed
  composite or cutout gate refuses delivery like the
  blur gate — the uncut magenta clip is never a
  fallback. HookSnap: no changes anywhere.
- Direction row on one line (Dec 2 2026, Kasra's order):
  Create's five direction groups — Camera setup, Voice,
  Backdrop, Location and Wardrobe — stand in one row of
  five equal columns (.section-trio.section-quint, the
  trio mechanism's five-column spelling; stacked with
  hairlines below 1024px, as the pairs stacked). The
  picks, their wiring and their order are unchanged;
  the Backdrop demo controls keep the section's full
  width under the row instead of squeezing into the
  Backdrop column. HookSnap: no changes anywhere.
- Angle titles land clean (Dec 2 2026, Kasra's order):
  a label is a finished, grammatical phrase carrying
  at most ONE time grounding — "A Name For Today
  Tonight" (today + tonight) is the witnessed failure.
  The prompt's label rule states it, and the
  deterministic `stacked_time_grounding_titles` check
  in angle_policy convicts two or more time words in
  one title (whole tokens; one grounding or none
  stands) inside generate_content_angles' standing
  one-correction loop — a title that survives the
  correction fails the generation loudly, never ships.
- Direction section simplified (Dec 2 2026, Kasra's
  orders): Camera setup stands on two stops — Walking
  is removed; `CAMERA_SETUPS` drops it, so
  `resolve_camera_setup` heals a stored walking pick
  to handheld everywhere downstream, the project read
  heals it the same way, and the PATCH refuses it like
  any unstanding value (the walking strategy/prompt
  machinery stands for legacy records). The Backdrop
  pick's face is one on/off switch — off is the place
  behind her ("place"), on the demo ("demo"); storage,
  validation and the render/composite path are as the
  demo-backdrop entry left them. The Presenter size,
  Presenter position and Demo fit picks are removed
  whole (Kasra's reversal: the founder cannot preview
  what a pick would look like) — the submit freezes
  and the composite resolves the built-in defaults
  (medium / bottom_right / fill) regardless of any
  stored value; the three fields follow the Tone
  precedent — columns, PATCH surface and serializer
  heals stay, accepted and stored, never read for the
  composite. The in-section Generate tailored
  templates button is removed; the wizard's sticky bar
  carries the tailoring on the Audience & template
  step under the same templates-generate testid (same
  handler, payload and busy face; click-to-generate
  stands) — superseding the Nov 28 2026 template-flow
  entry's in-section placement. The quint's headings
  carry no eyebrow bottom margin (`.section-quint
  .eyebrow` in index.css), so the one space-y-2 rhythm
  owns the title-to-toggle gap for all five groups.
  The real-machinery composite test skips where the
  RVM model file is absent (CI's bare checkout — the
  model is fetched at image build, never committed),
  its condition reading `matting.MODEL_PATH` itself.
  HookSnap: no changes anywhere.
- Angles carry no place (Dec 2 2026, Kasra's order):
  the audience angle keeps its kind, audience, moment,
  promise, feature, emotion and outcome, but generation
  names no place in user_problem or hook_promise —
  angle_policy.place_carrying_angles convicts place
  prose (angle_scene's scene nouns as whole
  tokens/phrases, plus ai_spoken's locative
  construction) inside the generation's one-correction
  loop, and a survivor fails loudly. The Location pick
  is the only place source (ADR 0090 stands alone;
  ADR 0084's angle-owns-place is retired): the
  direction fit and the refresh filter judge the
  angle's time of day only, reconcile_look drops look
  clauses for time clashes only, the strategy prompt
  carries no ANGLE SCENE block, a plan with no pick
  keeps the model's own written location (empty stays
  empty; the plan-seat fragment repair stands down),
  the assembly angle-vs-Location refusal is gone, the
  template card's staging line names no place, and
  the fixed-camera display restatement (ADR 0233) is
  retired — the angle displays as written under every
  setup. angle_scene keeps scene_of, conflict_reason
  and reconcile_location for the Location's own lines.
  HookSnap: no changes anywhere.
- Repair anchors carry no angle place (Dec 2 2026,
  follow-up to the round above): the three seats that
  still anchored repair_location_fragment partly to
  angle prose — the render guard, the submit path and
  the Location save (whose anchor fell back to the
  angle row when the strategy prose was empty) — now
  anchor on the strategy's own prose only, the
  strategy-arrival precedent. A stored legacy angle's
  place can no longer leak into a repaired Location;
  with no strategy prose the fragment stands
  unrepaired. The project serializer's repair already
  read the strategy's prose alone and stands as it was.
  HookSnap: no changes anywhere.
- Angle titles carry no place (Dec 2 2026, Kasra's
  order, completing the angle-no-place round): the
  prose conviction left the label unchecked and a
  fresh set's titles still staged their moments
  ("Catching Racing Thoughts Outside Library").
  angle_policy.place_carrying_titles now judges the
  label with the same two readings (the per-text scan
  is shared with the prose check), the label prompt
  rule bans place outright instead of only
  bedroom-or-car staging, and the generation loop's
  TITLE PLACE CORRECTION rewrites a convicted title
  keeping its moment — a survivor fails loudly.
  Whole tokens only: a bare "home" naming the app's
  interface stands, "at home" is convicted. HookSnap:
  no changes anywhere.
- Goal cards stand open (Dec 2 2026, Kasra's order):
  the goal picker's "Why this goal fits" disclosure
  is removed — the fit reason and every verdict
  count (angle kind, objective, pairing, whole-video)
  render standing open on the card, in the order and
  styling they had inside the disclosure; no toggle,
  nothing waits on a click. Every testid stands as
  it was. The template card's "More on this fit"
  disclosure is a different seat and stands.
- Backdrop label, sentence-case titles, template card
  fixes (Dec 2 2026, Kasra's orders): the Backdrop
  switch's on-state reads "App demo behind the
  character" (aria-label and visible text move
  together; the place state is unchanged). Angle
  titles are sentence case — angle_policy's
  normalization lowercases every word after the
  first ("I" and its contractions and all-caps
  acronyms stand), and the label prompt states the
  rule; stored titles keep their case until
  regenerated. Template cards: split_shared_notes
  never empties a card — a card whose reasons are
  all shared keeps its strongest line, so WHY IT
  FITS never stands over nothing, and the heading
  prints only over a body. "Develops as" is one
  short line, at most 90 characters: the template
  prompt asks for it and angle_scene bounds it at
  the card seat, closed at a clause or word
  boundary, never an ellipsis clip. The card's
  "In your video" staging line is removed whole —
  opening_staging is deleted; the payload carries
  no staging (the angle's moment still rides for
  the misfit warning).
- Create/HookSnap quality parity (Dec 2 2026,
  Kasra's order): the Create plan's hook now passes
  the two guards HookSnap's hook has — a hook-only
  hard gate (`_plan_hook_line_issues`, HookSnap's
  `_line_issues` composition at the plan's own
  budgets, never its 60 cap) and the coverage judge
  (`_judge_hook_coverage` on the settled hook, the
  angle's user_problem as the picked moment), each
  with a bounded whole-plan rewrite loop, exhaustion
  loud, a silent judge leaving the plan standing.
  Both run after the craft correction and before
  the shift gate, which still runs last. HookSnap
  is byte-for-byte unchanged.
- Assets page takes video uploads (Dec 3 2026,
  Kasra's order): the standalone page's one upload
  picker now offers the backend's video family
  (.mp4/.mov/.webm) beside the images, and the kind
  follows the file — a clip files as
  screen_recording, the kind Demo + CTA's uploads
  already carry, kept in the library for later
  use; a photo files as the character reference,
  unchanged. The endpoint needed no change: it
  already accepts that kind and refuses a file
  whose extension crosses families. The rights
  line reads "Upload only a file you have the
  right to use." The embedded presenter seat is
  untouched — photos only, as before.
- Backdrop off-state label (Dec 3 2026, Kasra's
  order): the Backdrop toggle's off state reads
  "Real place behind the character" — no app, the
  character standing in a real place — replacing
  "The place behind her"; the switch's accessible
  name now follows the state shown, matching the
  on state's "App demo behind the character".
  Display wording only; stored values untouched.
- Backdrop demo picker names the character (Dec 3
  2026, Kasra's order): the picker's heading and
  dialog name read "Pick the demo behind the
  character", and its guidance line and tile names
  follow — "behind the character", never "her".
  Wording only; the picker's behaviour stands.
- Export ready is one container below the editor
  (Dec 3 2026, Kasra's order, approved from a
  mockup): the Demo + CTA editor's Export ready
  card no longer stands in the preview column —
  it renders below the two-column grid at the
  content's full width, the finished video at its
  left at the Nov 29 2026 capped size (the
  centering that order carried is superseded),
  and beside it the meta line, the download row,
  the cover text and style blocks and the post
  kit, in their standing order and unchanged.
  Below lg the container stacks, controls under
  the video. The editing state is untouched.
- Scoped replay reaches the story and the second
  clip (Dec 3 2026, Kasra's order): the Demo + CTA
  preview's scoped replay gains two windows beside
  hook and end card — "story" replays the resolved
  story window on the base (the Story toggle's
  turn-on and the Preview Story text button, which
  no longer seeks mid-window), and "append"
  replays the added clip's own segment on its
  element (its style, background, animation and
  environment picks, and each still's motion
  pick). Drags stay repaint-only: trims, crops,
  fine-tune framing, zoom and the story timing
  sliders never start playback.
- The hook and end-card toggles pass their
  just-enabled word too (Dec 3 2026, Kasra's
  order): a toggle's handler runs on the render
  where its flag still reads off, so the scoped
  replay's guard refused the toggle-on replay for
  Opening text and the End Card — the story
  toggle's fix now covers all three toggles, and
  each turn-on replays its own window. Calls
  without the word keep their standing behaviour.
- Angle titles pass a grammar-and-clarity
  judgment (Dec 3 2026, Kasra's order): the
  deterministic label gates hold place, time
  groundings and case, and a title judge
  (`_judge_angle_titles`) now reads the settled
  set for grammar and one-read clarity — his
  witnessed faults were dropped articles ("by
  body", "in calm summary") and a hidden purpose.
  A convicted title is rewritten by the judge's
  own minimal rewrite, re-enters the full label
  gates, and the set is re-judged; three rounds
  bound it and exhaustion fails loudly. A silent
  judge leaves the set standing. Stored sets keep
  their titles until regenerated.
- Audit fixes, second pass (Dec 4 2026): Demo + CTA
  drafts carry a revision — a write names the
  revision it was based on and a stale tab's write
  is refused with a named conflict, never a silent
  overwrite of a confirmed save. HookSnap's
  profile-loaded resets the draft when it names a
  different app than the open draft's. The Assets
  page keys its no-app skeleton on the profile
  read, and switching apps on a per-app route
  moves the route. Dashboard's finish action skips
  Demo + CTA exports. Hook retries run the hook
  flow's own gates and submit preparation
  (`_submit_hook_render`). Profile saves send
  cleared URL fields as empty strings. The preview
  loop pauses before parking the image sequence at
  its trim end.
- Demo picker tiles paint a frame (Dec 4 2026,
  Kasra's live report): the BackdropDemoPicker
  tiles stood as empty dark rectangles — assets
  carry no server poster and a metadata-only
  preload never paints the frame at time zero.
  On loadedmetadata a tile now seeks to 0.5s,
  clamped inside the clip, and holds that frame
  paused. The Demo + CTA LibraryPicker carries
  the same construction, unchanged for now.
- A question pick requires a question FORMED
  as one (Dec 4 2026, Kasra's order): the shape
  enforcement under Question required only a
  trailing "?", so statements wearing a
  question mark shipped as hooks ("I'm racing
  to talk after lunch before thoughts slip
  away?"). `_unformed_question_issue` now
  convicts that shape beside the dangling
  charge, inside the one `_line_issues` the
  draft loop, bake-off, craft correction and
  coverage correction all enforce — the
  runner-ups face it too. A formed question
  opens with a question word or an auxiliary,
  or carries an inversion ("…, am I trying to
  hold words before they hide?"); the steering
  block states the same standard. Statement
  and command picks are untouched.
- Angle cards drop the fit pill; the angle
  section's copy follows the flow (Dec 4 2026,
  Kasra's order): the audience angle cards carry
  no Fit number — angle_content_fit still scores
  in the code for internal grounding, and the
  basis line the pill hid in its tooltip stands
  visible under each card's title, once. The
  words now match the flow (angle first, then
  the goal fitted to the angle, then templates
  ranked for the goal): the aim hint reads "Pick
  an angle first — the goal is fitted to your
  angle.", the freshness stamp names what
  refreshed ("Angles refreshed …"), and the
  goal guidance under the direction section no
  longer points above at a hidden control ("Pick
  a goal — tailored templates are one click
  away."). Goal and template cards keep their
  badges; selection, regeneration and the
  progress percentages stand.
- Video assets carry a server poster (Dec 4 2026,
  Kasra's order): the seek fix above is deployed
  and his clips still paint nothing — his browser
  does not decode a frame from those files in that
  seat. A video asset now gets the History
  generations' treatment: one JPEG extracted on
  the server at the standing 0.5s frame
  (`posters.generate_poster`), stored through the
  asset's own storage path (local file beside the
  clip, R2 under the asset's namespace), recorded
  on the row (migration step 19, `poster_path`)
  and served signed as `poster_url`. Upload makes
  it eagerly; a legacy clip gains it lazily on the
  first asset read that serves it, once, and a
  poster that cannot be made never fails the
  upload or the read. The demo picker tile shows
  the poster as a plain image when one stands and
  keeps the seek-painted video face when none
  does. The Demo + CTA LibraryPicker and the
  Assets page tiles stand ready to consume the
  same field, unchanged in this round.
- The hosted-export history check compares rows,
  not signed links (Dec 4 2026): a signed media
  path is minted fresh on every read, so the
  before/after equality in
  test_hosted_export_storage_failure straddled a
  one-second expiry change and failed the deploy
  run while 2,800 other tests passed. The test
  now normalizes signed paths to the file they
  name (`_stable_history`); every other field
  still compares exact.
- The Location pick hides while the demo stands
  (Dec 4 2026, Kasra's order): with the Backdrop
  toggle on, the render prompt swaps the magenta
  statement in instead of the WHERE section, so
  the project's place is unused in that mode —
  Create's direction row no longer renders the
  Location group at all while `backdrop_mode` is
  "demo", and the row re-spells from the quint to
  the quad on the same mechanism (the direction
  section's quad carries the quint's eyebrow
  zeroing too). Hiding is render-only: the stored
  location is never cleared or rewritten, and
  flipping the toggle off returns the group with
  its pick intact. Frontend only; HookSnap has
  no Backdrop toggle and is untouched.
- Create carries the Moment and Shape picks
  (Dec 4 2026, Kasra's order): two of HookSnap's
  four steering picks join the Create flow —
  Result stays off (the plan's goal does its job)
  and Opening stays off (the template carries
  it). Moment stands in the direction row between
  Location and Wardrobe (HookSnap's MomentSelect
  whole, profile detail read and refresh wiring
  mirrored); the row re-spells to the sext in
  place mode and the quint while the demo stands,
  Moment standing in both modes — it steers the
  spoken line, not the backdrop. Shape stands in
  the Review plan area ahead of every plan state
  (the shared HookShapeSelect, extracted from
  HookPicksControl so both surfaces render the
  one group). Both write through the project
  update; Shape's write carries no omitDefault,
  because the read heal makes an unset hook_shape
  read "question" and a restated edit could never
  store a deliberate Question pick.
- The picks steer plan generation from the RAW
  stored values (Dec 4 2026): generate_creative_plan
  takes hook_moment/hook_shape from the studio
  router's row; the prompt gains the hook
  surface's own MOMENT/SHAPE steering lines under
  the same FOUNDER'S STEERING header (extracted
  `_moment_steering_line`/`_shape_steering_line`
  helpers — one dialect, HookSnap's block
  byte-identical), the coverage judge hears the
  founder's moment ahead of the angle's, and the
  shape settles allows_question and is enforced
  in `_plan_hook_line_issues` with HookSnap's
  charges (formed questions under a question
  pick, the Dec 4 standard). Neither pick set ⇒
  the plan prompt is byte-identical to before.
  Create's page shows the RAW moment pick (the
  resting face until picked) — the opposite of
  HookSnap's heal-to-first display, because the
  plan reads the raw value. The clearer-hook
  rewrite takes a wizard row's stored shape
  through `_hook_cta_steering`; Focus stays
  HookSnap's alone there.
- Template fit detail stands on the card (Dec 4
  2026, Kasra's order): the "More on this fit"
  disclosure on Create's template cards is
  removed whole — the supporting reasons, the
  limitations and the verdict evidence now stand
  in plain view under the Why it fits heading,
  no click. The heading's guard stands: it
  prints only over a body, and the server's
  shared-notes hoist still keeps an all-shared
  card's strongest note as that body.
- The sticky bar mirrors the Regenerate plan
  link (Dec 4 2026, Kasra's order): the bar's
  button for that control is the same button —
  "Regenerate plan" idle, "Regenerating plan"
  while the flight runs, the refresh face, the
  link's text pulse while busy, the invite glow
  while the plan is empty, and the same
  confirm-first click. No countdown rides the
  mirror; every other flight keeps its count.
  Over an empty plan the bar now carries the
  idle mirror too, so its hint line no longer
  says "above".
- The sticky bar carries Rebuild strategy
  whenever one is owed (Dec 4 2026, Kasra's
  order): he met the stale-strategy refusal at
  the render with no rebuild on the bar. The
  owed state is now derived in CreateVideo from
  the project itself, on the panels' three
  measures — the server's currency flag, the
  angle stamp, the direction snapshot — and
  sits in the bar chain after Save edits and
  ahead of the settled-state faces, on both
  Review halves. Its click is the panel's own
  rebuild path: the registered action when it
  stands, the panel's own button pressed when
  the registration never landed — suggestion
  check, stale-discard confirm and all, never
  a bare build of the bar's own.
- The Voice way (Dec 4 2026, Kasra's order, approved from a
  mock): Create carries one "Voice way" switch over the wizard
  — no line under it, like every switch — and while it stands
  on, a speaking bar (`components/VoiceWayBar.jsx`, engine in
  `lib/voiceWay.js`) walks the step in view by voice: the app
  asks each question out loud with the screen's own choices,
  the founder answers out loud, and the pick lands through the
  standing handlers, so the draft, the autosave and the green
  check behave exactly as for a tap. Speech is the browser's
  own (speechSynthesis + SpeechRecognition), nothing recorded
  or stored; a question whose section does not apply (Location
  while the demo backdrop stands) is never asked, a missed
  answer retries once and then lights its section
  (`.voice-miss`) and waits for the tap, and Review reads the
  hook and script aloud before asking "Make it, or change
  it?" — "make it" clicks the render panel's own Generate.
- Assets page video rows show the poster (Dec 4
  2026, Kasra's report): the poster round above
  left the Assets page named as ready to consume
  `poster_url`, but its rows never read it — the
  tile stood as the bare video element, which
  paints no frame, so his clips showed empty dark
  boxes in the Videos group. AssetThumb now
  renders the poster image first for a video asset
  that carries one (same tile, object-cover, the
  shared error/refresh path), and keeps the video
  element when none stands. Smoke-pinned both
  ways. The LibraryPicker tile is unchanged.
- Second-clip paint checks poll to settle (Dec 5
  2026): the Demo + CTA crop and fine-tune smoke
  checks read a segment's painted box after one
  fixed flush; on a slow runner the paint lands
  after the read and the checks failed as "never
  painted" on unchanged app code (deploy runs
  #731/#734). Both checks now poll the same paint
  read until the painted state they measure
  stands, or a 5s deadline passes, and then
  assert exactly as before — no tolerance,
  message or coverage changed.
- The render panel's rebuild remedy reaches the
  strategy panel's button (Dec 5 2026, Kasra's
  report): the remedy's jump looked the panel's
  build button up by id, but the button carries
  only a data-testid, so the click scrolled
  nowhere and read as dead. The jump now finds
  it by its data-testid — the same lookup the
  bar's derived rebuild seat uses. Smoke-pinned:
  the remedy click brings the panel's own button
  into view, where its confirm flow runs.
- Screen recordings restore from R2 again (Dec 5
  2026, Kasra's live report): the asset restore's
  byte check knew image magic only — a check from
  the photographs-only library — so after any
  deploy every recording's restore was refused,
  its media route answered "Asset not found", no
  poster could be made, and its tiles stood blank
  in the picker and on Assets while photos served.
  The restore now accepts the video containers
  the library takes (ftyp family, WebM) beside
  the image formats; junk is still refused.
  Persistence-pinned end to end.
- The Voice way learns the Moment and Shape
  picks (Dec 5 2026): the walk asks the Moment
  question in the direction row's seat — after
  Location when Location is asked, before
  Wardrobe — with the Moment slider's own shown
  stops as its choices, in both backdrop modes
  (the pick steers the spoken line, not the
  backdrop), and the spoken answer lands through
  the slider's own dispatch. On Review the Shape
  question stands ahead of the plan trigger with
  the closed shape set as its choices, landing
  through the Shape slider's own dispatch; the
  trigger waits for the answer's save to land,
  because generation reads the stored row — so
  a plan fired in the same walk is built on the
  spoken shape. A deliberate Question pick reads
  as answered through the page's own session
  record beside the draft pick record (the read
  heal makes a stored "question" indistinguishable
  from unset). Every other question's behavior
  stands; smoke-pinned both modes, the trigger
  order, and the untouched walk.
- The Voice way gains a made voice and refresh
  by voice (Dec 5 2026, Kasra's order): speaking
  turns prefer audio made by a speech model
  behind the app's own key (POST /api/voice-way/
  speech, ai_service.synthesize_speech, one call
  per turn, the model in one config seat —
  VOICE_WAY_SPEECH_MODEL, a free-listed model by
  default), and any failure falls back to the
  device voice for that turn, so the walk never
  goes silent; hearing is unchanged and nothing
  is recorded. At a pick carrying the New options
  refresh (Location, Wardrobe, Moment on Create)
  the spoken question ends with the one hint line
  "You can say new options to hear fresh
  choices."; saying it fires the pick's own
  on-screen refresh, the walk waits on its
  working face, then re-asks the question with
  the fresh choices, and the spoken answer after
  the refresh is the pick that saves. Every
  on-screen toggle and New options link stands
  exactly as it was. Pinned in the logic checks
  (matching, hint, engine fallback) and the
  smoke suite (the Moment refresh end to end).
- The plan script answers its hook, judged
  (Dec 5 2026, Kasra's order): two shipped plans
  in a row (v8, v11) opened their scripts on the
  standing action plus a body signal the hook
  never named, so the hook's effort went
  unanswered, the story drifted to a third
  object, and Craft's Story arc read 2/10 while
  every other dimension scored 7 to 10. The
  plan seat now carries an answer gate of the
  shift gate's shape (`_judge_script_answer` +
  `_enforce_plan_script_answer`, after the shift
  gate): the settled script is judged on its
  first sentence taking up the hook's own
  effort and object and the story holding that
  object; a convicted script is rewritten in a
  bounded script-only loop (hook frozen, hard
  gates and band held, the shift re-judged so
  the settled ending is never traded away). A
  silent judge — or a budget that runs out —
  leaves the plan standing as settled: this
  gate never fails a plan. The plan prompt's
  script schema line is sharpened to match: the
  first clause answers with the hook's own
  object and no new body signal may open the
  script. The Craft evaluator is untouched.
- Question hooks carry their concern, and the
  plan bake-off carries the steering (Dec 5
  2026, Kasra's order): HOOK FORM in the shared
  spoken-line block said when to choose a
  question but nothing said what a chosen
  question must do, so WHEN THE HOOK IS A
  QUESTION now stands beside it — one real
  concern from the profile/angle's named pain,
  asked the way she asks it in the moment,
  built on the universal structure with the
  trying and its cost (ADR 0344), so the demo
  that follows lands as its answer; never a
  quiz question, never a question about the
  app, never one the demo cannot answer. The
  formed-question gate is untouched. The
  consistency audit found one seat rewriting
  hook lines without the standing pick
  steering: Create's bake-off passed the form
  block alone while HookSnap's bake-off call
  has always carried its steering block — the
  plan's call now appends plan_steering, so
  the bake-off's candidates and its correction
  are written inside the picked Moment and
  Shape; with no pick standing the prompt is
  byte-identical. The strategy ceiling moves
  measured to 55,850.
- The save's three encodes ride one pass
  (Dec 5 2026, Kasra's order): a fresh save
  ran the head cut, the camera move and the
  canvas rescale as three serial full encodes,
  which was the minutes behind "the save is
  just slow". When nothing stands between
  them (no length trim pending, no backdrop
  composite, the move at native size), they
  run as one encode (`overlays.apply_move_and_canvas`):
  the head cut as the pass's input seek, the
  move's geq graph shared verbatim with the
  standalone seat (`camera_move_graph`), the
  canvas fit chain, and the rescale's encode
  settings as the single final encode. A
  failure falls back to the sequential steps
  untouched; backdrop rows, length-trim rows
  and above-canvas renders keep the sequential
  chain whole.
- The backdrop composite fits the
  character, not her frame (Dec 5 2026,
  Kasra's order): his first real backdrop
  render showed her hair sliced in one
  straight vertical line at the seat's left
  edge, her hand partly out of frame, and a
  reddish fringe at her hair. Proven cause:
  the composite fitted her whole FRAME into
  the seat and never measured her, so
  wherever she reaches her frame's edge the
  matte stands at full strength up to it and
  the seat's straight edge slices her there;
  and the only edge treatment damped the
  matte's alpha while her edge pixels kept
  their magenta-blended colour, which is
  the fringe. The composite now measures
  her extent over the take (a sampled matte
  pre-pass) and fits the layer by that
  extent inside the unchanged seat — same
  seat, same standing scale and placement
  whenever she already stands clear of the
  seat's left and top edges; when she would
  land on one, the layer shrinks just
  enough to leave her extent 14px inside
  it — and despills the screen's cast out
  of her edge colours before the blend.
  The cutout gate's measures and the
  fail-closed delivery are untouched; an
  unmeasurable extent keeps the old
  frame-led placement. Only new renders
  carry the fix.
- Template cards lose the WHY IT FITS block (Dec 5 2026, Kasra's
  order): RecommendationCard renders no fit copy at all — heading,
  verdict, detail reasons, limitation bullets and the verdict tally
  are gone whole, and the card's skeleton closes at the moment slot
  with no space held where the block stood. The "Needs character
  reference." copy stands nowhere on templates: the cards were its
  last surface, and the header above the grid already dropped it.
  The scorer still computes and sends why_it_fits and limitations —
  the shared notes above the grid and the angle-misfit warning still
  read from them, and the character-reference requirement, its
  blocking rule at generation and the required-asset badges are
  untouched. Angle and goal cards keep their fit lines.
- Export Ready's cover never goes out
  blank while the project holds words
  (Dec 5 2026, Kasra's order, with his
  photo of the card): his export's kit
  carried no cover text, so the card read
  "No cover text" and the cover downloaded
  as the plain frame, while the plan's
  cover stood stored on the project. The
  editor's fallback to that stored cover
  rode only the kit and a second, heavier
  project read whose failure is swallowed
  — the single-generation read now joins
  the project's cover text beside the
  demo brief, and the editor's one
  coverText seat resolves kit first, then
  the project read, then the copy riding
  the generation read, so the card and
  the downloaded cover agree and the
  fallback survives the project read
  failing or landing empty. A project
  with no stored cover anywhere keeps
  the plain frame, as before.
- Generate is the way back for a saved,
  un-readied plan (Dec 5 2026, Kasra's
  order): the backend withdraws the
  ready approval on any content save,
  and saves outside the wizard's own
  save handler (the hook swap, the
  clearer-hook rewrite) never re-marked,
  so a saved plan could sit at draft
  with Generate hidden behind a save
  remedy whose click only scrolls.
  When every other render condition
  stands green, the panel now keeps
  Generate enabled and its click marks
  the project ready first — the server
  re-checks every requirement and a
  refusal surfaces as the panel's
  error, nothing generates — then
  renders in the same click. Unsaved
  edits and every other gate keep
  their blocks exactly; the note beside
  the button names the un-readied
  state instead of telling the founder
  to save a saved plan.
- Review page: one true video state, an honest
  Craft score, a bound timeline (Dec 5 2026,
  Kasra's live-read fixes): the render panel
  derives one state — making, saving, finished,
  failed, and stuck past the save budget (the
  600s the storage-retry request allows this
  same save) — and the badge, the button seat,
  the progress block, the sticky bar and the
  footer hint all read it. In flight the
  Generate button is not rendered; one status
  line with the elapsed time stands in its
  seat, and a stuck save stops its clock and
  offers a check-again from both seats. The
  progress block reads done on the completed
  status alone, never on a URL the row carries.
  The Craft headline is the simple average of
  its parts and says so; the ring carries the
  number, not the grade; and one craft note
  stands on the card naming the weakest part
  with its own fix. Plan beats are bound at
  generation to the plan's final lines — what
  is said is the hook line / the script word
  for word, and the middle ends with the one
  canonical ending for its camera setup — so
  the Shot Timeline can never describe a hook
  that was not written.
- Review page: true numbers, true shape, one
  viewer outcome (Dec 5 2026, Kasra's
  live-read fixes, second send): each rail
  segment's number is that step's own share
  of the work — done 100, in view 50, not
  started 0 — the same derivation the rail
  total averages, so an untouched last step
  no longer reads "100% complete". The step
  task line follows the state: with a
  finished render on file it names the made
  video instead of sending the founder to
  render it. The standing version lines
  carry no unexplained numbers — the plan
  line reads "Plan · generated ✓" / "Plan ·
  empty — regenerate to write it", the rail
  value "Plan saved", and no strategy badge
  stands; versions are named only inside
  the stale-strategy warning, where the
  comparison explains them. A project whose
  stored Shape pick is unset or stale now
  reads its shape off its own hook line at
  the read path (`detect_hook_shape`): a
  line ending in "?" that passes the formed
  and dangling question gates is a question,
  anything else with words is a statement —
  a statement hook no longer shows Question
  marked. The viewer-outcome group's payoff
  row is "The closing beat", so it no longer
  repeats the group's own title one line
  below it. The hook concept note names the
  saved hook line without pointing above for
  it. In demo backdrop mode the scene digest
  seats "App demo behind the character" —
  the toggle's own words — never a location,
  and the scene note names the demo pick
  instead of sending the founder to a
  Location edit the mode hides. The render
  panel's model badge carries the model's
  plain name from the model list, never the
  provider key, and the progress bar's
  accessible name is "Render progress". The
  Voice way switch carries its one-line
  explanation as its accessible name and
  hover title; its visible face is
  unchanged. The vague strategy blocks
  Kasra quoted ("What it should not do" /
  "Why it lands here") stand nowhere in the
  code — no such fields or copy exist — so
  nothing was built for them.
- The cover round's smoke checks ride
  again (Dec 5 2026): two pushes landed
  inside the same minute from stale
  snapshots, and each overwrote the
  other's copy of check-render-smoke.cjs
  — the cover push restored the old
  template-card checks over the removed
  WHY IT FITS block (its deploy run
  failed on those five), and the
  Generate push then dropped the cover
  round's three checks in turn. A
  three-way merge against the last
  shared base restores the cover checks
  beside the template and Generate
  checks; the app code of all three
  rounds was never touched. Pushes are
  serialized from now on: re-fetch and
  rebase onto the new tip before
  pushing, every time.
- Post kit description goes long (Dec 5 2026,
  Kasra's order): the kit's caption field now
  carries a long, valuable post description —
  the shared `_caption_spec` teaches what the
  clip teaches (at least as much value as the
  video, deeper than its seconds allow, matched
  to this clip's moment and chase, the stranger
  rule standing), with NO link inside (the bio
  carries the product link) and a hard ceiling
  at TikTok's 2,200-character posting limit,
  enforced by a loud gate in both the kit and
  the HookSnap preview (a URL in the reply also
  raises). The 50-to-80 frame and the forced
  closing '?' are gone; a closing question is
  welcome, never required. Exactly five
  hashtags and the cover rules stand untouched.
  The kit panel's count readout now reads
  against 2,200.
- Backdrop adjust step (Dec 6 2026, Kasra's
  order): a finished demo-backdrop render
  whose character clip was kept can be
  adjusted after the fact in the render
  panel — the demo's start moment (offset),
  its size and position on the canvas
  (layout), and one Reset back to untouched.
  The persist now keeps the post-trim
  character clip at a sibling key before
  the composite overwrites it (migration
  step 20 stores offset + layout; NULL is
  untouched, and offset 0 / the full-frame
  layout keep the canvas command
  byte-identical). Preview composites the
  kept clip with the candidate settings
  into a candidate object through the
  persist job queue; lock-in promotes
  exactly that preview — no second
  composite, no new character render — and
  reset clears the stored settings without
  re-making the video.
- Moment pick leaves Create (Dec 5 2026, Kasra's order): the
  pick's pool came from the whole app profile and visibly
  clashed with the picked angle, so Create's direction row
  stands on five groups (Camera setup, Voice, Backdrop,
  Location, Wardrobe; four while the demo stands), plan
  generation takes no hook_moment and the angle's own moment
  leads again, the bake-off steers by the picked Shape alone,
  and the Voice way walk asks no Moment question. HookSnap's
  Moment pick, its steering and its location qualification
  stand untouched; stored hook_moment values stay in storage,
  unread by Create; no migration.
- Direction relevance gate (Dec 5 2026, Kasra's orders): a
  location refresh offered "Bathroom stall" for a private
  voice-journal app, so generated Location and Wardrobe options
  are bound to the app profile at the seat where the output is
  made — refresh_direction_options, the first generation and
  every refresh alike. The generator now reads the profile's
  description and features too and is told the rule per field;
  a judge (_judge_direction_relevance, the standing judge
  contract) convicts any option that does not fit, and a
  convicted option is banned and re-asked inside the same
  bounded loop as a near-duplicate, so the set still lands at
  four. Locations are judged against the app profile
  (audience, usage moments, features); wardrobe against the
  app's potential users — clothing matched to the app's
  potential users. The static standing lists and stored sets
  stand until refreshed; the other fields are ungated.
- Script arc + relevance gate (Dec 6 2026, Kasra's order):
  the answer gate's judge also charges the arc and the
  relevance — the shift must stand as its own sentence
  before the last, the last line open on the question the
  demo answers (never a quote, narration, hook repeat or
  vague stand-in, ADR 0348), and the script's spoken
  experience must be the one the plan's own demo answers,
  read against the demo brief and the angle's feature and
  outcome (a body routine under a voice-recording demo
  fails). The plan prompt's script instruction states the
  same two rules; the hook, its gates and the answer
  charge stand untouched.
- Create small pieces (Dec 6 2026, Kasra's order): the
  Location "not in this list" note is gone — a saved place
  the offered list cannot show still stands in force,
  silently (the savedLocationUnlisted derivation and the
  fixed-camera note stand). The plan stack's Regenerate
  plan text link is gone in both faces; the sticky bar's
  button is the only door to a fresh plan (same handler,
  same words, same two states). The bar's Regenerate glow
  breathes on its own slow class (regenerate-breathe) while
  an empty plan waits, and its busy face stands calm — no
  pulse, no flash. Generate's own glow is untouched.
- Angle cards (Dec 6 2026, Kasra's order): a tap on a card
  only selects the angle — the details pop-up opens from the
  card's own pop-out button alone, standing at the old seat
  (the glyph 12px off the top and right edges; the row's
  right padding reserves its place). A set that appears with
  no pick standing — first load, an app switch — parks on
  its first angle as a real pick in force; a pick the link
  names, saved or dangling, is never overridden, and a
  resumed project's saved state stands exactly as saved.
- Hook grounding, plain words, before the app (Dec 6 2026,
  Kasra's orders): the shared spoken-line block opens with
  three bullets — the hook's subject is the potential user's
  biggest problem (the picked angle's recorded problem is
  the ground, the profile's audience lines shape its
  voicing; the Shape pick governs form only), the problem
  is named in plain words a stranger says out loud (his
  pair: "I can't find the words for how I feel" over "I'm
  losing the words for how I feel"), and the hook is spoken
  from before she knew the app or any solution existed.
  The coverage judgment carries the same three charges —
  the plan seat hands it the angle's problem as THE GROUND,
  and plain-words / before-the-app convictions ride the
  unchanged (on_coverage, reason) verdict into both
  surfaces' correction loops, whose charges now name the
  ground, the plain wording and the before-the-app moment.
- The bar's idle face (Dec 6 2026, Kasra's order): at idle
  on the plan half — nothing owed, nothing rendering — the
  sticky bar's action is Regenerate plan for a plan that
  holds words too, the same button the empty plan gets
  (same confirm handler, same words, the breathing glow
  while it waits; the busy face stands calm as before).
  The navigation-only shortcut leaves the plan half; it
  stands only as the render half's fallback when the panel
  cannot register, and every owed face (Save edits,
  Rebuild strategy, the strategy registration) and every
  render face (flight, finished, the render half's
  Generate mirror) stands exactly as it was. The plan
  stack's removed text link does not come back.
- Save runs inside the poll + processing witness (Dec 6 2026,
  Kasra's order): the poll that notices a finished render runs
  its durable save inside its own request again (ADR 0395,
  superseding ADR 0138's detach) — post-response work on the
  deployed service is starved of CPU between polls, which is
  what stretched plain saves past ten minutes before they
  landed whole. The execution heartbeats its lease on every
  seat (inline, detached runner, startup drain) and is
  shielded from its caller's death, so a client that goes away
  cannot kill the save; the client's poll timeout sits just
  past the server's 1,800s execution bound. The encode block
  leaves a processing marker beside the clip: a standing copy
  with no matching marker is a cut save's raw download and is
  processed where it stands — never re-downloaded, never
  re-rendered — and a delivered row's standing copy is never
  re-processed (the backdrop path keeps its magenta probe as
  its senior witness).
- Stalled saves recover themselves (Dec 6 2026, Kasra's
  order): a persist job's heartbeat proves its holder lives,
  never that the save moves — so the pipeline stamps real
  progress on the job (migration 21: progress_at /
  progress_phase; download stamps as bytes move, then
  processing, composite, upload), and every poll runs a
  watchdog before the claim: a claimed save whose progress
  has been silent past 600s — or whose lease lapsed — is
  released back to the queue and restarted in the same call
  from the finished render (never a new render). The
  composite phase is exempt (one bounded step, no stamp
  inside it); a job past its attempt budget is left to the
  execution bound and the fail/park path. The poll answer
  carries persist_progress_at / persist_phase /
  persist_restarted; the panels anchor the saving clock on
  the progress stamp (updated_at fallback), agree with the
  server on the composite exemption, and a restarted save
  says so on the panel — the check-again tap is that same
  poll, so it now restarts a stalled save and shows it.
- Check-time cuts (Dec 6 2026): the shared real-MP4 fixture
  (`mp4_samples.real_mp4`) now encodes at 360x640 instead of
  720x1280 — its load-bearing property is the index's distance
  past the probe window, which is set by the frame count, not
  the frame size, and the completeness suite's drift guard
  still proves it. The camera-move duration test runs a 3.2s
  source instead of 4s (its assertions sample at 0.5s and 3.0s;
  the tail past 3.0s only fed the per-pixel comparison more
  frames). The zoom pixel test keeps its full 1080x1920 grid:
  at half size its magnification ratio quantizes to whole
  pixels and the ±0.006 tolerance becomes unmeasurable, so it
  stays as it is, named, rather than weakened.
- Render speed, the safe cuts (Dec 6 2026): a marked row's
  head cut and length trim no longer run as whole encodes
  before the backdrop composite — the composite takes them
  as a window on the raw take (presenter_start_seconds /
  presenter_limit_seconds on composite_over_demo; the frame
  loop discards the head frames and stops at the limit, the
  audio input seeks by the same offset), and its demo canvas
  streams in as raw frames off the same filter graph instead
  of an intermediate encode the loop decoded back. The
  retained presenter clip is the raw take now; the adjust
  seat reads the same window off the row, so a preview
  rebuilds the delivered take. Downloads abandon an attempt
  that sends nothing for 60s (the standing retries are
  unchanged), the frozen craft score is computed after the
  provider submit and written onto the row (a scoring failure
  leaves the render standing), and a server-side generation
  watch polls in-flight rows through poll_generation so a
  render completes and saves with no page open.
- Live-walk audit bundle (Dec 6 2026, Kasra's walk): the
  angle bar's following of a standing pick is smoke-pinned
  on the swung-back state; the Craft concreteness lift asks
  for a concrete detail, never a place (spoken lines name
  none); the angle fit basis names the angle's own recorded
  outcome, or no outcome clause at all; template names are
  sentence-cased at normalize_brand_template and lose their
  trailing full stop at render, like angle titles; the plan
  script judge charges a first sentence that restates the
  hook's wording and a vague stand-in in ANY sentence; the
  stuck save's check-again stands a checking face on the
  panel and the bar while its re-read is in flight, and the
  bar's flight faces with no click render as plain status,
  never as buttons. The character's default size over the
  demo is 60% of frame height (PRESENTER_SIZE_HEIGHTS'
  medium, Kasra's pick from the side-by-side) — a saved
  demo layout still wins; only the untouched default moved.
- Head crop + red halo fix (Dec 6 2026, Kasra's order): the
  backdrop composite's despill now reads the screen's colour
  by hue and saturation alone (_magenta_chroma_strength) —
  the brightness factor in _magenta_strength collapses on
  dark pixels, so the pull used to leave most of the cast on
  exactly the dark hair blends that ring her head — and the
  layer resize is premultiplied (_resize_layer), so raw
  screen colour from the matte's empty half can no longer
  average back into her edge at the scaling. The character
  extent measure also accumulates the matte's soft
  (alpha-weighted) mass, and each edge of the mass box walks
  outward through it (_walk_to_soft_edge) to where her hair
  visibly ends: the hard mass alone read her top tens of
  pixels low (the narrow crown and fine strands never meet
  its floor), so the fit's headroom protection stood down
  and her hair landed flush on the seat's top edge. The
  walk stops at the first quiet line, so a detached speck
  still never stretches the box. Seat, size (60%), the
  adjust step and the matting model are unchanged; only
  new renders carry the fix.
- Certified outcome binds the script, never the hook (Dec 7
  2026, Kasra's order): ADR 0127's charge — the hook must
  carry at least half the certified outcome's key terms — is
  removed from the pair gates (_generated_spoken_issues takes
  no outcome now), the plan guard, both raising correction
  loops, the editorial loop, the craft retry and the bake-off
  filter. It collided with the Dec 6 rules (plain words, spoken
  from before the app) and refused Kasra's first fresh plan
  whole. The HOOK PROMISE prompt block now has the hook
  promise by naming the pain the outcome answers; the script
  carries the outcome's key words, enforced deterministically
  at the answer gate (_script_outcome_issue, the same
  half-the-terms measure, line_carries_certified_outcome) in
  that gate's stand-down shape — no path remains where the
  outcome can hard-fail plan generation. The coverage judge
  and the Dec 6 hook charges are untouched; HookSnap never
  carried the charge (its bake-off always passed no outcome)
  and is unchanged.
- Plan hooks are re-grounded, not re-aimed at the check
  (Dec 7 2026, Kasra's order): a fresh plan died when its
  hook named only a tight chest and racing for words — the
  body signal and a vague race, the covered problem never
  named — and the coverage loop's three tries all carried
  the same aim. The writing is fixed, the judge's
  strictness untouched: the plan prompt now hands the
  writer the audience/people lines it was only judged
  against before (_plan_hook_ground_block: the angle's
  recorded problem plus the audience's own words and the
  person line — BOTH AT ONCE), the hook field's instruction
  names the covered problem plainly as what the line must
  say, and the shared block's problem bullet states the
  both-at-once build. At the plan seat the coverage judge
  also names the missing element (opt-in `missing_element`,
  HOOK_COVERAGE_MISSING_SCHEMA; the standing verdict shape
  is unchanged everywhere else), the correction charge
  carries it as WHAT IS MISSING, and the tries escalate —
  missing piece, the audience's own words, then the hook
  as the problem itself. Exhaustion still raises the same
  refusal; an off-coverage hook is still never stored.
- Regenerating plan carries its wait (Dec 7 2026, Kasra's
  order, given with his photo of the bar mid-flight): the
  bar's busy Regenerating plan face now names the declared
  plan wait from the busyEta table ("in 50s", read from
  BUSY_ETA_SECONDS.plan at runtime) and tracks the flight
  beside it as a live elapsed m:ss (PlanFlightWait in
  CreateVideo.jsx, anchored on planFlightStartedAt,
  formatBusyElapsed in lib/busyEta.js). The timer counts
  up and keeps counting past the declared wait; the
  Button's countdown stays off this face, so one face
  never carries two counts. The idle Regenerate faces,
  the calm busy treatment and every other bar face stand
  exactly as they were.
- A ready plan's bar offers the way forward (Dec 7 2026,
  Kasra's order): he read a finished plan, was happy with
  it, and clicked the bar's Regenerate plan expecting the
  video step. On the plan half, once the review step is
  done and nothing is owed, the bar's action is now Render
  your video — calm, the render icon, navigation only in
  the ADR 0169 pattern (switch to the render half, scroll
  to the panel; a render never fires from the bar, ADR
  0122). Regenerate plan's door on the bar stands only
  while a plan is empty or unfinished; its busy face with
  the declared wait and timer is untouched. And the bar's
  hint line agrees with its button: while a strategy
  rebuild is owed the line names it ("The plan changed —
  rebuild the strategy to match it, then render.") ahead
  of the Ready fall-through, which it no longer reaches in
  that state.
- Backdrop adjust, live preview + Ends at (Dec 7 2026,
  Kasra's order, approved from the live mock): the panel is
  rebuilt as one container, two equal panels — the finished
  combined video live on the left (the retained raw take
  keyed off its magenta in the browser by the pipeline's
  own magenta measure, seated by presenter_box's numbers,
  over the demo playing the picked stretch; a colour key,
  not the learned matte — placement, window and timing are
  exact, fine edges are the composite's alone), the three
  steps on the right (Place it / Pick its stretch / Lock
  it in) over a foot row with Reset as a text link. There
  is no Preview press: every change shows in the stage at
  once, and Lock in — dimmed until the first change —
  performs the one composite itself through
  _composite_backdrop_to_candidate (the preview job's own
  seat) and promotes it, recording the settings the
  composite reports. The Ends at is new: migration 22 adds
  generations.backdrop_demo_end_seconds (NULL = the demo's
  full remaining length; a stored start-only record reads
  as end = full), the composite's window is [start, end)
  looping inside itself through a cut segment source, and
  overlays.effective_demo_end is the one normalization —
  an end at the demo's length or not past its start
  carries nothing and keeps today's path byte for byte.
  The retained take reaches the panel through the signed
  /media/backdrop-presenters route; the stage's play bar is
  a named white seat in the contrast gate (seat b, over the
  video). Reset clears start,
  end and layout together. The Generate section's finished
  preview loses its Instagram/TikTok toggles and the zone
  bands with them — the plain video stands, as HookSnap's
  has since Nov 28 2026.
- Backdrop character at 50%, her whole extent inside the
  frame (Dec 7 2026, Kasra's orders): the built-in medium
  size drops from 60% to 50% of the frame height
  (PRESENTER_SIZE_HEIGHTS, superseding his Dec 6 2026
  pick), so her hand movements, arm gestures, upper chest,
  arms and hands always show — the composite path only;
  real-place videos never touch it. And the character fit
  learns her width: the standing fit was height-led and
  held her extent only against the seat's top and far
  edges, so her near edge landed on the seat's near edge
  with no inset of its own — on a flush seat, the frame's
  edge itself — and his fresh backdrop video sliced her
  left shoulder there while every protection stood green.
  _presenter_layer now bounds the scale by her extent's
  whole width against the frame's inset span (the width
  leads when it needs the smaller size) and shifts the
  placed layer by the smallest amount that leaves her
  whole extent CHARACTER_FIT_INSET inside the frame's
  left and right edges. The seat never moves: bottom-right
  lean, bottom anchored, never centred. The extent still
  only sees what the take holds — a shoulder the camera
  never caught cannot be fitted into the frame.
- Backdrop wardrobe continuity lock (Dec 7 2026, Kasra's
  order): in demo-backdrop builds her clothing switched
  mid-video — the exact-wardrobe statement binds the hook
  surface alone and the scene lock carries the pick as one
  field in a list, so nothing held the middle to the
  opening's outfit. A whole-take lock now stands beside the
  magenta statement at every tier (_BACKDROP_WARDROBE_
  CONTINUITY and its condensed/tightest forms): the scene's
  wardrobe pick, clipped absolute, is the outfit for the
  whole take — same garment, same colour, unchanged first
  frame to last, hook and middle alike, no piece added,
  removed or replaced — and her face, hair and appearance
  stay the same throughout. It stands only when a wardrobe
  stands on the scene, and _backdrop_floor_extra (now
  strategy-aware) prices its full formatted length into the
  floors so the fit can never squeeze it out. Backdrop
  builds only: place prompts are byte-identical, pinned by
  golden hashes in test_backdrop_continuity.py.
- Backdrop glow + bitten outline, second hunt (Dec 7 2026,
  Kasra's order): a fresh backdrop video made after the
  Dec 6 head/halo fix still showed the red glow and her
  head cut on the left. The fit and seating measured clean;
  both faults live in the matte's post-processing. (1) The
  despill's band faded to exactly 0 at alpha 0.98, so a
  fine-hair clump the matte reads near-solid while its RGB
  is still a hair/screen blend kept its whole cast (excess
  81 -> 81), and its chroma read's saturation factor
  vetoed blends washed pale by compression (sat <= 90)
  however real their excess. The band now covers every
  pixel that prints, and saturation scales the chroma
  read from a floor instead of gating it — hue stays the
  guard, so skin and hair keep their exact colour. (2)
  The matte tidy (1 - 0.75 * magenta strength, in the
  composite loop and the extent measure alike) cut a
  quarter to a third of the matte off hair/screen blends,
  thinning her outline before the picture was built and
  before the fit measured it. One shared definition
  (_damp_screen_fringe) now feathers the cut in only over
  the strength's top half: strands up to 60% screen keep
  all their matte, and the pure screen keeps the full
  0.75 cut exactly as before. The matting model itself
  stands untouched. Pinned in test_backdrop_repair.py.
- The Moment's named place wins (Dec 8 2026, Kasra's
  order): a HookSnap Moment that NAMES a concrete place
  ("I'm in the kitchen…") hands the scene that place, over
  the Location pick, the model's place and the derivation
  alike — the Moment statement carries its words verbatim,
  so any other resolved place handed the model two places
  at once. moment_named_place reads a closed set of place
  nouns in locative frames only (abstract phrases and
  implications name nothing); resolve_hook_location and
  rebind_derived_location apply it, the stored pick is
  never rewritten, and a place-less Moment restores the
  standing rules byte-identically. The page follows: the
  Location slider's value line names the effective place
  (the pick's stop and data-value untouched), and the
  Wardrobe refresh grounds on it. HookSnap only. Pinned in
  test_hook_location_app_chooses.py and the render smoke.
- Opening pick enforced + set construction (Dec 8 2026,
  Kasra's order): the Opening pick steered HookSnap's hook
  generation as prompt text only — a Reaction set shipped
  feeling-shaped openers ("Blank this morning…", "Head
  buzzing…") on one shared skeleton and no judge caught it.
  A final gate in generate_hook_line now judges the whole
  leaving set against the pick (_judge_hook_opening, the
  coverage judgment's machinery; the demand stated once in
  _hook_opening_demand): a runner-up that misses the opening
  is dropped, a winner that misses — or a set that is one
  construction repeated — is charged by name and rebuilt in
  a bounded loop whose rewrites still answer to the hard
  gates and to coverage. Exhaustion never refuses: the
  settled package ships. Create has no Opening pick and is
  untouched. Pinned in test_hook_opening_gate.py.
- Ember 1.1 is the app's writer (Dec 8 2026, Kasra's
  order): DEFAULT_TEXT_MODEL and DEFAULT_VISION_MODEL are
  now meta/muse-ember-1.1:free — Meta's successor to Ember,
  released that day and listed on OpenRouter only as a free
  listing, so it carries a daily request cap. _post_chat
  holds the one bounded fallback: a call to the 1.1 slug
  refused with the free cap/down shape (429, an error body
  carrying code 429, or a no-endpoints 404) retries ONCE on
  the previous Ember (EMBER_FALLBACK_MODEL) with identical
  parameters, logged; no other error and no other model
  falls back. Remove the fallback when a paid 1.1 listing
  exists. The Voice way's speech call and every video seat
  are untouched. Pinned in test_ai_json_calls.py
  (TestEmber11FreeTierFallback).
- Ember 1.1 fallback widened to any failure (Dec 8 2026,
  Kasra's confirmed condition, his words: "only if 1.1 ever
  failed use the old version"): the entry above first gated
  the fallback to the free listing's 429 / no-endpoints
  shape; the trigger now stands at ANY failure of a 1.1
  call — a refusal, an error status of any kind, a
  rate-limit stop, or the request never landing at all —
  retried once on the previous Ember with identical
  parameters, logged; if the retry fails too, its failure
  surfaces as failures do today. A successful 1.1 call
  never touches the old model; it is never a parallel
  route, a preference, or a cost choice, and no other
  model's failure falls back. A temperature refusal stays
  a parameter fix first (the same-model retry without the
  field), and a 2xx answer's unusable content stays with
  _chat_json's standing same-model retry — the call itself
  landed in both cases. The pins were widened with it in
  TestEmber11FreeTierFallback.
- Caption box spans the Export ready container (Dec 8 2026,
  Kasra's order): in the Demo + CTA editor's Export ready
  card, the Caption, hashtags, cover box (PostKitSection)
  left the right-hand column beside the video — where the
  space under the video stood blank — and now stands below
  the video's row across the container's full width. Its
  contents, order and behaviour are unchanged; the video
  row (player, meta line, download row, cover text and
  style blocks) stands exactly as before. Smoke-pinned.
- The Moment drives HookSnap's location; the Location pick
  is removed (Dec 8 2026, evening, Kasra's order): HookSnap's
  PLACE AND WARDROBE row loses the LOCATION slider and its
  New options link whole — the row stands on Voice, Moment
  and Wardrobe. resolve_hook_location now always reports
  the app's choice: the Moment's named place when it names
  one (the standing rule from "The Moment's named place
  wins" above, unchanged), else the hook call's own model
  place when handed in, else derive_location_for_moment.
  A stored hook_location_pick (incl. legacy rows) rules
  nothing on HookSnap — ignored at resolution and at the
  submit rebind, and the page stops writing it; the column
  stands as stored data. This supersedes the Location
  pick's role in the Dec 8 Moment entry above: the slider,
  its value line following the Moment's place, and the
  pick-based wardrobe grounding are gone; the wardrobe
  refresh grounds on the same resolved place as before
  (the Moment's named place, else the app's choice). The
  section gate reads the Wardrobe pick alone, as it always
  behaved (the pick term rested on "App chooses"). Create
  is untouched — it never called the resolver, and its
  location behaviour stands byte-identical. Pinned in
  test_hook_location_app_chooses.py and the render smoke
  (the slider's own pins retired with it, tombstoned in
  place; one new pin asserts its absence). The crossed-pair
  API pin in test_hook_cta_api.py was amended with it: its
  "saved place wins" seat was the legacy pick ruling
  through the location column, and the hook call's own
  place leads there now.
- The wardrobe wearer pick (Dec 8 2026, evening, Kasra's
  order): a per-project Woman/Man toggle ("Clothing for")
  stands above the clothing options in the wardrobe section
  on HookSnap and Create, and again at both pages' presenter
  photo step — the same stored value (wardrobe_wearer,
  migration step 23, a closed set validated in the studio
  PATCH). Clothing-only: with a pick standing, the standing
  wardrobe lists are that wearer's set
  (DIRECTION_WARDROBE_BY_WEARER in template_library, per
  group) and a wardrobe refresh is written and relevance-
  judged for the wearer as well as the audience; the voice,
  the place and every other pick never move, and no
  video-facing text names a gender (ADR 0089 untouched — the
  wearer words live only in the lists, the refresh prompt
  and the judge). Unset is byte-identical to before. A CHANGE
  of the pick clears the project's wardrobe pick in the same
  save — the direction pair's wardrobe seat and the outfit
  frozen in a stored strategy's scene — so an outfit chosen
  under the other setting can never reach filming; resending
  the standing value clears nothing. Pinned in
  backend/test_wardrobe_wearer.py and the render smoke.
- Preview size lock (Dec 9 2026, Kasra's order): the Demo +
  CTA editor's preview frame carries a box of its own — the
  one width token (--demo-cta-frame-w: min(100%, 380px)) and
  the 9:16 ratio, the same in every card state, so the five
  settings cards can never resize the preview. This
  supersedes the stage-measure half of the Nov 30 2026
  shared-height entry: the stage (still flex-1, still
  centring the frame, the columns still sharing one height)
  no longer sizes the frame — the size-container rule, the
  249px stage floor and the frame's 140px floor are gone,
  and the stacked frame spends the same token instead of
  the 52vh budget. Framing, playback, seek, the warnings
  above and the timeline below are untouched. The editor is
  shared, so the lock stands on Create's Demo + CTA step
  through the same code. Pinned by the render smoke's lock
  check, which measures the box with all five cards
  collapsed and each expanded in turn.
- Hook carries her next step + the lock-in block + caption
  and cover hooks (Dec 9 2026, Kasra's order): the spoken
  hook line now states her brief next step in her own words
  after the race (her act, never the app or its outcome),
  superseding the Dec 6 2026 withhold-the-resolution law in
  the shared block and the coverage judge. The first
  sentences after the hook form a lock-in block — confirm
  the promise on the same topic, proof early drawn only
  from the profile's recorded facts, never invented —
  judged silently at the plan seat (bounded script-only
  rebuild, exhaustion ships). The post kit caption's first
  line is a hook in the video hook's voice. Cover text
  follows the merged formula: subject named first, race
  and cost carried, no punctuation, no joining words, at
  most two lines when drawn. Pinned in
  backend/test_script_lock_in.py and
  backend/test_caption_cover_formula.py.
- Energy pick (Dec 9 2026, Kasra's order): a third
  per-project pick beside Voice and Wardrobe — Steady /
  Lively / Bold (template_library.ENERGY_LEVELS, migration
  step 24) — steering the whole performance (voice, face,
  hands, body; face, hands and body only when silent) in
  the strategy and plan prompts and in a priced section of
  every render prompt. It rests on LIVELY — the one
  deliberate exception to the left-stop default rule,
  recorded where the default is defined; an unset or stale
  stored value resolves to Lively on read, in planning and
  at render. It stands on HookSnap's Place and wardrobe row
  and in Create's direction row beside Voice, and the
  Create voice way asks it like Moment and Shape. Pinned
  in backend/test_energy_pick.py, the EnergyControl Jest
  tests and the render smoke.
- Energy line moves into the hint (Dec 9 2026, Kasra's
  order): the Energy pick's one line no longer stands
  under the slider — it lives in the PickInfoHint beside
  the title, on demand like every other pick's, restoring
  the Nov 27 2026 no-standing-explainer rule with no
  exception. The words are unchanged; stops, default,
  placement and steering are untouched. Pinned in the
  EnergyControl Jest tests.
- The last three Kallaway tips (Dec 9 2026, Kasra's
  order): the four S's are completed inside the coverage
  judgment — Subject already rides coverage and THE
  GROUND, Speed rides the surfaces' budgets, and STAKES
  (the line carries what the trying costs her; her stated
  next step is not itself stakes) and SUPER CLEAR (the
  line reads one way only) stand as named charges beside
  PLAIN WORDS and BEFORE THE APP, on the same verdict,
  corrected by the same loops on both surfaces — no
  second gate. The shared block gains the POWER PHRASE
  bullet: one fresh, twisted, high-punch phrase of one to
  three words in the hook line — a soft steer, never a
  gate, and plain words win every fight. And the opening
  carries one planned VISUAL BEAT — a lean-in, a gesture
  toward the camera, or the hook's object brought into
  frame — planned where the scene and filming instructions
  are written (the strategy and plan prompts' visual-beat
  block, HookSnap's hook_action bullet), fitted to the
  scene and the hook's object, riding into every render
  prompt as the strategy's own hook_action words. No fixed
  visual-beat section stands in the render prompts, on
  measured evidence recorded in backend/test_visual_beat.py:
  the squeezed tiers have no room for added fixed text, so
  the restatement gives way and the beat steers through
  the planned words. Pinned in backend/test_hook_four_s.py
  and backend/test_visual_beat.py; the strategy prompt
  ceiling moves measured to 61,950.
- Cover round (Dec 9 2026, Kasra's order): the Export
  ready card draws the cover live on its preview — the
  resolved cover text over the finished video, wrapped by
  the painter's own wrap (getHookLines at the cover's
  width), in the picked cover font, accent and size and
  the standing text style's paint, centred on the
  painter's 70% seat — reading the same state the cover
  build reads, so the preview cannot drift from the
  downloaded PNG. The card's video Download button is
  removed; the cover download and the History seats
  stand. Inside the card's caption box the cover text
  stands at the hashtags' right (PostKitSection's
  pairHashtagsCover, passed only at this seat); every
  other seat keeps the stacked rows. Pinned in the
  render smoke and overlays.test.js.
- History dropdowns (Dec 9 2026, Kasra's order): the
  History filter bar's status and kind controls are
  app-drawn dropdowns (AppSelect in the shared filter
  skin), superseding their Nov 27 / Nov 30 2026 slider
  forms — "all should be drop down, no toggles here".
  Same seats in the secondary group, same choices, same
  URL params, same filtering; only the control changed,
  and no slider or toggle stands in that bar. The
  wrapper seats keep their id, data-value and
  data-active. Pinned in the render smoke (the amended
  slider checks carry the supersession; a dedicated
  check holds the dropdown form and the empty bar).
- Call budget (Dec 9 2026, Kasra's order): every user
  generation runs under a raw-request budget and a
  wall-clock deadline, charged at _post_chat — 24
  requests / 300s for a HookSnap hook, 48 / 600s for a
  Create plan (strategy and post-kit carry the plan
  budget on their own runs), three times the measured
  clean paths. A stopped generation makes no further
  calls: judges stand down, correction loops stop, and
  gates that raise on exhaustion ship the best settled
  draft they hold; only a generation with no draft at
  all still fails. Every verdict-only call (the _judge_*
  set and the Craft evaluation) makes ONE attempt at
  medium reasoning; writers keep their attempts and
  extra-high. Every generation correction loop runs
  two attempts (three before): draft, coverage, opening,
  hook-line, shift, answer, lock-in, editorial. No
  prompt words, charges or judging standards changed;
  the Dec 8 Ember fallback stands verbatim. Pinned in
  backend/test_generation_call_budget.py.
- Gender pick, one seat, one button (Dec 9 2026, Kasra's
  re-scope, superseding the two-seat half of the Dec 8
  2026 wearer entry above and the same day's "keep both
  seats" tap): the Clothing for pick now stands ONLY in
  Place and Wardrobe, above the clothing options, on
  both pages — the presenter photo section carries no
  seat at all, on either page. The one seat is ONE
  button whose face shows the current pick: one push
  flips Woman ↔ Man in place, the first push from no
  pick picks Woman, and no push clears back to no-pick.
  The stored value and its closed set, unset behaviour,
  the flip's clothing re-deal and old-outfit clear, the
  filming guard, the neutral lines and the untouched
  Voice all stand exactly as the Dec 8 entry records.
  Pinned in the render smoke (the wearer checks
  rewritten under the new form, the direction-row
  slider count amended with the supersession).
- Preview phone mockup (Dec 9 2026, Kasra's order): both
  Demo + CTA previews — the editor's stage frame and the
  Export ready player — stand inside the landing page
  header's exact phone mockup. The phone is one shared
  component now (components/PhoneMockup.jsx) worn by all
  three seats, header included, and its skin stands once
  in index.css (the .phone-mockup rules: the bezel body,
  the screen, the notch, the home bar, the sheen — the
  header phone's own declarations moved whole; the hero's
  rules keep only its layout, its size and float, and its
  look is unchanged). The phone wraps the previews without
  resizing them: the stage seat spends the Dec 9 lock's
  token plus the bezel's 20px and the frame's own rule is
  untouched, the Export seat spends the player's 300px
  cap plus the bezel, and the live cover overlay stands
  in the same screen over the player's box, its seat
  values untouched. Pinned in the render smoke (two new
  phone checks; the hero process check's skin assertions
  and the Export container check's row read amended with
  the supersessions recorded).
- Regenerate icon (Dec 9 2026, Kasra's order): every text
  link that dealt a fresh selection or regenerated a
  section's output now stands as ONE shared icon button
  (components/studio/RefreshIconButton.jsx) — the cycling
  arrows alone on the face, the action's name in its
  accessible label (and hover title), the arrows spinning
  while its own deal runs, disabled through the flight.
  Seats: the direction picks' and the Moment's refresh
  (ReviewPanels, both pages), the Result refresh's link
  face (HookPicksControl), Regenerate angles and Shuffle
  (SelectionPanels), the templates Regenerate (Create),
  the post kit's Regenerate, and Generate a new hook
  (HookSnap) — the same handlers, the same fresh deals,
  the same testids. This supersedes ADR 0382's icon + text
  face and the Nov 29 2026 pulse at those seats (the busy
  signal is the spin now; .refresh-icon-spin in index.css,
  reduced-motion gated like the pulse). NOT converted:
  the Buffet (its word is Kasra's own name for the
  control, ADR 0308 — it keeps its icon + name face and
  its pulse), the rewrite assists (one drafted line for
  accept/dismiss, Sparkles by design), and every filled
  Button (Render it again, Regenerate plan, the bar).
  Pinned in Jest (the component's own suite; the picks
  link-surface test amended) and the render smoke (the
  ADR 0382 check rewritten under the new face, the pulse
  family's source leg and the HookSnap busy check
  re-pinned on the spin, supersessions recorded).
- Buffet converts to the icon (Dec 9 2026, Kasra's
  decision, later the same day — superseding the NOT
  converted seat in the entry above): the Buffet on the
  Create surface stands as the shared RefreshIconButton
  like the other eight seats — the cycling icon alone,
  the spin as its busy face (its Nov 29 2026 pulse is
  gone), same seat beside the Result label, same staging
  (ADR 0320), same handler and fresh deal, same testid.
  The name Buffet (ADR 0308, Kasra's own name for the
  control) stands in the button's accessible label and
  hover title alone. Pinned in Jest (two new picks tests)
  and the render smoke (the icon check's Buffet leg and
  the pulse check's Buffet leg + source leg amended,
  supersessions recorded).
- Combined round (Dec 9 2026, Kasra's order — six pieces,
  one push): (1) the Demo + CTA editor preview's locked cap
  goes 380px → 240px (--demo-cta-frame-w; video 240×427,
  phone ~260×445), the lock itself unchanged, the Export
  phone untouched. (2) Clothing for unstacks from the
  wardrobe column into its own area beside Wardrobe on both
  pages — HookSnap's row is five areas on the quint,
  Create's place row seven on the new sept spelling, its
  demo row five on the quint; layout only, no text changed.
  (3) Every slider toggle takes one unified smaller size
  (track 7.5rem × 1rem, knob 1.5rem × 0.75rem, the knob's
  seat math moving with it; the HookSnap pick-body floor
  moves 2px with the track), and the sept's divider channel
  narrows to 1rem a side so the seven-group row keeps its
  stops clear at the narrow one-line widths — Kasra's
  no-overlap rule, pinned as stylesheet arithmetic in the
  smoke. (4) The lean fix: when the camera setup as it
  stands at generation time resolves to Fixed, the opening
  visual beat's lean-in is off the menu — the beat rules
  block, both plan/strategy prompts and HookSnap's
  hook_action clause steer to a gesture or the hook's
  object; the render-time conflict guard stays as the
  safety net, and a free camera keeps the lean. (5) The
  backdrop forces the fixed camera end to end: the Camera
  setup group is not rendered while the demo stands (the
  stored pick is never rewritten and returns with the
  group), the plan/strategy generation reads the effective
  setup through studio's _generation_camera_setup, and
  _submit_generation forces fixed on its working copy for
  demo renders (hook_cta exempt, as before). (6) The
  wizard's sticky bar gets spacing only: more cluster
  padding, a wrap with the cluster capped at its row, the
  guidance line on its own row below sm, the action at a
  full tap height — its words, behaviour and text font
  (text-sm, no font utility) untouched. Pinned in the
  backend suites (visual beat, demo backdrop) and the
  render smoke (two new checks; the direction-row, lock,
  slider and wearer checks amended, supersessions
  recorded).
- Demo + CTA left column simplified (Dec 10 2026, Kasra's order,
  approved from a mock): all five editor panels share one
  skeleton — header row (title, the panel's switch, a state
  summary while closed), tightened body, one-line slider rows,
  and the Font / Style / Animation disclosures in one select
  row (the open one spans the row). Base clip & look and End
  Card stand on the same skeleton and row structure. The
  Second clip panel stands only while a second clip is in
  use; a slim add row carries its doors otherwise. Undo/Redo
  are icon-only buttons in the toolbar's left group. The
  preview column carries the same panel marker; its frame
  token and behaviour are untouched. No wording or behaviour
  changes.
- Combined round 2 (Dec 10 2026, Kasra's order — six pieces,
  one push): (1) Export ready shows the cover, not the video:
  the phone holds one still frame of the finished export with
  the cover text painted on it (coverImage's pickCoverFrameTime
  names the auto-picked seat, buildCoverFrameBlob builds at a
  named seat, buildCoverBlob stands on both), the founder moves
  the seat with the Cover frame slider, and the cover download
  delivers the shown still's exact blob. A Download full video
  button stands beside the cover button, delivering the export
  blob — superseding the Dec 9 2026 removal. The live cover
  overlay and its CSS are gone whole. (2) Removing the second
  clip clears the preview at once: removeAppend hands the
  transport back to the base (pause, base seat, scoped replay
  cancelled, playhead clamped, repaint owed), and the preview
  painter paints the added segment only while a sequence
  stands — a stale element ref can never reach the canvas.
  (3) The transition picker's title reads "Transition" (label
  and accessible name; the pick is unchanged). (4)+(6) Post
  copy and Plan context share ONE container in History
  (superseding the ADR 0153 pair and its stretch): the kit
  leads, the context folds in under it as one row of fields
  (dividers above and below each part; two-up at the 1080px
  card breakpoint, stacked below it), and the kit's caption
  contains its own length (.post-kit-caption caps and scrolls)
  so no caption can set a neighbour's height anywhere the kit
  stands. The pair's only standing seat was History — the
  Demo + CTA kit carries no context panel beside it, so the
  merge lands where the pair stood and the containment lands
  on the shared kit. History's Work buttons stack, each on
  its own full row, and the skeleton mirrors both changes.
  (5) The Second clip panel stands only while a clip is in
  use; while the slot is empty one slim add row (demo-cta-
  second-door) carries its doors and drop target, and the
  trim card under the preview follows the same rule (it
  stands only while an added length stands).
- Opening Tools (Dec 10 2026, Kasra's order): one new row
  named "Opening Tools" in the hook area on both pages,
  holding four add-only on/off tools — Belief-breaking hook,
  Cost-first opening, Charged middle beats, First-frame
  match — all off by default and inert while off. HookSnap
  carries belief, cost and frame (charges has no seat there:
  no script middle); Create carries all four. The tools ride
  their own project columns (migration step 25) beside the
  hook picks, read by _hook_steering_block and
  _plan_steering_block, and each steer is threaded through
  the draft prompt, the bake-off, the correction loops and
  (frame) the visual beat fold — never a new prompt section,
  so the render fit guarantee stands. Belief and cost are
  LINKED (one lead owns the hook's first clause; turning one
  on turns the other off, with a note saying why), and the
  backend keeps the same precedence as a safety net: belief
  leads, cost rides as stakes. Cost is COST-FIRST ONLY — its
  result half is refused by the settled no-payoff law, and
  every cost steer carries that refusal. Belief yields to a
  Question Shape pick and outranks Create's HOOK FORM block;
  the standing Opening pick leads first everywhere. Charges
  are dealt by sentence role (proof on the action, stakes on
  the problem/insight, contrast on the shift) inside the
  plan's writing rules — no new judge loop. The frame match
  is decided on the finished line and folds into the
  existing visual beat sentence on the plan, strategy and
  HookSnap seats; while cost stands, the frame promises the
  cost only. Pinned in backend/test_opening_tools.py, the
  control's Jest suite and two render-smoke checks; the
  _hook_cta_steering pins in test_plan_create_picks were
  amended (the helper now hands the tools payload over too).
- Cover text position + two more accents (Dec 10 2026, Kasra's order):
  Export Ready gains a position control for the cover text — an
  up/down stepper standing TO THE LEFT of the Export phone with a
  Reset position under it. The stored value is a step count
  (coverOffsetSteps, riding the overlay taste and the edit draft
  beside the other cover picks); one step is 2% of the frame
  height from the standing 0.7 centre, and coverImage's
  coverOffsetYForSteps clamps the painted centre so the whole
  block stays inside a 5% safe band at each edge — at zero steps
  the offset is the standing coverOffsetYForCentre value exactly,
  so an untouched project builds the identical cover. The still
  key carries the steps, so the preview and Download cover paint
  the one position. ACCENT_SWATCHES gains amber (#ffb02e) and a
  near-black (#17181c) after the standing five — seven dots in
  every accent row; no default reads the list. History renders no
  painted cover of its own, so nothing changed there. Pinned in
  coverImage's Jest suite, the frontend-logic gate and two
  render-smoke checks.
- Audit fixes, bundle A — editor truth (Dec 10 2026): restoreEdit
  now reconciles the second slot's derived state with the
  restored entries — when a restore (draft load, undo, redo)
  brings entries other than the ones standing, the reported run
  (appendMeta), the summary name, the probed lengths
  (appendVideoMeta), a lone clip's URL/element seat and any
  standing sequence player are dropped at the funnel, and the
  rebuild effects report the restored run; a restore of the very
  entries standing leaves their derived state untouched. The
  direct Remove path (removeAppend) is unchanged. Removing one
  entry from a standing sequence (removeAppendItem, the library
  pop-up's unpick in toggleAppendAsset) now routes through
  shrinkAppendSequence: removeAppend's transport discipline
  scaled to what remains — the added segment pauses, the scoped
  replay ends, the playhead clamps inside the remaining run
  (the seat returns to the base when the clamp lands inside
  it), and the reported run and name are recomputed from the
  remaining entries at once, the same values the rebuild
  computes. Pinned by two render-smoke drives (undo/redo of a
  sequence-shape change; a mixed sequence's partial removal
  with the playhead parked in the removed entry, its rebuild
  held pending).
- Audit fixes, bundle B — frozen words (Dec 10 2026): a render's
  own words are frozen on its generations row at submit
  (migration step 26): hook line and script (the repaired plan
  words the render speaks), cta, objective, audience, demo
  brief, voice and sound directions, content_angle_id, the
  resolved hook_moment, kind and surface. The verdict bundle,
  the History cards (and the client search over their fields)
  and the post-kit materials are served entirely from that
  record — a re-plan can no longer rewrite an old render's
  judged words, headline, Plan context or regenerated copy.
  Pre-step rows are backfilled from their projects at the step
  (NULLs only, so a retried step never clobbers a frozen
  record); Demo + CTA export rows inherit the parent render's
  record with its post kit. The serializer pops the frozen
  record from generation payloads; the detail read restores
  the joined project demo_brief it has always carried.
  Fixture correction, same round: three older tests stubbed
  or seeded the kit loader's old live-project seam (the
  identical-materials stub, the loader SQL pin, the legacy
  story seed) — their rows now carry the frozen record the
  way submit and the backfill write it; no production code
  changed for them.
- Opening Tools enforcement (Dec 10 2026, audit fix Bundle C):
  the four toggles now hold deterministic teeth at the
  selection seats — `_opening_lead_issues` /
  `_script_charges_issues` in ai_service.py, lexical checks in
  the hard gates' spirit, no new model judge, call budgets
  unchanged. The lead filters both bake-offs and the plan
  hook-line gate (which stands down logged when the settled
  hook's only failures are the lead — a plan is never refused
  over an add-only toggle); the charges trigger and bind the
  plan craft correction and every plan guard's candidates.
  Every rewrite seat carries the tools (studio hands them to
  all roles): the hook rewrite and the whole-script remake
  hold their lead/charges as acceptance rules, and a middle
  line keeps the charge its sentence was dealt. The plan-less
  strategy prompt carries the plan steering block and its
  acceptance gate holds the same checks. All toggles off,
  generation is byte-for-byte as before. Pins:
  backend/test_opening_tools_enforcement.py.
- Audit fixes, bundle D — generation gates (Dec 10 2026):
  the lock-in gate runs last, so its correction candidates
  are now held to the answer gate's win — the certified
  outcome's key-term charge and the answer judge — before
  adoption, and a candidate the answer judge cannot verify
  never displaces the settled script (the settled script
  already passed that gate). The strategy stamp records the
  generation-effective camera setup
  (`_generation_camera_setup`), the read-side currency judges
  that same value (a backdrop flip marks the strategy stale
  on read, before any render attempt), and the spend
  boundary accepts a strategy built for either the effective
  setup or the standing pick — they differ only while a demo
  backdrop stands — and refuses a stamp matching neither.
  HookSnap's opening correction answers to the displacement
  bar every other seat stands on: a rebuilt set whose hook
  line differs from the settled winner ships only when it
  outscores it on the craft scorer (the craft correction's
  own call); a rebuild returning the winner itself displaces
  nothing. The fixed-camera guard's matcher covers the
  prompt rule's full family (bend/move toward the camera,
  a standing lean-in) and no longer scans hook_dialogue,
  which is spoken words, not a direction. Pins:
  backend/test_audit_bundle_d_gates.py. Fixture corrections,
  same round: four corrected lines in
  test_hook_opening_gate.py now also beat the winners they
  displace on the shipped scorer (the photographed set's
  lead 56 → the gasp line 59; action 53 → 60; feeling
  48 → 50), and the word-swap set's rebuild keeps the
  bake-off's own winning line and diversifies around it —
  the corrections those tests scripted predate the bar and
  scored under it; no production behaviour changed for them.
- Picture fixes (Dec 10 2026, audit fix Bundle E): the
  backdrop presenter layer keeps its source's aspect —
  `_presenter_layer` fits inside `presenter_box`'s seat
  (height-led exactly as the seat resolved, width-led only
  when the seat's own width was capped by the canvas), so a
  wide return composites undistorted and a vertical source
  composites byte-for-byte as before; pins:
  backend/test_backdrop_aspect.py. The cover seek has to
  land: `seekTo` waits a slow seek out across retries and
  reports a seek that never lands, the pick scores only
  landed candidates and refuses when none land, and the
  named-frame build refuses instead of painting a stale
  frame — the refusal rides the card's standing cover error.
  One measurement truth for the cover text: `wrap` breaks a
  word wider than the measure (the estimator mirrors it),
  the bounds report widths uncapped, the cover paints and
  measures under one line cap (`COVER_MAX_LINES`), and an
  over-tall block's centre clamps to the safe band's middle,
  never the raw 0.7. One standing wrap pin corrected with
  the fix: at scale 2 THOUGHTS measures over-wide in the
  estimator and now breaks. The near-black cover accent
  carries a warning in the Cover style block
  (`coverAccentContrastIssue`, read off the painter's own
  recipe) — flagged only, never blocked or changed.
- Housekeeping fixes (Dec 10 2026, audit fix Bundle F, the
  last of the 23): a database restore no longer silently
  discards newer data — `restore_database` snapshots the
  target's standing state first and returns that safety
  snapshot, the CLI compares the snapshot's and target's ages
  out loud before restoring, and in Turso mode the CLI warns
  that its seat is the local embedded replica, which syncs
  only inside the app process and can lag the primary. The
  cover text's position steps are per-video state, not taste:
  they seed from the standing centre only, their one home is
  the editor's per-video draft snapshot, the taste write drops
  any leaked value from its buckets, and nothing reads the
  field from prefs. The submit seat carries a ceiling
  backstop: an assembled prompt over the model's prompt limit
  is refused before the provider call and before any row is
  written (a builder-fit defect net; at/under the ceiling
  passes untouched — the ADR 0327 fit refusal stays removed,
  and its old absence pin in test_generation_api now stands
  on the backstop). The backstop's first catch was real: the
  silent-hook assembly can land over the ceiling at the
  tightest tier (the silent restatement's weight outruns its
  fit floor) — a builder fit matter for a later round; the
  two silent voice tests raise the recorded ceiling out of
  their way, since their subject is the voice pick.
  CTA copy variants and their active seat ride the edit
  snapshot and undo. The second clip's two drop seats carry
  distinct testids (append-door-drop-zone for the slim row),
  and the drop seat belongs to the hovered tile alone — a
  drag over the area around the tiles appends at the end.
  History delete removes the backdrop presenter take and any
  adjust candidate in both stores. The curated-template sync
  compares the outcome column, so an outcome-only library
  edit reaches existing databases.
- Opening Tools placement (Dec 10 2026, Kasra's order,
  approved from the exact before/after mock): on Create's
  Review & submit step the Opening Tools card leaves the top
  of the step, beside the Shape pick, and stands in the
  Script panel directly under the Remake the script button.
  Placement only — the card's words, switches, draft wiring
  and what the tools steer are unchanged, HookSnap's seat is
  untouched, and nothing else on the step moves. The smoke
  pin follows the card: it now proves the seat (same panel
  as the remake block, its next sibling) beside the standing
  four-tools / rests-off / leads-linked behaviour.
- Export cover grouping (Dec 11 2026, Kasra's order,
  approved from the exact before/after mock): the Export
  ready card's insides regroup — the file line, the hook
  readback and the download row stand above, unchanged and
  in their standing order, and below them one inset panel
  (`export-cover-panel`) holds the cover text position
  stepper, the phone and every cover control together
  (Cover frame, Cover text, Cover style), the controls
  beside the phone inside the panel, so the shape and the
  frame are judged in one look. Grouping and order only:
  every word, label, control, testid and behaviour is the
  standing one — the frame slider still drives the still
  and the Download cover output byte-for-byte, the stepper
  still moves the painted text in its safe band — and the
  post kit below the panel is untouched. The smoke suite
  gains one pin: the panel holds the five cover seats, the
  card's top stands above it in order, on the source and on
  one driven export's landed DOM.
- Combined round (Dec 11 2026, Kasra's orders): the shared
  spoken-line block gains the verb-fit law (the verb's pace
  must fit the Moment/Result picks — a quiet Result may open
  still and plain; racing is never the default reach) and the
  both-ends settled-loss law (a completed-loss opening is
  refused like the settled ending; the cost rides only as a
  live "before it…" threat, her next step still carried) —
  one block, so generation and the clearer-hook rewrite are
  held alike; the strategy prompt ceiling moves measured to
  63,350. The unified selection design (Kasra's approved
  mock, same day) lands inside the Hook container and Place
  and Wardrobe on both pages: every list pick is ONE
  drop-down button showing only its current choice with a
  chevron (PickSelect.jsx; its menus carry the full list —
  the slider's standing-stop caps do not bind a menu),
  columns stand between polished hairline dividers that
  fade at both ends, and one shared info line under the row
  — its space always reserved — names only the pick just
  changed (PickRow). Opening Tools wear the closest
  single-button face a multi-toggle allows: one button
  showing the row's state, opening a toggle panel
  (aria-pressed per tool, the lead link untouched); on
  HookSnap the block stands immediately before the picks
  row in the Hook card. Clothing for is the drop-down with
  the rest pattern (the button reads "Not set" until picked;
  nothing writes unset). PickSliders stand unchanged
  outside these containers. The hook line's birth
  selection (migration step 27, `hook_birth_picks`): the
  HookSnap hook endpoint and the Create plan stamp the picks
  they consumed; the regeneration icon writes under the
  stamp (the endpoint's use_birth_selection applies it to
  the working copy only), a freshness Generate button in
  the accent face stands beside the line while live picks
  differ from the stamp (Create's stands by the Review hook
  line and fires the direct plan regeneration), the
  clearer-hook rewrite steers from the stamp, and the
  HookSnap stale note names the Generate button. Unstamped
  lines keep the session-flag behaviour until their first
  generation stamps them.
- Prompt refit — the silent restatement is priced whole, and
  the tightest tier has floors of its own (Dec 11 2026,
  Kasra's order, after his live 4,382 refusal at the submit
  seat): `_silent_floor_extra` prices the performance, opening
  and audio swaps at the form the budget selects, and
  `_silent_label_camera_extra` prices the hook line's label,
  the hook camera move and the tightest final beat where they
  stand — the old floor priced one passage of five and the
  tightest tier none at all, so its walk fitted blind and a
  saturated silent hook build bottomed out over the 4,090
  ceiling. `TIGHTEST_PROMPT_FLOOR` /
  `FIXED_TIGHTEST_PROMPT_FLOOR` (and the single-pass pair,
  `SINGLE_PASS_TIGHTEST_PROMPT_FLOOR` with its own measured
  silent swap) are measured like the other pairs and pinned
  by remeasurement in test_prompt_refit.py; both builders'
  tightest walks size their step from the tier's own floor.
  At that tier only, the silent seats state their rules once:
  the performance's no-phone rule in one clause (Kasra's verb
  list and the selfie reason stand), the opening without the
  mouth clause the performance heads, the short hook-line
  label, the camera move without the acting restatement, and
  the selfie final beat carrying its own bans alone. Full and
  condensed prompts are unchanged, hook generation is
  untouched, and the submit backstop stands as the guard.
  The two API voice tests no longer raise the recorded
  ceiling to 8,000: their silent fixtures fit the real one
  now, and the tests stand as that proof.
- PickRow fix round (Dec 11 2026, Kasra's orders, from his
  live screenshots): a pick button stays inside its own
  column — inside a pick row the trio cells stretch their
  contents (`.pick-row.section-trio > *`), so the button
  fills its column and a long name ellipsizes inside it,
  the full text standing in the shared info line on
  selection; the fading dividers are unchanged. Every head
  in a pick row stands at the one fixed height (`.pick-head`,
  2rem), so no button sits lower than its neighbours.
  Every pick shows at most THREE options (Kasra's universal
  three cap): `MOMENT_OPTION_LIMIT` and `FOCUS_LINE_LIMIT`
  are 3, the direction refresh deals exactly three (prompt,
  schema and cleaning agree), the frontend derivations and
  standing sets slice at three, and the refresh takeover
  budget is three — re-dealing still cycles fresh options,
  and lines past the cap wait for the next refresh as
  before. With three at most, the pick menu carries no
  max-height and no scroller. In Demo + CTA, the Customize
  head stands at the left above the whole select row in
  both the Opening text and End Card sections, and the
  cells' label-height top padding is gone.
- Second prompt refit (Dec 11 2026, Kasra's live 4,416
  refusal): the first refit's floors were measured on builds
  with no assets, an empty brief and no must-not list, so
  whole seats stood unpriced — the person anchor, the
  must-not section, the sacred words' labels, the WHERE
  place carrier. The tightest walk now measures each
  build's own seat extra from its bottomed-out assembly and
  tops the tier's floor up with it (`_measured_seat_extra`,
  both builders); standing walks keep their analytic
  floors. The fattest seats carry tightest forms of their
  own (header, handoff, openings, role headings, the
  script/micro/block/template labels, the silent
  performance and audio lines, the must-not prose, the
  wardrobe, the moment line, the person anchor, a short
  scene-motion line, the WHERE label "WHERE — one place:";
  the tightest camera move's sharpness clause alone gives
  way to the framing's own sharpness statement standing
  directly above it). The story screen text and the final
  beat's ending are bounded at their source (200 / 120),
  and the place and moment clips are bounded at the
  assembler (120 / 150 — past the bound the field holds
  prose, not one dealt line). Floors re-measured: segment
  1975 / fixed 2004, single-pass 2886, silent extra 284.
  Pins: `test_prompt_fit_seats.py`; three
  backdrop-continuity goldens (create_2400, hook_6800,
  hook_4090) re-based seat by seat against the pre-change
  tree, the other three unchanged.
- Corrective retry at the refusing seats (Dec 11 2026,
  Kasra's order): a generation seat that checks the writer's
  reply hands the exact refusal reason back and rewrites
  inside the same call — two corrective rounds (three
  writes), the rewrite seats' bound, inside the standing
  call budgets, which do not grow. The plan-less strategy
  acceptance (spoken ceilings, Opening Tools lead/charges),
  the post kit (hashtag gate, model-cover formula, missing /
  over-limit / linked description) and the caption preview
  (missing / over-limit / linked description) now correct
  before they refuse; every check is exactly as strict, in
  the standing order, and the standing errors raise only
  when the corrections fail. The seats that already
  self-corrected (hook draft and coverage loops, the three
  rewrites, the cover suggestion, the plan gates, the
  outcome layer, direction refresh) are unchanged.
- Hook layout round (Dec 11 2026, Kasra's orders, from his
  live screenshots): the Opening Tools leave their own
  full-width row and stand as a column of the hook picks
  row itself — HookSnap's row is Result, Shape, Opening,
  Opening Tools on the quad spelling; Create's tools leave
  the Script panel for the plan tab's picks row beside
  Shape (the pair spelling). The tools gain a row form
  (`inRow`): the head wears the one fixed head height, a
  flip names itself in the row's shared info line, the
  link note stands in the column; the standalone form is
  untouched, and `nextOpeningTools` is untouched. The
  reveal clip fix rides along: `.section-reveal-inner`
  clips only while the wrapper reveals — at rest its
  permanent clip cut every pick menu opening near a
  revealed card's foot (Kasra's Opening menu showed only
  Action; Feeling and Reaction stood past the cell's
  bottom edge). Pins re-set to the new seats and counts
  in the render smoke; Jest pins the row form and the
  Opening menu's whole standing set.
- Create opens a chooser (Dec 12 2026, Kasra's order,
  approved from a mock): the sidebar's Create entry lands
  on a new page at /choose before either flow — two equal
  .surface cards in one row. The left card is the HookSnap
  flow under the name this page gives it, Quick Hook (the
  rename lives on the card alone; the page keeps its name,
  route and behaviour), routing to /hook-cta; the right is
  Full Video, routing to the wizard at /create, which keeps
  its route so every deep link into it stands. Each card
  carries its subline, exactly three check-chip bullets and
  one button (accent for Quick Hook, the secondary pill for
  Full Video — ADR 0336's one outlined face). Everything on
  the page is the standing design system (PageFrame,
  PageHeader, IconTile, the checklist's check chip, the
  shared Button) and it paints no background of its own:
  AppShell's .hero-wash stands behind it like every page.
  The sidebar entry keeps its label, icon and testid, stays
  lit inside the wizard via alsoActive, and the draft
  shortcut keys on its testId rather than its route.
- Info line removed whole (Dec 12 2026, Kasra's order,
  stated as a standing law: "all the information belongs
  to its designated UI and toggle not sit outside anywhere
  else"): the shared info line under every pick row — the
  Dec 11 design's text-on-selection line, reserved space
  and all — is gone on both pages, at every PickRow seat
  (HookSnap's Place and Wardrobe and The Hook rows,
  Create's direction row and plan-tab hook picks row),
  and the Opening Tools' standalone form loses its own
  line the same way: a flip or a pick writes no text
  outside its own toggle, and the button's summary face is
  the flip's whole report. The announce context
  (PickInfoContext / usePickAnnounce) is removed with it;
  the tools' link note stands in its column, unchanged.
  The "Plan default: …" lines go too — under HookSnap's
  row, and in Create's Wardrobe column, where the line
  carried the plan's whole direction sentence rather than
  the toggle's own value. A pick's full value lives only
  on its button face and in its menu; the eye hints
  (PickInfoHint tooltips, on demand) are untouched. Pins
  flip to absence in the render smoke and the three Jest
  suites (PickSelect, OpeningToolsControl,
  HookPicksControl).
- Opening Tools birth default (Dec 12 2026, Kasra's order):
  a fresh project is born with Cost-first opening and
  First-frame match "on" — both create paths
  (create_studio_project, create_hook_cta_project) write
  them in the INSERT, beside the voice pick's explicit
  "talking". A default, not a lock: flips save through the
  update path as before, a cleared tool stays cleared, and
  rows born before this order keep the tools they carry —
  the default enters only at birth, never on read
  (resolve_opening_tools is untouched). The one-lead link
  holds from the default set: turning belief on turns the
  standing cost off, the frame match rides free. Pins: the
  stored-picks tests in test_opening_tools.py (both create
  paths + the cleared-stays-cleared round-trip), the plan
  editorial call-count pin clearing the birth tools first
  (a standing cost lead spends its own gate attempts), the Jest
  default-face set, and HookSnap's fresh-face smoke (Create's
  smoke opens a saved all-off project and still reads it so).
- Caption completeness + post-kit cut-off recovery
  (Dec 12 2026, Kasra's order): a description that stops
  mid-thought — no finished sentence at its end — never
  ships from either caption seat: the kit and the preview
  check the ending with the standing checks, hand the
  reason back, and rewrite inside the same tap (length
  stays free under the 2,200 limit; the Dec 5 settlement
  stands). A write cut off before its JSON closed is one
  failed write inside the same tap: the next write
  carries a part-by-part budget charge (description full
  and complete, pool 12–15 short tokens, cover 3–5
  words), and only a flow cut off on every write raises —
  as a standing budget error, never the raw "cut off
  after 12000 tokens" text. The caption seats pass
  _chat_json a retry note that budgets the parts WITHOUT
  shrinking the description, replacing the standing
  under-25-words economy at these two seats only; every
  other caller keeps it byte for byte.
- One divider system (Dec 12 2026, Kasra's order): the
  Place and wardrobe pick rows' polished line — a 1px
  --hairline fading at both ends — is now every divider
  in the app, vertical and horizontal. `.section-pair` /
  `.section-trio` draw it as a ::before on the following
  area's edge (ADR 0364's centered geometry unchanged;
  its smoke pins follow the mechanism), the History
  card's internal lines (media column, context row,
  feedback wrapper) wear it in index.css, and every JSX
  seat that drew a solid hairline divider now wears
  `.divider-fade` / `.divider-fade-b` / `.divide-fade` /
  `.divider-fade-line`. A box's own border (cards, inset
  panels, page-frame edges) keeps the solid hairline.
  The render smoke sweeps the JSX for the old solid
  spellings so no second divider design can grow back.
- Combined design bundle (Dec 12 2026, Kasra's order —
  the divider round above plus four more, one push):
  Export ready carries two download buttons only (full
  video first and strongest; View in History is a small
  link beside In History), the cover text is dragged on
  the phone itself (no stepper; Reset position a small
  link under the phone; the same steps value, fence and
  save path), stands once (the kit's duplicate row is
  hidden at this seat), the accent row shows the hex
  only for the picked colour, and text size is the
  slider alone (no S/M/L presets). Demo + CTA's columns
  stand independent at half width each, its cards
  numbered 1–5 in build order with the first carrying
  more weight. Every pick area named in the notes order
  carries a short standing explanation in the Opening
  Tools note's face (Voice excepted — its no-line orders
  stand). The toggle sweep finishes: the editor's five
  pickers, both resolution picks, the pair-form Shape,
  the Result pop-up, the Voice and Direction pill forms
  and the remaining switches (Voice way, the editor's
  three section toggles) all wear the one drop-down
  button; fixed vocabularies keep their whole set in the
  menu so every option stays reachable, and History's
  status filter already stood as a dropdown. PickSlider
  and PickPills remain exported, with no standing seat.
- Sidebar HookSnap entry removed (Dec 13 2026, Kasra's
  order): the standalone HookSnap link leaves the sidebar
  model whole — entry, hooksnap-nav-link testId and the
  Zap icon import (its only seat). The page, its /hook-cta
  route and the chooser's Quick Hook card are untouched;
  the page is reached through the chooser alone. The
  render smoke now pins the entry's absence and the six
  surviving entries' order.
- Result matched to the Moment (Dec 13 2026, Kasra's
  order): the Result (outcome) refresh now carries the
  page's resolved Moment pick — HookSnap is the only
  surface that offers the refresh (Create has no Result
  pick or refresh; its Shape + Opening Tools row is
  untouched). The writer's charge names the picked
  Moment and holds every fresh line to be an outcome OF
  that situation, and a moment-fit gate in the coverage
  gate's own shape (same transport, strict verdicts,
  three bounded attempts, silent judge leaves the layer
  standing) charges a line that does not tie, by name,
  before coverage takes its standing last pass;
  exhaustion fails the refresh loudly and the old set
  stands. No Moment carried — the refresh is byte-for-
  byte the one it was: no block, no judgment call, the
  standing budget. Flipping the Moment pick re-deals
  nothing and spends nothing; the next refresh matches
  the Moment standing then.
- Demo + CTA re-edit continues (Dec 13 2026, Kasra's
  order): a saved Demo + CTA export named at
  /demo-cta/:id resolves to the render it was made
  from (its prompt_used parent, followed as a chain,
  openable hops only — `demoCta/resolveOpenTarget.js`),
  so the History door reopens that render's editor
  session and its draft — the last edited state —
  instead of a fresh editor on the baked export. A
  source that is gone or cannot open falls back to
  the export itself; plain renders, the standalone
  route and the wizard's finishing step are unchanged.
- Page titles match the chooser (Dec 13 2026, Kasra's
  order): the page the Quick Hook card opens is titled
  "Quick Hook" and the page the Full Video card opens is
  titled "Full Video" — PageHeader titles, both pages'
  loading labels (in-page and bundle fallback) and the
  hook page's load-failure fallback carry the card names.
  The chooser's own title stays "Create"; routes, test
  ids, component names and behaviour are unchanged. The
  render smoke pins both titles and the renamed faces.
- Voice guide hears, reads the Audience section whole, hugs
  its border, shows its state (Dec 13 2026, Kasra's orders):
  the hearing spans up to four recognition sessions (a pause
  is not a miss) and a microphone refusal is named, never
  counted as a miss — the walk notes it and hands the pick to
  the tap. A parked angle pick is not an answer: the walk
  asks the Audience angle question over it and reads each
  angle's title AND basis subtitle, the card's own words. The
  missed strip's border hugs its text (w-fit). The Now asking
  tag's icon follows the turn: question mark while asking,
  ears while listening.
- Stepper bar polished, total removed (Dec 13 2026,
  Kasra's order on his approved mock): the Create rail's
  standalone total readout (studio-progress-pct, the
  railPct mean of the segment shares) is removed whole —
  no digit stands to the right of Demo + CTA, and railPct
  itself is gone. The four segments take the bar's whole
  width in equal shares, divided by the fading hairline
  in its vertical spelling (.rail-segment), their
  percentages centred on one shared line, and the active
  segment wears a thin accent underline
  (.rail-active-line), superseding ADR 0322's
  no-underline half; the progress-fill ban stands. Every
  word, per-step share, lock and behaviour is unchanged;
  the smoke pins the total's absence and the new faces.
- Plan context row (Dec 13 2026, Kasra's order): in the
  History record's Plan context, Wardrobe moves up beside
  Audience and Location — the wide-card fields grid now
  runs three columns, so the three stand on one row and
  any further fields wrap under them. Layout only: words,
  values, order and the fading-hairline lines untouched;
  narrow cards still stack the fields in one column. The
  render smoke pin follows the three-column template.
- Voice hearing must prove itself (Dec 13 2026, Kasra's
  live report and "fix" order): the Listening face and the
  tag's ears stand only on the microphone's own start event
  (`onOpen` in `lib/voiceWay.js`) — never on the walk's
  intention to listen — with an "Opening the microphone"
  face while a start is unproven. A start that neither
  opens, errors nor ends inside the open window is stopped
  and counted; a span in which no session ever opens ends
  as the named miss "not-open". The whole span is bounded
  (LISTEN_WINDOW_MS): a session that hangs open over a
  silent capture is closed and reported as "no-sound",
  through the standing retry machine. A missing microphone
  ("audio-capture") ends the hearing at once by name, like
  a refusal: the bar states the failure in plain words and
  hands the pick to the tap. The logic checks pin the
  hearing's bounds with fake timers; the render smoke pins
  Kasra's exact case (parked angle, spoken "1", first
  angle picked, no click) and the cannot-open face.
- Cost-first lead binds the HookSnap draft (Dec 13 2026,
  Kasra's order): Bundle C held every selection seat to the
  toggled lead but exempted the draft as the incumbent, and
  the exempt incumbent shipped his line with the cost at the
  end and the feeling leading. The draft loop's bill now
  carries the lead charge beside its hard gates — charged by
  name, rewritten in the same generation, refused on
  exhaustion like the loop's other charges. Create's settled
  plan hook already answered to the same charge at its gate;
  both seats are pinned in test_cost_first_lead.py.
- Generation wait repaired (Dec 13 2026, Kasra's order): no
  raw post outlives its generation — inside a budget a post
  is capped at the budget's remaining wall clock, so a hook
  write answers by its 300-second deadline with its best
  settled draft instead of minutes past it; the cap binds
  only there, every other post is the post it always was.
  A hook write's two closing judges (coverage, opening) are
  asked in one breath over the same settled set and each
  gate consumes its own verdicts as before; the opening
  reuses its verdicts per line for lines coverage left
  standing, and judges a coverage-rewritten set fresh. On
  both hook pages a wordless failure (no server detail) is
  not believed until the row is re-read: a version past the
  click's, carrying the new work, is adopted in the same
  tap; a server-answered failure stands on its own words.
  HookSnap's flight face declares the wait and tracks it
  (busyEta's hook entry), as Create's plan face already did.
- Generate a new hook sits beside the HOOK LINE title
  (Dec 13 2026, Kasra's order): on Hook + CTA the re-roll
  icon stands to the RIGHT of the hook line editor's title,
  on the title's own row — the editor's `titleAction` seat
  (`hook-line-title-row`) — superseding its old seat in the
  button row below the line. Same icon, same label, same
  click, same spinning face; the first generation's button
  and the freshness Generate keep the row below, and the
  error line is unchanged. Hosts that pass no titleAction
  (Create's Review) render the title exactly as before.
  The render smoke and the editor's Jest tests pin the seat.
- The two flows carry their chooser names everywhere they
  show (Dec 14 2026, Kasra's order): HookSnap stands nowhere
  visible — the Dashboard's door card reads Quick Hook — and
  Create as a flow name reads Full Video at the sidebar's
  entry, the Dashboard's door card and the chooser's loading
  label. The chooser page's own title stays Create: the page
  offers both flows, so the Full Video name would misname
  it. Routes, test ids and every internal name are unchanged;
  plain-verb Create (a video, a profile, an account) is
  untouched, and the "Create Video" link wording stands as
  the standing deliberate seat it already was.
- Card titles take the title face (Dec 14 2026, Kasra's
  order, approved from a mock, then extended app-wide by
  his word): a card or container title that stood in the
  default font at its line's own size — separated from the
  text under it by weight alone, the app's one text colour
  being shared by both — now takes the standing title face
  (the chooser cards' step: font-display at text-base,
  semibold, tracking tight; the angle title's basis line
  gains a step of air, mt-1). Seats: the Audience angle
  cards, the goal cards and the template cards on Create's
  Audience step, the Dashboard destination cards, the
  MissingRequirements lead, History's stage notice,
  Analytics' next-take lead, and HookSnap's "More from
  this generation" heading. Every word and every face
  under a treated title is unchanged; the render smoke
  pins each treated seat and the basis line's untouched
  face.
- Explanations live behind the eye (Dec 14 2026, Kasra's
  order): the standing notes under Result, Shape, Opening,
  Opening Tools, Moment, Clothing for, Wardrobe (each page
  its own words) and Location are removed; every one of
  those words now sits behind the PickInfoHint eye beside
  its title, Result's eye speaking its note's sentence.
  The Opening Tools link line rides the hint's text while
  a lead tool stands on, and no link note stands. Energy's
  eye already carried its line and stands unchanged.
  Camera setup and Backdrop keep their standing notes —
  this round did not name them. DirectionSelect's seat
  prop is `info` now, not `note`.
- Mic ask + the guide's one female voice (Dec 14 2026,
  Kasra's live report): the walk asks the browser for
  microphone access itself the moment it stands
  (`requestVoiceMicrophone` — getUserMedia, audio only, the
  grant released at once), because the hearing's reliance on
  the recognition's start never surfaced a prompt on the
  founder's machine and nothing was heard. A refused or
  missing microphone is read from the ask before any hearing
  opens: the no-hear note names it, the pick goes to the tap,
  no Listening face stands. The guide's voice is a woman's on
  both speech paths: the made voice names one library voice
  by default (`VOICE_SPEECH_DEFAULT_VOICE`, Sheila — English
  (US), female; env still wins), and the device pick reads
  the voice names' own markers — a marked woman's voice
  first, an unmarked English voice behind her, a marked
  man's never — and keeps the one pick for the whole walk.
- The reading bar leaves, the section lights (Dec 14 2026,
  Kasra's order): the Voice way shows no top bar — no
  "Now asking" strip stands over the step. The current
  question's own section wears the indigo outline
  (`.voice-now`, the missed light's treatment) while the
  guide reads or asks it, one section at a time, moving
  with the walk, and the walk's faces — the no-hear note,
  Opening the microphone, Listening, Working on it, the
  heard line and the missed strip, every word unchanged —
  stand in a small strip inside that section; tapping the
  strip takes control of the turn and hands the pick to
  the tap. The Shape question's target names its standing
  seat again (`plan-shape`; the slider name it carried
  matched nothing since the toggle sweep). The guide's
  device voice is the app's own playback voice — the
  Listen pick, the platform-default English voice — never
  a marked man's: where the default is a man's, the
  marked woman's voice stands in as before. The made
  voice's Sheila pin is the app's one named voice and
  stands unchanged.
- Voice pause toggle (Dec 14 2026, Kasra's order): a Pause
  toggle stands beside the Voice way switch while the way
  is on — the drop-down's own face, sized to its word —
  and holds the guide's playback where it stands: the
  made voice's audio pauses, the device voice's queue
  pauses, and a turn still being made when the pause
  lands stands loaded and silent until Resume starts it
  from its first sound. While the hold stands the walk
  freezes — no new speaking, no hearing opens — and the
  current question keeps its light. The hold binds one
  turn: a landed pick, a finished turn, a fresh turn, a
  stop, a new step and switching the way off each clear
  it, so no later sound inherits an earlier question's
  pause.
- Judges reason at high (Dec 14 2026, Kasra's order):
  the verdict-only calls — every `_judge_*` judgment and
  the Craft evaluation — think at high instead of medium
  (JUDGE_REASONING_EFFORT), raised from the depth his
  Dec 9 2026 call-budget order set. The writers and the
  plan chain keep extra high, the temperature keeps 0.4,
  and no judge's prompt, charges, standards, attempt
  count or budget moves — only the depth it thinks at.
  The call-budget pins and the payload sequences in
  test_ai_json_calls.py pin the new depth and the
  untouched seats beside it.
- One pass, one budget + the ladder's top rung (Dec 14
  2026, Kasra's order): the plan+strategy pass ran its two
  stages under two separate plan budgets (48 requests and
  ten minutes apiece) behind one tap whose client timeout
  is ten minutes whole — the 5:38 screenshot's wait. A
  budget scope now joins a live scope of the same label,
  and the one-pass endpoint opens the plan budget around
  both stages: one ceiling, one deadline, the plan stage's
  closing craft evaluation inside it too, and a strategy
  stage the budget stops answers with the settled plan
  (the strategy panel's rebuild is the recovery).
  Standalone stages keep their own fresh budgets. The
  same day's coverage refusal: the gate's Dec 7 ladder
  composes three rungs but the Dec 9 two-try bound handed
  the writer one rung per try, so the strongest rung —
  the hook as the problem itself — was dropped whenever
  all three stood, the freshest missing piece with it.
  The last try now carries the whole ladder; the refusal
  itself stands word for word (no convicted line ships),
  pinned in test_plan_wait.py.
- Paid Ember 1.1 switch (Dec 12 2026): EMBER_1_1_MODEL now
  names the paid Ember 1.1 listing (meta/muse-ember-1.1;
  $0.07 in / $0.35 out per million, Meta's published list
  price, verified on the live OpenRouter listing the same
  day) ahead of the free window's Dec 15 close; every writer
  seat follows the one constant, so nothing else about
  generation moves. The Dec 8 fallback stands untouched by
  Kasra's standing rule — 1.1 first, always; the old Ember
  only as the one failure retry — superseding the Dec 8
  build's "remove when paid exists" notes. Pinned in
  test_ai_json_calls: the paid slug asserted at every seat,
  and the free variant's string scanned for across the
  whole backend (built in the pin, never written).
- Unified spacing + drop-down reach (Dec 14 2026, Kasra's
  order, mockup waived — "Just do it"): inside panels the
  blocks sat squeezed (his seat: the Visual & audio
  direction panel's blocks at 12px, the pick row crowded
  12px under the goal cards) while page sections breathed
  at 24px. One scale now, app-wide: page sections and the
  stacks between blocks (labelled groups inside a panel or
  step) stand at 28px; cards in a grid stand 20px apart;
  a pick card's own padding is 20px; stacks inside one
  block (a label over its field, a title over its line)
  never move. The seats: PageFrame space-y-6 → space-y-7
  on every page (Analytics, AppProfileDetail, AssetLibrary,
  BrandSetup, CreateChooser, CreateVideo, Dashboard,
  DemoCtaStudio, GenerationHistory, HookCta, NotFound —
  the content wrappers and the loading PageFrames and
  PageSkeletons frames with them); CreateVideo's step-0
  stack space-y-3 → space-y-7, audience-goal-step
  space-y-4 → space-y-7, the Visual & audio direction
  Disclosure space-y-3 → space-y-7, step-2 stack
  space-y-3 → space-y-7, the plan-failed and still-missing
  panels space-y-4 → space-y-7, the plan stack space-y-4
  → space-y-7, the templates grid gap-3 → gap-5 — and
  the gate family moves with the still-missing panel:
  the angle gate's body (SelectionPanels) and the render
  gate's two panels (CreateVideo) take space-y-7 too, so
  every gate keeps the one shared spacing the gate check
  pins;
  SelectionPanels' goals grid gap-3 → gap-5 and the goal
  and template cards p-4 → p-5; Dashboard's checklist
  tiles gap-3 → gap-5; AppProfileDetail's and BrandSetup's
  section-group stacks space-y-4 → space-y-7;
  AssetLibrary's search list stack space-y-4 → space-y-7;
  HookPicksControl's picks stack space-y-4 → space-y-7;
  HookSnap's hook editors area space-y-4 → space-y-7;
  Demo + CTA's settings column gap-3 → gap-7; and
  index.css's .surface-step .inset-panel padding 16px →
  20px (.surface-step's own 20px, the global .inset-panel
  20px and the tight 12px .surface-step-tight step all
  stand). design_guidelines.md's scale table moves with
  it. The same report's reach fault: a drop-down opening
  near the page bottom opened downward under the wizard's
  sticky bottom bar and hid a choice. PickDropDown now
  measures at open — the room below its button, cut at
  the bar's top edge wherever the bar stands — and opens
  upward (.pick-select-menu-up, data-placement on the
  menu) when that room cannot hold the list and the room
  above is larger; options, order, words and wiring are
  untouched, pinned in PickSelect.test.jsx. The wizard
  canvas gains pb-24 so a step's last block — the
  presenter photo section's lower rows — can always
  scroll fully above the bar. Left standing by name: the
  pick rows' divider channel (ADR 0364's geometry), the
  Demo + CTA preview column (its height is budgeted), the
  gap-4 card grids (angle cards, chooser, Dashboard
  destinations — the ladder names the 12px grids), and
  every stack inside one labelled block.
- Camera owns the scene's framing (Dec 14 2026, Kasra's
  order): a Fixed strategy the writer composed against the
  pick — "Fixed medium close-up framing … full head with
  headroom", the setup's own words wrapped around a
  close-up the setup forbids — reached the founder as the
  render guard's refusal, for a line the app itself wrote.
  The scene's camera_angle and framing schema seats stood
  empty; they now carry the picked setup's own framing
  terms (Fixed: head-to-mid-thigh, full head with
  headroom; Handheld selfie: waist up, hair never
  cropped), switched on the resolved pick the way the
  mechanism block's camera rows already switch. At
  generation a Fixed strategy's two scene camera fields
  are reconciled to the setup's own statements before
  the guard runs — judged field by field with the
  guard's own matcher, no model call spent — while every
  other field keeps ADR 0317's one repair, and hand
  edits still meet the guard itself at review and
  render, its message word for word. Pinned in
  test_fixed_camera_strategy_repair.py.
- Direction refresh vocabulary bind (Dec 15 2026): a fixed
  camera's location refresh failed live twice — the ADR
  0257 steering stated the indoor rule in prose while the
  endpoint's filter is lexical, and natural indoor offers
  (a couch, a bed, a window seat) carry no signal word, so
  both attempts filtered to nothing. The steering now
  names the classifier's own indoor vocabulary
  (template_library.indoor_location_signals) and the
  format examples turn indoor under a fixed camera; the
  filter itself is unchanged. Pinned in
  test_direction_options_refresh_fixed.py.
- Moment drives the wardrobe (Dec 14 2026, Kasra's order):
  the resolved Moment now reaches wardrobe generation as a
  binding input on both pages — Quick Hook's picked Moment
  rides the refresh request, Create's angle-led moment is
  resolved by the endpoint from the angle it already reads —
  so the writer's prompt names the situation and holds every
  outfit to its setting and customs, and the standing
  relevance gate judges the set against it too (a funeral
  moment takes dark formal clothing; his live case was
  offered a pink hoodie with leggings). No moment resolved,
  the prompts and the gate are byte-identical to before;
  a hand-picked wardrobe is never overridden. Pinned in
  test_wardrobe_moment_fit.py.
- One-minute plan cap (Dec 14 2026, Kasra's order): the
  plan+strategy pass opens its budget at
  PLAN_PASS_DEADLINE_SECONDS = 60 — one tap answers inside
  a minute with its best settled work; the standalone plan
  and strategy budgets stand. Two repairs ride with it:
  the coverage gate's Dec 9 budget exception is removed
  (a convicted hook never ships, at any deadline — the
  gate raises), and the strategy handler re-raises a
  budget stop unconverted while a budget is live, so the
  pass's settled-plan answer reaches it instead of a 502.
  The pass's client timeout is 75s; the busy faces declare
  60 and the bar's elapsed reading holds at the cap.
  Pinned in test_plan_cap.py.
- Drop-down rows stand apart (Dec 14 2026, Kasra's order):
  in an open drop-down the picked option's indigo fill and
  the hovered option's highlight are both full-bleed row
  fills, and the menus stacked their rows with no gap, so
  the two fills touched edge to edge and read as one
  collided highlight whenever the mouse rested beside the
  picked option. Both shared menus — .pick-select-menu
  (the pick rows) and .app-select-menu (every other
  drop-down in the app) — now lay their rows out as a
  flex column with a 4px gap, so the panel surface always
  stands between two fills. The picked face, the closed
  button, every word, order and pick behaviour are
  untouched; the render smoke pins the gap on both menus.
- Pick row in two rows + one menu width (Dec 15 2026,
  Kasra's orders, the split approved from a mock): Create's
  direction groups crowded on the one seven-group row —
  five of the seven values stood cut off and the Clothing
  for heading wrapped — so they stand on two rows of the
  quad (Camera setup, Voice, Energy, Backdrop above;
  Location, Clothing for, Wardrobe below, fourth seat
  open), the section's space-y-7 rung between them, no row
  names. The sept/quint spellings stand in the stylesheet
  unworn, like the sext. And every pick in the section
  opens the same menu: the shared menu sized itself to its
  widest option, so the picks' menus stood at three
  widths — a rule scoped to the section now fixes its
  menus at 18rem. Words, order and pick behaviour are
  untouched; the render smoke pins the two rows, the
  seats and the one menu width.
- Spacing scale, second pass (Dec 15 2026, Kasra's order):
  the first pass left the 16px card grids standing by
  name, and the founder's eye still found the sections
  tight — his seat the angle cards, crowded at 16px
  under their own heading. Measured against the ladder,
  the seats below it were few: the angle cards grid,
  the chooser's two cards and the Dashboard destinations
  (all card grids, so the ladder's 20px grid rung, not
  its 16px list rung) rise gap-4 → gap-5, their loading
  mirrors in PageSkeletons with them; and the Create
  angle step's outer stack — the one step stack the
  first pass missed, standing at the inside-one-block
  12px between the step's blocks — rises space-y-3 →
  space-y-7 like its sibling steps. The separation he
  named between the angle cards and the direction panel
  under them already stood at the ladder's 28px inside
  the audience-goal block; it does not move. Everything
  else measured at or above its rung, or inside one
  block, and stands: the pick rows' divider channel,
  the Demo + CTA preview column and its two-column
  frame, History's record rhythm, and every labelled
  block's own stack. design_guidelines.md's scale table
  names the widened grids.
- Sidebar chooser link reads Create again (Dec 15 2026,
  Kasra's order): the /choose entry's label returns to
  Create, restoring ADR 0324's one-word label after the
  Dec 14 2026 flow-name round had it read Full Video for
  a day. The chooser's own title already read Create, so
  the link and its page agree again. Route, icon, testId,
  hint and every other label stand; the render smoke pin
  moves with the label.
- The stand-in woman is the natural-class one (Dec 15
  2026, Kasra's order): the guide must sound much more
  human. The made voice already runs Fish Audio's
  flagship engine (S3 Pro — the provider's own top tier,
  above S2.1 Pro and S2 Pro), and its voice library is
  untiered community uploads, so no library swap could be
  named more human on the provider's own evidence; the
  Sheila pin stands. The device fallback was the seat
  passing over the human grade: where the platform
  default cannot serve (a man's, or none), the stand-in
  ladder preferred a local voice over a remote one, class
  unseen, so the standard desktop woman (Zira's class —
  no class word in the name) spoke ahead of the
  providers' named natural/neural class ("Microsoft Aria
  Online (Natural)"). The stand-in ladder now reads the
  class: a natural-class woman first, then the standard
  women local-first, then an unmarked English voice; the
  app's own default voice still stands first of all, and
  a marked man's voice is still never the pick. Pinned
  in check-frontend-logic.cjs (VW13/VW14 beside VW5/VW10).
- The profile question joins the walk (Dec 15 2026,
  Kasra's order): the load seats the first approved app on
  its own when the link names none, so an app could stand
  picked before the founder chose anything — and the Voice
  way read that standing pick as an answer and never asked
  which app the video is for. The profile pick now parks
  the way the angle pick does: a parked profile leaves the
  question standing, read with its choices, until a pick
  through selectProfile — a tap or the walk's own apply —
  clears it. A link-named profile and a resumed draft's
  stored profile are not parked, the same standing the
  resumed angle keeps. Pinned in the render smoke beside
  the parked-angle checks.
- Font colour beside Accent (Dec 15 2026, Kasra's order,
  approved from the mockup): Demo + CTA and the cover each
  gain a Font colour row directly under their Accent row —
  the same seven swatches, painting the letters only; the
  underline and the end card's handle chip stay the
  accent's. The pick stands unset ("") until chosen, and
  unset paints exactly what the accent recipe painted
  before, so every existing look, draft and export renders
  unchanged; tapping the standing swatch returns it to
  unset. The cover keeps its own pair, seeded from the
  video's pick like its accent. Saved looks keep both
  colours and each look chip shows its two; a look with
  no font colour stored restores the unset pick. The
  cover's contrast guard reads the colour the words will
  wear and names it when a font colour stands picked.
- Plan context takes the box (Dec 15 2026, Kasra's
  order): in History's record panel the post copy's
  fields stand in the shared `.inset-panel` container
  while Plan context's fields stood flat beside them.
  The context fields now wear the same `.inset-panel`
  class, so the two stacked sections read as one
  family. The post copy's container is untouched; the
  context's heading, columns, words, order and its own
  divider lines stand exactly as they were — only the
  box is new. The render smoke pins both fields lists
  standing in the one container class.
- The two sections take the box (Dec 15 2026, Kasra's
  order): inside "The strategy behind the piece" every
  explanation group wears its own nested `.inset-panel`
  box, while "The two sections" — the hook and middle
  readouts the founder acts on — stood flat between
  them. The group now wears the same box face its
  siblings carry (`group inset-panel space-y-3`). The
  box is visual only: the group stays open, never
  collapsed, as the panel's standing rule holds; its
  label, rows, order and words are untouched, and
  nothing else in the panel moves. The render smoke
  pins the two sections standing in the box inside the
  standing strategy-panel check.
- Post copy takes the row (Dec 15 2026, Kasra's
  order): in History's record panel the post copy's
  three fields stacked one per row; the two short
  fields now share one row under the caption — the
  hashtags at the left in the wider seat (two
  thirds), the cover text at the right (one third),
  the ladder's 20px between them — and stack back to
  one per row on narrow widths, hashtags first. The
  caption keeps its full-width row; the fields'
  labels, values and copy behaviour are untouched,
  and every other seat the kit stands in keeps the
  stacked rows. The wide stage is the record's alone
  (`pairHashtagsCoverWide` / `.post-kit-pair-wide`);
  the render smoke pins the pair standing under the
  caption inside the standing record-container check.
- One nest for the copy and its context (Dec 15 2026,
  Kasra's order): in History's record panel the Plan
  context fields stood in a second nested box under
  the post copy's, under a "Plan context" heading
  with a target icon. The fields now close the post
  copy's own fields box — caption, the hashtags/cover
  pair, then the context fields in one `.inset-panel`
  nest — the second box is gone, and the heading and
  its icon are removed whole; the fields name
  themselves. A row with no kit standing keeps the
  fields in their own box below, heading-less the
  same way. Inside the nest the fields' per-cell top
  lines and closing foot line are removed — nothing
  stands above them there, so the lines only floated;
  a list wearing its own box keeps the Dec 12 lines
  whole. And the three columns share Audience's
  measure: each cell's title and value pack at its
  top on the one gap, so the titles stand on one
  line and the values start on one shared line. The
  fields' labels, values and one-row layout are
  untouched, and every other surface stands as it
  was. The render smoke pins the one box holding
  all four groups, with no heading standing and the
  nest's line and spacing rules in the stylesheet,
  inside the standing record-container checks.
- Unified starting point (Dec 15 2026, Kasra's
  order): one starting point app-wide — inside a
  container a label and its detail begin on the same
  left line, the post kit's CAPTION seat the
  yardstick. The audit found two seats off the line.
  The App Profile group bar wore the 16px row rhythm
  (its `md:px-6` utility is layered and could never
  land over the un-layered primitive) while its body
  and every sibling card stand at the card rhythm,
  so the bar now carries `.profile-group-bar` in
  index.css (12px block, 20px inline, 28px from
  768px) and the group's title starts where its
  content starts. Analytics' reasons rows pull
  their 8px hover padding back out (`-mx-2`), so a
  row's words start on their card's line with its
  title. The editor sections' stale 20px comment is
  corrected to the 16px row rhythm those seats have
  always worn. Named systems stand untouched: the
  row rhythm itself, the tight step (ADR 0328), the
  trim density, the masthead's icon margin, the
  timeline rail, the ledger. The render smoke pins
  the two fixes and the yardstick.
- Hook softening check (Dec 15 2026, Kasra's order, the
  design agreed Dec 12 2026): every generated hook line
  answers to `_hook_softness_issues` before it stands — a
  hard race word (the race and rush stems, in their spoken
  forms) charges the line by name, and the writer rewrites
  it softer inside the same generation, never shipping a
  convicted line silently and never adding a user-facing
  step. The charge rides the standing bills at every seat:
  the HookSnap draft loop's `_line_issues`, the plan's
  `_plan_hook_line_issues` and its bake-off filter, the
  clearer-hook rewrite's acceptance, and the plan-less
  strategy's acceptance. There is no toggle: the check
  binds with every opening tool off. A line with no hard
  word takes the exact path it took before, at every seat.
  Pinned in test_hook_softening.py.
- Aim panel removal (Dec 16 2026, Kasra's order): the
  "What this is aiming to leave them with" panel — the
  template's outcome line and its honesty guardrail —
  no longer stands above the hook on Review, in any
  state. The template's outcome still feeds generation;
  only the presentation is gone. The render smoke pins
  its absence.
- Voice way seat + one goal voice (Dec 16 2026, Kasra's
  live report): the Voice way switch's wrapper on Create
  is sticky — top-14 under the shell's mobile strip,
  lg:top-0 where no strip stands, wearing the strip's
  frosted face — because the row stood in the plain flow
  with no top-edge protection and ended cut off at the
  viewport's top edge in the angle step's working scroll
  position; its flow seat at rest is unchanged. And the
  angle step's "Pick a goal — tailored templates are one
  click away." line is removed whole: it repeated the
  sticky bar's pill for the same state, and the bar is
  the one voice for the next step. The render smoke pins
  both: the seat's sticky classes, and no "Pick a goal"
  paragraph in the step while the bar's hint stands.
- Picked angle check (Dec 16 2026, Kasra's order): the
  hook, script and cover stay on the picked angle's
  ground — a model judge (`_judge_picked_angle_ground`)
  reads each line against the picked angle and the
  profile's rival angles, and a convicted line is charged
  by name and rewritten inside the same generation at the
  plan gate (last, raising on exhaustion), the plan-less
  strategy's acceptance, the clearer-hook rewrite, the
  cover suggestion and the post kit's draft; a silent
  judge never refuses, and no rivals means no change.
  Covers take the softening charge too: race, rush and
  the newly named chase charge a cover through
  `_cover_text_issues` at every cover seat, and the post
  kit's approved cover answers to that validation before
  it stands — the verbatim bypass that shipped a cover
  ending in a period is closed; a clean approved cover
  still ships verbatim. Pinned in
  test_picked_angle_round.py.
- Drafts keep their stories on angle regen (Dec 16 2026,
  Kasra's order): a regeneration keeps every derived
  angle a studio_project is built on, re-ranked to the
  back of the fresh set behind the manual rows, so no
  draft loses the angle (and story) it was built around
  and the founder is never handed the repair. Only
  unreferenced derived rows are replaced; manual rows
  survive exactly as before, and generate still runs
  before any delete. `_regen_projects_affected` and the
  regen-impact preflight now count only drafts whose
  angle the regen would actually delete — 0 for this
  flow — and the wizard's warning path stands for any
  future case, it just no longer fires here.
- Review one next step (Dec 16 2026, Kasra's order):
  one screen gives one next step — while a strategy
  rebuild is owed, Review no longer reads done: the
  staleness derivation stands above stepCompletion
  (one computation for bar, rail and body), Review
  reads blocked, so the rail share and the "Plan
  saved" pill fall with it, the body's "Ready for
  generation." line is gated on no rebuild owed, and
  the bar's blocked line names the rebuild in its
  standing words. No rebuild owed: every state,
  share, pill and line reads exactly as before.
- Black panel removal (Dec 16 2026, Kasra's order): the
  Demo + CTA preview frame wears black only once the
  clip's metadata has landed and there are frames to
  paint. A clip whose bytes arrived but whose metadata
  never did stood as a solid black panel with an empty
  canvas over the page; until the metadata lands the
  loading face stands in the frame, and a clip the probe
  names unplayable falls to the empty face. The moment
  the metadata lands, the black frame, canvas and player
  stand exactly as they stood. Pinned in the render
  smoke.
- Labels read in full (Dec 16 2026, Kasra's order):
  no label is cut mid-word with an ellipsis. In his
  live run the goal label read "See Emotion Intensity
  In The Mom…" and the Profile subtitle "Your unique
  facts, audience, an…". Three seats change: the
  sidebar item's label and hint wrap instead of
  truncating (same sizes, colours and leading), the
  wizard rail segment's pick line wraps in full
  instead of truncating, and the section header chip
  drops its max-width cut and truncate so the pill
  grows or wraps with its pick. The full text still
  lives in the aria-labels and titles at the wizard
  seats. Short labels render exactly as before —
  wrapping only bites where the text was being cut.
  The render smoke pins all three seats.
- Angle step copy matches state (Dec 16 2026, Kasra's
  order): the angles aim hint reads the standing pick
  (angleId, the same pick the cards read) — no angle
  picked, it says pick an angle first; an angle picked
  and no goal yet, it names the goal pick as the next
  step ("Angle picked — pick the goal fitted to your
  angle next.", 55 chars, same data-subtitle budget);
  a picked goal still retires the line whole. The
  freshness line, separator and fixed-camera note are
  unchanged in every state. Smoke-pinned in both states.
- Auto shape (Dec 16 2026, Kasra's order): the founder
  no longer picks the hook's shape on either page — the
  Shape control, its Create Review seat and its Voice way
  question are gone whole, and generation resolves the
  shape itself (`resolve_hook_shape` in ai_service.py)
  from the picks already standing, deterministically:
  Cost-first on resolves Question (the hard rule — the
  pairing that hard-failed Kasra's live Quick Hook runs);
  Belief-break resolves Statement; a self-ask angle,
  question-format template or self-ask Moment resolves
  Question; Bold energy resolves Command; otherwise
  Statement. A stored hook_shape is inert — drafts and
  tastes load whole, the value is never honoured over
  the resolution, and the birth stamp records the
  resolved shape (and the energy) so a birth-selection
  regeneration re-resolves the birth shape exactly. The
  cost-first teaching fix rides the same round: the
  cost steering line owns the first clause outright
  (the Opening pick's beat rides behind the cost
  clause) and carries a worked passing example
  (`_COST_LEAD_EXAMPLE`), which the Quick Hook draft
  loop's correction also carries when the cost charge
  fires. The cost check itself, the attempt counts and
  the hard-fail fallback are untouched. Pinned in
  test_auto_shape_resolution.py.
- Clearer-line budget (Dec 17 2026, Kasra's live failure):
  the clearer line truncated live at the rewrite family's
  6000 start AND its doubled 12000 retry — the rewrite
  prompts grew (steering blocks, picked-angle ground,
  Opening Tools) after the 6000 was sized. REWRITE_MAX_TOKENS
  stands at 24000 now, twice the largest budget observed
  to truncate for the family (ADR 0129's standing rule);
  the retry doubles it to 48000. The four founder-facing
  rewrite prompts (hook, line, whole script, cover) each
  carry a brief-thinking line — the answer is the line
  alone — so the budget is spent on the answer, not the
  preamble. Every rewrite check and judge stands
  untouched. Pinned in test_ai_json_calls.py
  (TestRewriteBudget).
- Voice way click panel (Dec 17 2026, Kasra's order,
  approved from the mock): the walk's face is an answer
  panel at the bar's own seat under the Voice way row —
  the portal strip inside the question's section is gone.
  The question stands at the panel's head, its choices as
  numbered buttons (44px digit disc, the choice's name,
  its basis line muted under it); a tap cuts the turn's
  speech and hearing first, then lands through the very
  applyPick a spoken answer lands in — no new write path.
  The question is spoken in lines (`questionSpeechLines`:
  head, one line per choice, the refresh hint last;
  `questionSpeechText` is the same words joined) so the
  button whose line is sounding wears the reading face
  (.voice-way-reading) while the standing pick wears the
  picked face at the same time. Long lists scroll inside
  the panel; a question whose choices are not ready shows
  the standing Working on it face in the buttons' place.
  The section's .voice-now light, the tap watch, the
  say-back, the pause hold and the row's own controls are
  unchanged.
- Voice way band + empty-plan notice removed, segment
  percentages removed, one bar line shortened (Dec 17
  2026, Kasra's orders): the Voice way switch's sticky
  seat wears no face — the frosted band (bg-background/90
  with the blur) behind it is gone, the parking untouched;
  the empty plan's notice panel ("This plan is
  empty") is removed whole — the form still stands down
  in the empty state, the version line names the state
  and the bar's Regenerate plan stays the one action;
  the four progress segments state no percentage — the
  share figure beside the label and in the aria line is
  removed whole (it read "50% complete" beside the
  section's own "1 of 4 done"), state words and the
  segments' behaviour untouched; and the bar's rendering
  line shortens to "Rendering your video — it lands
  here." Every seat is smoke-pinned in its new state.
- One-object rule removed (Dec 17 2026, Kasra's order):
  the hook doctrine's one-object rule is gone whole —
  the hook line no longer keeps one object, the story
  no longer holds an object to the end, and the
  opening's visual beat no longer brings an object up
  into frame (the seat that put a small round
  container in the presenter's hand while she said
  "Dread makes me blank"). The shared block's bullet
  stands as PLAIN EFFORT, VERBS THAT FIT: the plain
  picturable effort, the literal verb-fit law (a verb
  fits what it acts on), the one-read clarity gate and
  the universal structure — body signal grounded in
  time, verb in motion, live-race end, next step
  stated — stand with the object thread cut out of
  each. The same cut runs through the question
  bullet, the first-frame steering, the coverage
  block, judge and corrections, the script-answer and
  lock-in judges and their corrections, the opening
  judge's set rule, the softness charge, the Moment
  line, the plan schema and the post-kit spec. Her
  hands stay empty unless a clip's own demo genuinely
  needs a thing in hand; the demo and the props a
  scene's own actions use are untouched. Pinned in
  test_hook_one_object_rule.py and test_visual_beat.py.
- Backdrop adjust section removed (Dec 17 2026, Kasra's
  order): the Adjust the backdrop step under the finished
  render is gone whole — its live stage, Place it, Pick its
  stretch, Lock it in and Reset, the panel seat that mounted
  it for finished demo-backdrop renders, and the five
  backdrop-adjust client calls. The finished video already
  stands right, so the render, its preview, the post copy
  and Download stand as they were; the backdrop pick that
  makes a render a demo-backdrop render is untouched, and
  the server composite that bakes the finished video is
  untouched. A smoke absence pin stands where the panel
  pin stood.
- Backdrop adjustment in the Generation section (Dec 17
  2026, Kasra's order, approved from a mock): the render
  panel carries one inset panel under the resolution —
  the backdrop pick (the same project field the Audience
  & template step's seat writes, through the same save,
  adopted the same way; never a second state) and, while
  the demo stands with its clip picked, Pick its stretch:
  the adjust section's own trim face over the backdrop
  video, helper line naming the backdrop video. The
  stretch is a per-render choice like the resolution —
  held per project in localStorage, sent on the render
  request only when it carries something and only under
  the demo backdrop — and the submit resolves it beside
  the other backdrop picks (the lock-in's clamps; an end
  not past the start is no end) and freezes it onto the
  generation row, so the persist composite honours it
  off the row exactly as it honours a locked-in adjust.
  A retry carries the failed row's frozen stretch. An
  untouched stretch freezes as NULLs and a place render
  carries none. The panel is a fresh implementation of
  the adjust pattern and shares no code with the
  post-render adjust section, which the removal round
  above takes out whole. Pinned in test_demo_backdrop.py
  and the render smoke's backdrop-panel checks.
- History detail seats (Dec 17 2026, Kasra's order,
  approved from his before/after mock): the History
  record's detail section — the post copy's fields and
  the Plan context fields alike — no longer stands as
  one spec-sheet panel with divider lines. Every field
  stands in its own `.inset-panel` seat on the detail
  grid's uniform 1rem rhythm (`.history-detail-grid` /
  `-pair` / `-three` in index.css): the caption full
  width at the head, hashtags + cover as a pair of
  seats (2fr/1fr from 640px), Audience / Location /
  Wardrobe as three equal seats (from the 1080px card
  container), the demo brief + Goal closing as a pair;
  below the breakpoints every row stacks to one column.
  The seat layout is gated on PostKitSection's History-
  only wide flag, so the render panel and Export seats
  keep the one panel byte-identical; the context fields
  close the kit's grid as seat rows, or stand as the
  standalone seat grid when no kit stands. The old
  `.history-context-fields` list, its cell/foot hairlines
  and `.post-kit-pair-wide` are gone whole; the cells
  keep `.history-context-cell` (label/value packed at
  the top) wearing the seat face. Words, fields and
  behaviour unchanged — layout only.
- History clip fills its height (Dec 17 2026, Kasra's
  order): on the wide card (900px up) the History clip
  no longer stands in its 9:16 box beside a taller
  record, letterboxing off-ratio footage over black.
  The stage takes the media column's leftover height,
  the frame carrying the clip fills it, and the clip
  fills the frame with object-fit: cover, so the two
  sides end level and no black band shows under the
  picture. Cover crops the clip's side edges — the
  taller the record, the more side is cut; nothing is
  stretched. The stacked face below 900px is unchanged
  (contain, complete frame, reserved 9:16 box), and
  the no-clip notice frame keeps its 9:16 geometry.
- Failure close for Quick Hook (Dec 17 2026, Kasra's
  order): the HookSnap draft loop's standing best-reply
  rescue now engages on the one narrowed exhaustion —
  both judged tries spent and the best reply failing
  the cost-first lead alone (every other gate passed
  on it) ships that reply, logged, instead of the hard
  error Kasra hit twice live on Dec 16 2026. The
  two-try budget, the cost-first check and its word
  list, and every other charge's exhaustion refusal
  stand unchanged; a best reply carrying any other
  charge beside the lead still refuses. Full Video is
  untouched. Pinned in test_cost_first_lead.py.
- History cover text editable in place (Dec 17 2026,
  Kasra's order): in History's post copy the cover text
  seat alone gains an edit — the founder can replace
  the frozen kit's cover line where it stands and save
  it through POST /generations/{id}/post-kit/cover-text,
  which rewrites only the kit's cover_text under the
  cover's standing limits (35 characters, 6 words) and
  returns the kit, so the record commits the saved kit
  through the same onUpdated a regenerate uses. The
  caption, the hashtags and every other seat of the
  section (studio output, Demo + CTA) stay read-only
  exactly as they stood; the Export panel still paints
  the same stored kit value, so the edit is the cover
  everywhere the kit is read.
- Export cover text editable on the frame (Dec 17
  2026, Kasra's order): the words painted on the Export
  phone are clickable — a plain click on them opens an
  editor over the frame, and a save writes the value the
  card itself resolves: with a kit standing, through the
  cover-text endpoint into the panel's own kit copy;
  with no kit, through the studio save into the project
  row the card paints — both under the cover's standing
  limits (35 characters, 6 words), so the still, the
  card's cover line and the cover download land on one
  value in every state. The drag keeps the phone: a
  press that travels past a step spends its click on the
  reposition and never opens the editor, and the cover
  line beside the phone stays display-only exactly as
  it stood. Pinned in check-render-smoke.cjs.
- Add Demo sidebar link (Dec 18 2026, Kasra's order):
  the sidebar gains one entry, Add Demo, standing
  directly above History: it opens the standalone
  Demo + CTA editor at /demo-cta, where a founder
  starts from their own uploaded clips instead of a
  finished render — superseding ADR 0324's no-link
  seat for the finishing step. The label is two words
  by his order, the one exception to ADR 0324's
  one-word labels; its hint reads "Your own clips,
  finished here". Uploads and the editor stand exactly
  as they were; the finishing step's seats inside the
  flows are unchanged. Pinned in check-render-smoke.cjs.
- Standalone library picker (Dec 18 2026, Kasra's
  order): the Demo + CTA library pop-up dead-ended on
  "no app is attached" on the standalone route, so a
  founder's already uploaded assets never showed in
  either clip slot. When no app is attached the pop-up
  now reads through the Assets page's own standing
  resolution (lib/profileSelection: the remembered
  app, else the newest approved, else the newest) and
  lists that app's active clip assets; a pick fetches
  the asset's own bytes and lands like any device add.
  The opening messages and the ADR 0274 filing keep
  reading the attached app alone, and an attached
  editor's pop-up is unchanged. Pinned in
  check-render-smoke.cjs.
- Voice way click-only + reading ring inside + three
  in one row (Dec 18 2026, Kasra's order): the walk
  never asks for the microphone and never listens —
  the hearing machinery (requestVoiceMicrophone,
  listenVoiceOnce, the spoken-answer matching, the
  opening/listening/no-hear/heard/missed faces) is
  removed whole, and the numbered panel tap is the
  only answer; the guide's own reading voice, the
  say-back, Pause/Resume and the question's own
  section light stand exactly as they were. The
  reading face's ring now draws inside the button
  (inset shadow on --brand-indigo, border on the
  picked indigo) instead of an outline the choices
  grid's scroll box cut off. A question with exactly
  three choices shows all three in one row at sm and
  up; every other count keeps the standing layout.
  Pinned in check-render-smoke.cjs and
  check-frontend-logic.cjs.
- Voice Guide container + auto-scroll + arrows, choices out
  (Dec 18 2026, Kasra's order, approved from the mock): the
  Voice way is renamed Voice Guide at every user-facing seat.
  Its row stands inside one solid container over the wizard
  (.surface-solid — the section containers' own color at full
  strength; the sticky parking stands), with the guide's icon
  in the standing icon seat, the name, and the On switch in
  the head row. The panel's copies of the choices are removed
  whole — the choices stand once, in their sections, and a
  section tap is the walk's answer through the standing tap
  watch; the guide still reads each question and its choices
  aloud and says the pick back. As the question changes the
  page scrolls on its own to the question's section (the
  sectionTarget mapping, offset by the container's measured
  bottom; smooth, instant under reduced motion; a true step
  change only), and the section keeps the voice-now light.
  Back and Forward in the one pill control bar (Back, the
  filled Pause, Forward) travel the questions the walk has
  stood on, re-reading on arrival and writing nothing; a
  re-pick overwrites through the standing handler. The
  reading ring, dots and the panel grid leave with the
  copies; the dead wizard-section id scroll in CreateVideo
  is removed (it never fired — the sections carry
  data-testid, not id). The guide stands in Full Video only;
  Quick Hook has no walk. Pinned in check-render-smoke.cjs.
- Section light rounded fit (Dec 19 2026, Kasra's order):
  every voice-now light reads as the presenter photo's — a
  rounded border hugging the marked box. The outline's
  construction is unchanged; its corners follow the marked
  box's own radius, so the light effect lends the section
  card's 1rem (.voice-now-round) to any marked box carrying
  no radius of its own — the bare substep and review
  wrappers, the template grid, the pick groups — and takes
  it back with the light. A box carrying its own radius
  (the photo card, the profile's inset panel, the demo
  pick's pill button) is never lent the class; its outline
  follows its own corners as before. Pinned at source in
  check-render-smoke.cjs (the harness loads no stylesheet,
  so a computed radius cannot be judged there).
- Muse Video 2 stands beside HeyGen Video (Dec 21 2026,
  Kasra's order): a second model in the catalog
  (meta/muse-video-2, 720p, 4-30s), offered through the
  standing capability layer and the one render path — no
  second submit. Both render panels carry the per-video
  pick in the one drop-down face when the server offers
  more than one model (HeyGen the default; the pick by
  name and purpose only, no prices); under Muse the one
  voice line stands (it speaks in its own voice; the
  picked voice applies to HeyGen). The endpoint lists no
  frame images for it, so the presenter photo rides as a
  reference image, never a pinned first frame; its audio
  is always its own and the generate_audio field is
  never sent, so a silent pick on it is honoured in the
  save instead — pipeline.replace_with_audio_stripped
  takes the track off the finished clip, and a failed
  strip delivers the clip and says so. Clip length is
  the app's standing length, clamped only outside 4-30s.
  Pinned in test_generation.py (TestMuseVideo2),
  test_generation_api.py (the boundary class),
  test_provider_capabilities.py, test_hook_length.py
  (TestStripAudio) and check-render-smoke.cjs.
- The character's own cloned voice (Dec 21 2026, Kasra's
  order): a "Your voice" seat in the presenter photo
  section — record or upload a ~30s sample that must begin
  with the agreement line read aloud (the server's one
  AGREEMENT_LINE in routers/voice_clone.py, served to the
  seat), Fish Audio clones it direct (backend/fish_audio.py;
  clone-making cannot ride OpenRouter, whose speech route
  speaks the public library under a different account's key;
  FISH_AUDIO_API_KEY gates the whole feature, and without
  it the seat says so and accepts nothing). The founder
  hears the clone speak before keeping it; the sample is
  filed as a voice_sample asset (audio family; the generic
  upload refuses the kind, so a sample never enters without
  its agreement), the profile carries voice_id /
  voice_sampled_at / voice_asset_id (migration step 28),
  and deleting the voice — at the seat or by deleting the
  sample in the library — removes clone and sample
  together. A talking render gains a whose-voice pick
  (project voice_source, "model"/"mine", healed and
  validated like voice_mode) shown only when a saved voice
  stands; resolve_voice_source honours "mine" only on a
  talking render with a voice standing, and the save lays
  the clone's speech over the render in place of the
  model's track (pipeline.replace_with_audio_replaced,
  bounded to the clip's length) on both models — a speech
  or lay-over failure fails the generation with a named
  error, never a quiet model voice. The Assets page gains
  a kind filter (All kinds / Photos / Videos / Audio, the
  standing pill filter face) in its list's control row.
  Muse's in-render sound reference is NOT in this round:
  the capability record stands as it was. Pinned in
  test_voice_clone.py, VoiceModeControl.test.jsx,
  CharacterVoiceControl.test.jsx and
  check-render-smoke.cjs.
- The hook generates as a statement by default (Dec 22
  2026, Kasra's order): no Shape toggle returns — the
  resolution itself changed. resolve_hook_shape answers
  Statement for the cost-first standing and for a self-ask
  angle, plan question-format request or self-ask Moment
  (both resolved Question since Dec 16 2026, which is why
  his hooks kept coming out as questions with no way to
  steer them); belief and the fall-through already
  answered Statement. Bold energy still resolves Command
  — the founder's own explicit energy pick, the one
  standing exception. A stored hook_shape stays unread.
  The Dec 16 reason for the Question rule — a statement
  under Cost-first could not lead with the cost and
  hard-failed his live runs — is answered in the steering
  instead of the form: the cost-lead worked example is a
  cost-leading statement now, and the steering and the
  draft-loop correction teach a plain statement; the
  cost-first check itself was already shape-neutral. The
  belief tool's yield off the cost lead rode the Question
  resolution and reads the cost tool itself now wherever
  a resolved shape stands (_belief_lead_stands), so the
  cost + belief pairing keeps the lead ownership it had,
  and the Dec 17 failure-close rescue keeps its reach.
  Pinned in test_auto_shape_resolution.py,
  test_cost_first_lead.py and test_opening_tools.py.
- The voice reference rides direct to the video model
  (Dec 22 2026, Kasra's order): no other third party for
  voice — the founder uploads an audio clip in the app and
  it goes straight to the video model on the OpenRouter
  key already in use. The clip stands on the character
  (migration step 29; a `voice_reference` asset, filed only
  through its seat in routers.voice_reference, the generic
  upload refusing the kind) beside the cloned voice, and a
  talking render carries it in generate_video's standing
  input_references as the audio entry
  (server.resolve_voice_reference), travelling as a data
  URI the way the founder's photo does — a library asset
  has no public URL. Two carriage rules: the silent pick
  never carries it, and a render whose voice is the saved
  clone ("mine") stays the overlay road's whole. The
  capability record now grants both studio models one
  audio reference (max_reference_audio 1,
  supports_audio_reference): the live model listing
  accepts audio among both models' input modalities (read
  Dec 22 2026), and on HeyGen the clip rides beside the
  pinned first frame — the drop branch keeps audio
  references and drops every other kind exactly as before.
  Whether the model speaks in the uploaded voice, and
  whether HeyGen's endpoint takes the clip beside the
  frame, is settled by the first live render: no key was
  reachable from the build environment, so the route is
  pinned at the wire by faked-transport tests and the Fish
  clone path stands untouched until the live render
  proves this one. Pinned in test_voice_reference.py,
  VoiceReferenceControl.test.jsx and
  check-render-smoke.cjs.
- Tone pick restored on Quick Hook only (Dec 22 2026,
  Kasra's order, superseding the Nov 30 2026 removal above):
  the Tone drop-down stands in The Hook's pick row again,
  between Result and Opening — Catchy, Warm, Bold, Catchy
  first — with its sound-wave icon and eye hint, and the
  backend steers by it as it did: HOOK_TONE_PICKS back in
  ai_service.py, the TONE line back in
  `_hook_steering_block`, the tone sentences back in the
  clearer-hook rewrite (the row's healed pick handed over by
  `_hook_cta_steering`; the birth stamp records no tone, as
  it never did), and the closed-set validation and read
  heal back on the hook surface's PATCH — an unpicked or
  out-of-set stored tone reads Catchy, and a tone save
  stays out of the content keys. The profile's recorded
  voice stays the baseline; the pick is per-hook heat over
  it. Full Video never carried the pick and does not gain
  it. Pinned in test_four_stop_picks.py,
  test_hook_cta_api.py, HookPicksControl.test.jsx and
  check-render-smoke.cjs.
- Softening lands in the first attempt (Dec 22 2026,
  Kasra's order, after his live hook failed whole over the
  word "racing"): the teaching no longer models the form
  the softening rule charges — the shared spoken-line
  block's model lines and verb lists stand softened
  (reaching, catching, holding on; the live reach; END
  MID-REACH), the action opening's steer names the
  reaching form, the judges' worked examples stand
  softened, and HOOK POWER no longer licenses the hard
  words for a fast moment. At the two seats that hand the
  founder a hook — the HookSnap draft loop and the
  clearer-hook rewrite — a line whose ONLY charge is the
  softening rule is softened in place by
  `_soften_hook_line` inside the same attempt and re-read
  by every gate that reads it; it stands only whole and
  clean, and any other charge, or a softened form a gate
  would charge, keeps the standing rewrite path and
  refusal. The check itself is untouched and charges
  first everywhere; the plan's line gate, the bake-off
  filters and the plan-less strategy keep their rewrite
  paths, and the cover's teaching and seats are
  untouched. Pinned in test_hook_softening.py,
  test_picked_angle_round.py,
  test_question_hook_generation.py,
  test_hook_one_object_rule.py and test_hook_voice.py.
- A voice clip never rides beside a pinned frame (Dec 22
  2026, Kasra's first live render with the direct route):
  HeyGen Video 1 refused the request whole (HTTP 400 —
  image-to-video takes no input_references beside a
  first_frame image) and named its own road out: pass the
  image as an input_reference instead, to use
  reference-to-video. In generate_video's frame-and-
  references partition, a request carrying a voice clip
  on a model whose record carries supports_audio_reference
  now sends the presenter's photo as the first reference
  and the clip after it, with no frame_images at all; a
  render with no clip pins the photo exactly as before.
  The continuity seam frame is the one frame that never
  moves into the references — beside it the clip drops
  with the rest and is reported in dropped_anchors. Other
  references beside the photo still drop as before, and a
  model without the fact drops the clip with the rest.
  The same night's second live render settled the clip's
  carriage on Muse Video 2: the data URI HeyGen accepts
  was refused there as an invalid upload, because that
  endpoint takes an audio reference only as a public
  HTTPS URL it can fetch. The submit now shapes the
  carriage per model (audio_reference_via_url in the
  request catalog, surfaced through capability): HeyGen
  keeps the data URI, Muse receives the clip at the app's
  own public media URL — the motion references' road —
  while its photo stays a data-URI image reference; with
  no public base configured the Muse submit refuses
  loudly instead of dropping the clip or sending the
  refused form. Whether either endpoint speaks in the
  uploaded voice is still the next live render's to
  settle. Pinned in test_voice_reference.py's
  TestAudioReferenceWire and TestSubmitCarriesTheReference.
- Dec 22 2026 (Kasra's order, two parts in one round):
  the Muse voice clip now rides at a provider-media
  route that states its audio type outright, and the
  Demo + CTA animation catalog is cut from eighteen to
  nine. The second live Muse render refused the clip at
  the blanket /api/media URL as text/plain — that mount
  lets the server guess a file's type, and the guess
  failed; the endpoint accepts MPEG, MP3, WAV, OGG, FLAC
  and MP4 audio. GET /api/provider-media/voice-reference/
  {asset_id} serves only a voice_reference asset, named by
  its unguessable UUID, with the type taken from a fixed
  suffix map; the via-URL carriage in _submit_generation
  mints that route's URL, and HeyGen's data-URI carriage
  is unchanged. Kasra's live HeyGen render the same night
  proved the earlier round: image and audio together,
  the presenter speaking in his voice. For the catalog:
  OVERLAY_ANIMS keeps punch, fade, rise, slide, pop,
  typewriter, glow, bounce, wipe (punch and rise are the
  standing defaults); drop, steady, whip, backslide,
  slam, flicker, glitch, sway and thud are out, painter
  cases included, and a saved pick naming a removed
  style heals to its seat's default through prefAnim.
  The clip transitions catalog is a different selection
  and is untouched. Pinned in test_voice_reference.py's
  TestProviderMediaRoute and the frontend logic checks.
- Dec 23 2026 (Kasra's order, from his approved mock):
  the desktop sidebar is a permanent icon rail. The
  wide bar and the collapse/expand function are gone
  whole — both buttons, AppShell's collapsed state and
  toggle, and the hookforge_sidebar_collapsed saved
  preference — and the width is one fixed 80px rail
  width (--sidebar-w; AppShell publishes the same value
  as --app-sidebar-w and --sb-w). The seven nav items
  keep their order, icons, routes and testids; the
  icons grow to 25px in 50px seats and turn on hover
  (rotate(-14deg) scale(1.1), spring). Labels and hints
  leave the bar and ride a hover/focus card beside each
  seat; the brand wordmark leaves, the logo tile stays;
  the foot is the account avatar alone and the tour
  replay as an icon, each with its card. The mobile
  drawer is unchanged — wide rows, words in full, and
  the draft shortcut, which never renders in the rail.
- Dec 23 2026 (Kasra's order): one page width, 1300px,
  on every page. PageFrame's default column widens from
  1150px to 1300px (the AppShell 1400px shell already
  fits it), and the marketing pages' section seats move
  from max-w-6xl to the same 1300px cap — Landing (hero,
  how-it-works, one section, features), Features (intro
  and main), and Marketing (header bar and footer) — so
  the landing page and the app pages share one measure.
  Wider helps readability, usability and UX. Inner caps
  stay: PageHeader's max-w-3xl masthead, the landing
  capabilities section's max-w-5xl, cards and modals.
  Pinned in the smoke page-column check, extended to the
  marketing seats, and CreateChooser.test.jsx.
- Dec 23 2026 (Kasra's order, from his approved mock):
  the camera island pill leaves the two Demo + CTA
  phones. PhoneMockup gains a `notch` opt-out (standing
  by default); the editor preview and the Export ready
  preview pass notch={false} and their screens start
  clean at the top. The landing hero's phone keeps the
  island, the home bar stays in all three seats, and
  the .phone-mockup-notch rules stay in index.css for
  the hero. Pinned in the two phone smoke checks: the
  CTA phones render no notch and keep the home bar,
  both CTA seats pass the opt-out, the landing seat
  never does.
- Dec 23 2026 (Kasra's order): the top links do not
  switch. The homepage and the Features page pass one
  shared header list, MARKETING_NAV_LINKS in
  Marketing.jsx — Features, How it works, Why HookForge,
  What you get, Your control, in that order on both
  pages. Landing passes it as it stands (its rendering
  is unchanged); Features prefixes each section href
  with "/" so the same links land on the homepage
  sections they name. The Features header's old Home
  entry and row-eyebrow links are gone; its ROWS data
  still drives the page's own sections. Pinned in the
  smoke Features check (rendered nav shape, the shared
  list itself, both pages drawing from it) and in the
  Landing destinations check (rendered nav shape).
- Dec 23 2026 (Kasra's order): the skeleton alignment
  round — every loading skeleton stands in the exact
  spot and shape of the UI it replaces. A text bar
  stands at the line box of the text it replaces
  (masthead title 36px, relaxed lede 26px, section
  heading 22px). HeaderMirror's bars corrected once for
  every fallback; the History fallback's card mirror
  matches the page's own loading card block for block
  and its filter row carries all six seats; the wizard's
  loading faces (fallback and CreateVideo's own) carry
  the masthead, the task line, the rail's real full-width
  segments and the step card's surface-step gutter; the
  profile page's faces carry the back button's seat; the
  Assets and Brand card mirrors stand at their cards'
  real heights and blocks; the editor fallback moves
  into PageSkeletons as EditorLoading (frame, masthead,
  toolbar, equal columns, five sections, the phone's
  260px seat), and DemoCtaStudio's two waits carry the
  same EditorGridMirror instead of a lone h-96 block;
  both asset pickers' skeleton tiles match the real
  tiles' label geometry (tiles only, as ordered Nov 29
  2026). Smoke pins hold the mirrors to the pages' real
  classes. No loaded page changed.
- Dec 23 2026 (Kasra's order): the Demo + CTA look-save
  block loses its second stacked label. The "Your looks"
  sub-label over the saved-look chips is removed; the
  "Happy with your look?" heading heads the whole block
  alone and the chips stand directly under it. The
  now-unused Bookmark import goes with it. The smoke
  ADR 0370 check drops the label's face pin and pins
  the absence plus the chips row still standing.
- Dec 23 2026 (Kasra's order, from his approved mock):
  the Demo + CTA preview column sticks again. The
  columns have stood independent at their natural
  heights since Dec 12 2026, so the phone sat at the
  top of a long page and scrolled away while the tall
  settings column ran on beside dead space. The
  preview column now carries lg:sticky lg:top-6 on
  desktop: it stands at its own height (stage, player,
  trim) and holds the top of the view while the
  settings scroll, so every pick lands in the phone at
  once. No viewport height budget and no inner scroll
  return with it — the Nov 28 2026 seat's two burdens
  stay gone — and below lg the column stands in the
  page's flow. The frame's Dec 9 2026 lock is
  untouched. The three smoke checks that pinned the
  sticky seat's absence are re-based to pin its
  natural-height form.
- Dec 24 2026 (Kasra's order): the Profile page's research
  card gains a no-website door. Under the link fields and
  the action row, behind the card's hairline, "No website
  yet? Paste your page copy" takes the words from the
  founder's own page; POST /app-profiles/research accepts
  page_copy as one more labelled source that skips the
  fetch and, alone, builds the draft with the URL fields
  empty. A non-blank paste under 200 characters is refused
  plainly instead of drafting thin. Link research without
  a paste is unchanged. Backend tests pin the source, the
  guard and the join with links; a smoke check pins the
  door's face and payload.
- Dec 24 2026 (Kasra's order): the landing page and
  Features page copy is rewritten from his approved
  copy document — outcome-first, plain words, the
  app's name out of the copy (the logo wordmark and
  the © line stand as brand marks), no prices. The
  nav label "Why HookForge" becomes "Why it works";
  the footer line reads "Built for software
  founders." Smoke pins that held the old lines are
  re-based to the new copy: the length pins on the
  feature descriptions, pipeline bodies, and step
  titles now pin each line's own exact length or
  wording, since the approved lines no longer share
  one length.
- Dec 24 2026 (Kasra's order, from his approved mock):
  one back-to-top button for every page. A single
  BackToTopButton component — round, the logo tile's
  indigo gradient and glow, a white up arrow — stands
  fixed at the bottom right, clear of the centred
  ListenDock. It is hidden at the top of a page, fades
  in after about 600px of scroll, fades out again near
  the top, and one tap smooth-scrolls home; a page too
  short to scroll that far never shows it. AppShell
  seats it for every app page and the marketing footer
  seats the same component for Landing and Features —
  no per-page variants. One smoke check pins both
  seats, the threshold and the tap.
- Dec 24 2026 (Kasra's rule): the five How it works
  step lines match each other in length, within
  5–10 characters. Step 1's line is the reference
  (114 chars) and stays word for word; steps 2–5
  are reworded to his approved lines, so the set
  spans 112–116 chars. The workflow smoke check
  re-pins the step 3 phrase to the new wording and
  now holds the whole set inside one length band.
- Dec 24 2026 (Kasra's order): the Features page's six
  previews lose the .surface container entirely — no
  fill, border, shadow, or ring — and stand on the page
  at one unified scale (x1.3) and one common height
  (468px, set by the render phone), on a 2fr/3fr grid
  with the page's 56px/64px gaps, flush to the text
  side. The page's own open treatment replaces the
  .inset-panel boxes inside them (hairline rows, an
  indigo rail on the picked template); the shared
  .surface class itself is untouched everywhere else.
- The approved Features refresh supersedes the fixed preview grid above
  (ADR 0396). The public Features page uses the homepage's type and shared
  wash, six workflow jump links, and responsive product screenshots from
  sample data. Features owns row copy and navigation. FeaturePreview owns
  image selection and descriptions.
- Dec 24 2026 (Kasra's order): the Demo + CTA editor's
  section numbers are gone, and Base clip & look stands
  open always. The build-order chips (Dec 12 2026) come
  off all five section headers — the titles carry the
  order — and the dead chip CSS goes with them; the
  first card keeps its lead face, and the skeleton
  mirror's head drops its chip box to match. Base clip
  & look can no longer be collapsed: its header carries
  no toggle and no chevron, the open state forces it
  open whatever a saved state says, and the other four
  groups keep their one-open accordion among themselves.
  Smoke pins are re-based to the pinned-open base; no
  check count moves.
- Dec 24 2026 (Kasra's order): the paste box's
  example placeholder line is trimmed to about
  half — one line, 116 chars: "Turn any product
  page into a scroll-stopping TikTok in minutes —
  hook, presenter, demo, and call to action
  included…" Nothing else about the paste door
  changes.
- Dec 24 2026 (Kasra's rule): the App Profile editor
  carries one speaker per group bar, not one per
  field. Each of the four bars — Basics, What the
  app does, Video direction, Audience — passes a
  listenGroup config through the SectionGroup seat,
  and the bar's speaker reads the whole group in
  field order from the same per-field blocks. No
  field in the form carries a speaker of its own;
  one smoke check pins both halves of that.
- Dec 25 2026 (Kasra's approved lines): four facts
  the paste text already stated now stand on the
  pages too. Landing card 1 and Features highlight 1
  name all three profile doors — link, pasted words,
  typed by hand — and say presenter photos and
  footage are kept under the profile and reused.
  Landing card 3 says the opening starts as a plain
  statement on its own. FAQ #3 says the cover words
  can still be changed later in History or at the
  download step. The two Landing length pins move to
  the new exact lengths (280 and 221); nothing else
  changes.
- Dec 24 2026 (Kasra's order, from his approved
  mock): the Full Video wizard's App Profile step
  merged into Audience & template — three steps
  now. The profile pick stands at the head of the
  merged step in the same CHOOSE AN APP tiles, the
  inline draft approval under them, and the audience
  body below stands dimmed and inert until an
  approved profile stands picked; the merged step
  completes only when the profile AND the angle,
  goal, template and photo are all set. Links with
  ?step=profile land on the merged step. Quick
  Hook's Choose an app seat wears the same tiles
  in place of its drop-down — one switch design on
  both pages. The Voice walk asks the profile
  question first on the merged step.
- Dec 25 2026 (Kasra's order): the Features page's six
  preview frames take the homepage How-it-works step
  container's treatment (.how-step) — the 1px hairline
  border, 1rem radius, hsl(228 14% 10% / 0.72) fill and
  the --shadow-md + inset top highlight — so the page
  reads as one system. Treatment only: the frame seats
  on .features-media picture so it hugs each capture
  exactly, every capture keeps its own shape and
  proportions, and no step padding or hover lift comes
  across. The image radius rises to 1rem to sit inside
  the frame's corners.
- Dec 25 2026 (Kasra's order): the Features preview
  frames' solid hairline border comes off and the app's
  gradient hairline ring (.border-gradient) goes on in
  its place — the lit top-left edge that fades along
  the sides, the same ring the "With the studio" card
  and the closing CTA card wear. The ring seats as a
  class on the picture element in FeaturePreview.jsx;
  the fill, 1rem radius and shadow from the step-frame
  round stay exactly as they were.
- Dec 25 2026 (Kasra's order): the landing hero story
  artwork names the three real Full Video steps —
  Audience & template, Review & submit, Demo + CTA —
  and drops App Profile, which the profile merge
  folded into the first step. The step rows renumber
  is-1 to is-3 and the retired fourth beat's tracks
  (hs-step-4, hs-check-4, hs-badge-4) leave index.css;
  the artwork's look, clock and every other word stand.
- Dec 26 2026: the media workflow reliability stack
  (PR #33, with PR #32's Phase 1 inside it) lands on
  main with three small repairs found by the full
  checks: server.py takes back the
  _write_durable_upload_cache helper its rewrite
  dropped while three routers still resolve it;
  the e2e journey uploads the real synthetic clip
  from test_export_fixtures now that the export
  endpoints validate natively; and the stored-locks
  smoke stub hands the new export preflight a
  non-empty clip blob.
