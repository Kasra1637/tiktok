import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Badge } from "../components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "../components/ui/alert";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "../components/ui/dropdown-menu";
import { Input } from "../components/ui/input";
import { Skeleton } from "../components/ui/skeleton";
import PageHeader from "../components/PageHeader";
import PageFrame from "../components/PageFrame";
import { sentenceCase } from "../lib/copyCase";
import { ProfileCard, ProfileField, InfoChipList, CardGrid, StatementCard, SectionGroup } from "../components/profileUi";
import { api, getErrorMessage } from "../lib/api";
import { BUSY_ETA_SECONDS } from "../lib/busyEta";
import { forgetCurrentAppId, readCurrentAppId, rememberCurrentAppId } from "../lib/currentApp";
import {
  Briefcase, AlertTriangle, ArrowLeft,
  Lightbulb, Trash2, RefreshCw, ClipboardCheck,
  Layers, Target, Megaphone, MessagesSquare,
  Info, Sparkles, Compass, Ban, CircleAlert, Trophy,
  BadgeCheck, Star, ListChecks, Clock, MessageCircleQuestion,
} from "lucide-react";

/**
 * The page header is an identity band, not the research document.
 *
 * Every other page's subtitle is one short line; this one printed the whole
 * researched paragraph, so the title, the badge and the actions sat three
 * lines apart (and the page opened on prose instead of on the app). The
 * subtitle is the app's own opening now, trimmed to a subtitle's length; the
 * paragraph itself is untouched in App Profile, where it is read and edited.
 *
 * Three rules keep it from re-inflating:
 * - the title already says the app, so a "<name> is a …" lead-in is dropped;
 * - whole sentences only, added while they still fit, so the line never stops
 *   mid-thought;
 * - a single sentence that runs long is cut at a word boundary with an ellipsis.
 */
const SUBTITLE_LIMIT = 90;

function headerSubtitle(description, appName) {
  const text = sentenceCase(String(description || "").trim());
  if (!text) return undefined;
  const name = String(appName || "").trim();
  let body = text;
  if (name) {
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const lead = new RegExp(`^${escaped}\\s+(?:is|are)\\s+(?:an?\\s+)?`, "i");
    body = text.replace(lead, "").trim() || text;
  }
  const sentences = body.match(/[^.!?]+[.!?]+/g) || [body];
  let summary = "";
  for (const sentence of sentences) {
    const next = `${summary} ${sentence.trim()}`.trim();
    if (summary && next.length > SUBTITLE_LIMIT) break;
    summary = next;
  }
  if (!summary) summary = body;
  if (summary.length > SUBTITLE_LIMIT) {
    summary = `${summary.slice(0, SUBTITLE_LIMIT - 1).replace(/\s+\S*$/, "")}…`;
  }
  return sentenceCase(summary);
}

/** Read an array-or-empty field into a clean list. */
function list(value) {
  if (Array.isArray(value)) return value.filter(Boolean);
  if (typeof value === "string" && value.trim()) {
    try {
      const parsed = JSON.parse(value);
      return Array.isArray(parsed) ? parsed.filter(Boolean) : [];
    } catch {
      return [];
    }
  }
  return [];
}

/* Shared card language: one background, 1px hairline, radius 16, px-4 py-3
   padding and 8px gaps — the Content Angles rows' tokens, so this page reads
   like the angle list on Create Video. Research phrases render as
   wrapping chips so lists use their horizontal room instead of stretching
   one phrase per row down a tall strip of empty space. */

/* Every collapsible bar on this page. The accordion keeps at most one open. */
const GROUP_IDS = ["essentials", "problems", "messaging", "context"];

const ASSET_LABELS = {
  character_reference: "Presenter photos",
  composition_reference: "Composition references",
  screen_recording: "Screen recordings",
  screenshot: "Screenshots",
  voice_sample: "Voice samples",
  voice_reference: "Voice references",
};

export default function AppProfileDetail() {
  const { profileId } = useParams();
  return <ProfileDetail key={profileId} profileId={profileId} />;
}

function ProfileDetail({ profileId }) {
  const navigate = useNavigate();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [regeneratingEverything, setRegeneratingEverything] = useState(false);
  // Re-research into a pending proposal (approval owed) and research-into-
  // a-new-draft: the BrandSetup sticky bar and research form own these for
  // the editor, and this page mirrors them next to the delete control so a
  // founder reading the approved profile never has to leave it to act.
  const [refreshing, setRefreshing] = useState(false);
  const [approving, setApproving] = useState(false);
  const [researchingNew, setResearchingNew] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [typedName, setTypedName] = useState("");
  const [deleteError, setDeleteError] = useState(null);
  const [deletingProfile, setDeletingProfile] = useState(false);
  const [impact, setImpact] = useState(null);
  const [impactError, setImpactError] = useState(null);
  const [impactAttempt, setImpactAttempt] = useState(0);
  const submittingDelete = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  // Accordion-exclusive groups (per group, never per card, so row heights
  // stay equal): at most one bar open, Essentials open by default. The open
  // bar's id (or null) persists per profile so a reading position survives
  // reloads. A legacy object-shaped value degrades to its first open bar.
  const [openGroup, setOpenGroup] = useState("essentials");
  useEffect(() => {
    try {
      const raw = localStorage.getItem(`profile-groups:${profileId}`);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (typeof parsed === "string") {
        if (GROUP_IDS.includes(parsed)) setOpenGroup(parsed);
      } else if (parsed && typeof parsed === "object") {
        setOpenGroup(GROUP_IDS.find((id) => parsed[id]) || null);
      }
    } catch {
      // A stale or foreign value leaves everything collapsed.
    }
  }, [profileId]);
  const toggleGroup = useCallback((id, open) => {
    const next = open ? id : null;
    setOpenGroup(next);
    try {
      localStorage.setItem(`profile-groups:${profileId}`, JSON.stringify(next));
    } catch {
      // Private-mode writes fail silently; the toggle still works in memory.
    }
  }, [profileId]);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const loaded = await api.getAppProfile(profileId);
      if (!mounted.current) return;
      setProfile(loaded);
      if (loaded.status !== "archived") rememberCurrentAppId(loaded.id);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!confirmOpen) return undefined;
    const controller = new AbortController();
    const loadImpact = async () => {
      try {
        const summary = await api.getProfileDeletionImpact(profileId, controller.signal);
        if (controller.signal.aborted) return;
        if (summary.profile_id !== profileId || !summary.snapshot) {
          setImpactError("Could not confirm which App Profile would be deleted.");
          return;
        }
        setImpact(summary);
      } catch (err) {
        if (!controller.signal.aborted) setImpactError(getErrorMessage(err));
      }
    };
    loadImpact();
    return () => controller.abort();
  }, [confirmOpen, impactAttempt, profileId]);

  const refreshImpact = () => {
    setImpact(null);
    setImpactError(null);
    setTypedName("");
    setImpactAttempt((attempt) => attempt + 1);
  };

  const handleRegenerateEverything = async () => {
    setRegeneratingEverything(true);
    setError(null);
    // Liveness the founder keeps while scrolled away: the button spinner only
    // reads where it is. Dismissed on settle — the notice below carries the
    // result, so this toast must never outlive the call.
    const toastId = toast.loading("Refreshing research and angles…");
    try {
      const updated = await api.regenerateEverything(profileId, profile?.edit_revision);
      setProfile(updated);
      const src = Array.isArray(updated?.research_sources) ? updated.research_sources : [];
      const readSrc = src.filter((s) => s && s.ok).length;
      // Angles are regenerated too but managed in Create Video now, so the
      // notice names where they went rather than a section that is gone.
      setNotice(
        src.length > 0
          ? `Refreshed research (${readSrc} of ${src.length} sources read) and approval. Audience angles were regenerated for use in Create Video.`
          : "Refreshed research and approval. Audience angles were regenerated for use in Create Video."
      );
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      toast.dismiss(toastId);
      setRegeneratingEverything(false);
    }
  };

  // Refresh from sources: re-read the app pages into a pending
  // proposal. The approved profile is unchanged until the proposal is
  // approved — the opposite of Refresh research & angles above, which
  // applies immediately. Only for researched profiles: a hand-typed one
  // has no sources to re-read, and a draft has no approval to owe.
  const handleRefreshFromSources = async () => {
    setRefreshing(true);
    setError(null);
    const toastId = toast.loading("Re-reading your app pages…");
    try {
      const saved = await api.refreshAppProfile(profileId, profile?.edit_revision);
      setProfile(saved);
      setNotice("Re-research complete — review the proposal below, then approve to apply it.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      toast.dismiss(toastId);
      setRefreshing(false);
    }
  };

  // Approve the pending proposal in place: the proposal belongs to this
  // approved page, so the founder reviews it where the diff will land
  // rather than being sent to the editor for one click.
  const handleApprovePending = async () => {
    setApproving(true);
    setError(null);
    try {
      const saved = await api.approveAppProfile(profileId, true, profile?.edit_revision);
      setProfile(saved);
      setNotice("Proposal applied — profile and angles are current.");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setApproving(false);
    }
  };

  // Research into a new draft: re-run research for this app's stored URLs
  // as a separate draft profile. The current profile is untouched, and the
  // editor opens on the new draft (it is the most recently created row, so
  // getActiveBrand returns it). Needs a URL on file — research with no URL
  // is the toast BrandSetup shows, so the button stays disabled with that
  // reason instead.
  const handleResearchNewDraft = async () => {
    const websiteUrl = (profile?.website_url || "").trim();
    const appstoreUrl = (profile?.appstore_url || "").trim();
    const playUrl = (profile?.play_url || "").trim();
    if (!websiteUrl && !appstoreUrl && !playUrl) return;
    setResearchingNew(true);
    setError(null);
    const toastId = toast.loading("Researching a new draft…");
    try {
      const created = await api.researchAppProfile({
        ...(websiteUrl ? { website_url: websiteUrl } : {}),
        ...(appstoreUrl ? { appstore_url: appstoreUrl } : {}),
        ...(playUrl ? { play_url: playUrl } : {}),
      });
      if (!mounted.current) {
        toast.dismiss(toastId);
        return;
      }
      if (created?.id) rememberCurrentAppId(created.id);
      toast.success("New research draft ready — review it, then approve it.", { id: toastId });
      navigate("/brand");
    } catch (err) {
      toast.error(getErrorMessage(err), { id: toastId });
      setError(getErrorMessage(err));
    } finally {
      setResearchingNew(false);
    }
  };

  // What the founder has to type to arm the delete. Falls back to "Untitled
  // app" because brand_name is optional on a researched draft — and without
  // the fallback an unnamed profile would match an empty string, leaving the
  // confirm button permanently enabled. The app name is deliberately absent
  // from the page masthead; this is the one place it still has to appear, since
  // the founder types it to confirm they are deleting that app and not another.
  const deletableName = impact?.profile_name || profile?.brand_name?.trim() || "Untitled app";
  const canDelete = impact?.profile_id === profileId && !impact.blocked_reason &&
    typedName.trim() === deletableName && !deletingProfile;

  const openConfirm = () => {
    refreshImpact();
    setDeleteError(null);
    setConfirmOpen(true);
  };

  const handleDeleteProfile = async () => {
    if (!canDelete || submittingDelete.current) return;
    submittingDelete.current = true;
    setDeletingProfile(true);
    setDeleteError(null);
    try {
      const res = await api.deleteAppProfile(impact.profile_id, impact.snapshot);
      if (!mounted.current) return;
      if (readCurrentAppId() === profileId) forgetCurrentAppId();
      // There is no profile list page any more, so the App Profile list is the only
      // landing. The toast is mounted globally, so it survives the navigation.
      const removed = res?.generations_removed || 0;
      toast.success(
        removed
          ? `Deleted ${deletableName} and ${removed} video${removed === 1 ? "" : "s"}`
          : `Deleted ${deletableName}`
      );
      navigate("/brand");
    } catch (err) {
      // Deliberately not the page-level setError: that renders at the top of
      // the page, behind this dialog, so a 409 would look like the button
      // simply stopped working.
      if (mounted.current) {
        setDeleteError(getErrorMessage(err));
        if ([409, 428].includes(err.response?.status)) refreshImpact();
      }
    } finally {
      submittingDelete.current = false;
      if (mounted.current) setDeletingProfile(false);
    }
  };

  if (loading) {
    // Same frame as the loaded page and Create Video's own loading state:
    // skeleton blocks shaped like the header and the group cards, so nothing
    // reflows when the profile arrives. Never a bare spinner line.
    return (
      <PageFrame className="space-y-7">
        {/* The loaded page opens with its back button over the
            shared PageHeader, so the face carries the button's seat
            and the masthead at its own heights (skeleton alignment
            round, Dec 23 2026) — it used to carry neither, so the
            whole page dropped in when the profile landed. */}
        <Skeleton className="h-9 w-28 rounded-full" aria-hidden="true" />
        <div aria-label="Loading profile" data-testid="profile-loading">
          <div className="flex items-center gap-3" aria-hidden="true">
            <Skeleton className="h-10 w-10 shrink-0 rounded-xl" />
            <Skeleton className="h-9 w-48" />
          </div>
          <Skeleton className="mt-2 h-[26px] w-full max-w-2xl" aria-hidden="true" />
        </div>
        <div className="space-y-4">
          <Skeleton className="h-14 w-full rounded-2xl" />
          <Skeleton className="h-40 w-full rounded-2xl" />
          <Skeleton className="h-40 w-full rounded-2xl" />
        </div>
      </PageFrame>
    );
  }

  if (error && !profile) {
    return (
      <PageFrame className="space-y-7">
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Could not load this profile</AlertTitle>
          <AlertDescription className="flex flex-wrap items-center gap-2">
            <span>{error}</span>
            <Button variant="secondary" size="sm" onClick={() => load()} data-testid="profile-retry">
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      </PageFrame>
    );
  }

  const approved = profile?.status === "approved";
  // Researched means re-researchable: last_research_at is written only by
  // the research INSERT and the refresh UPDATE, never by analyze-url or a
  // hand-typed create.
  const researched = Boolean(profile?.last_research_at);
  const hasStoreUrl = Boolean(
    (profile?.website_url || "").trim() ||
    (profile?.appstore_url || "").trim() || (profile?.play_url || "").trim()
  );
  const pendingProposal = profile?.pending_research;

  // Section visibility is computed up front so an empty research field leaves
  // no hollow bordered card behind: InfoChipList and ProfileField render null
  // when they have nothing to show, and a ProfileCard around nothing would be
  // a box with a title and no body.
  const basics = [profile?.app_category || profile?.niche, list(profile?.platforms).join(", "), profile?.tone_voice];
  const coreFeatures = list(profile?.core_features);
  const useCases = list(profile?.primary_use_cases);
  const problems = list(profile?.problems_solved);
  const outcomes = list(profile?.desired_outcomes);
  const mustNotShow = list(profile?.must_not_show);
  const usageMoments = list(profile?.usage_moments);
  const outcomeCount = Array.isArray(profile?.outcome_statements) ? profile.outcome_statements.length : 0;
  const objectionCount = Array.isArray(profile?.viewer_objections) ? profile.viewer_objections.length : 0;

  // Group visibility mirrors the cards: an empty group leaves no header
  // behind. Summaries are computed from the data, never hand-written.
  const hasEssentials = basics.some(Boolean) || coreFeatures.length > 0 || useCases.length > 0 || mustNotShow.length > 0;
  const hasProblems = problems.length > 0 || outcomes.length > 0;
  const hasMessaging = Boolean(profile?.differentiation || profile?.known_limitations || profile?.proof_moment) || outcomeCount > 0;
  const hasContext = usageMoments.length > 0 || objectionCount > 0;
  const joinSummary = (parts) => parts.filter(Boolean).join(" · ");
  const essentialsSummary = joinSummary([
    coreFeatures.length > 0 && `${coreFeatures.length} feature${coreFeatures.length === 1 ? "" : "s"}`,
    useCases.length > 0 && `${useCases.length} use case${useCases.length === 1 ? "" : "s"}`,
    mustNotShow.length > 0 && `${mustNotShow.length} never-show`,
  ]);
  const problemsSummary = joinSummary([
    problems.length > 0 && `${problems.length} problem${problems.length === 1 ? "" : "s"}`,
    outcomes.length > 0 && `${outcomes.length} outcome${outcomes.length === 1 ? "" : "s"}`,
  ]);
  const messagingSummary = joinSummary([
    profile?.differentiation && "differentiators",
    outcomeCount > 0 && `${outcomeCount} statement${outcomeCount === 1 ? "" : "s"}`,
  ]);
  const contextSummary = joinSummary([
    usageMoments.length > 0 && `${usageMoments.length} moment${usageMoments.length === 1 ? "" : "s"}`,
    objectionCount > 0 && `${objectionCount} objection${objectionCount === 1 ? "" : "s"}`,
  ]);

  // Spoken content is built from the same data the cards render — never from
  // the rendered DOM — so glyphs, chips and buttons can never end up in the
  // audio. One builder per card; the group bars and the master button compose
  // these same blocks, so a read at any level says exactly the same words.
  const listenFacts = () => [
    {
      label: "Product facts",
      values: [
        basics[0] && `Category, ${basics[0]}`,
        basics[1] && `Platforms, ${basics[1]}`,
        basics[2] && `Tone and voice, ${basics[2]}`,
      ],
    },
  ];
  const listenCoreFeatures = () => [{ label: "Core features", values: coreFeatures }];
  const listenUseCases = () => [{ label: "Primary use cases", values: useCases }];
  const listenNeverShow = () => [
    { label: "Never show in the video, enforced", values: mustNotShow },
  ];
  const listenProblemsSolved = () => [{ label: "Problems solved", values: problems }];
  const listenOutcomes = () => [{ label: "Desired outcomes", values: outcomes }];
  const listenDifferentiators = () => [
    { label: "Differentiators", values: [profile?.differentiation] },
  ];
  const listenLimitations = () => [
    { label: "Known limitations", values: [profile?.known_limitations] },
  ];
  const listenProofMoment = () => [
    { label: "The proof moment", values: [profile?.proof_moment] },
  ];
  const listenStatements = () => [
    {
      label: "Feature-to-outcome statements",
      values: (profile?.outcome_statements || []).map((statement) =>
        [
          statement.outcome,
          statement.who_feels_it && `Who feels it: ${statement.who_feels_it}`,
          statement.from_feature && `From: ${statement.from_feature}`,
          statement.how_it_helps && `How it helps: ${statement.how_it_helps}`,
        ]
          .filter(Boolean)
          .join(". ")
      ),
    },
  ];
  const listenMoments = () => [
    { label: "When the app is reached for", values: usageMoments },
  ];
  const listenObjections = () => [
    {
      label: "Why they would not try or download",
      values: (profile?.viewer_objections || []).map((objection) =>
        [
          objection.objection,
          objection.what_they_do_now && `Does now: ${objection.what_they_do_now}`,
          objection.honest_answer && `Answer: ${objection.honest_answer}`,
        ]
          .filter(Boolean)
          .join(". ")
      ),
    },
  ];
  // Group bars speak these composed views of the same card blocks.
  const listenEssentials = () => [
    ...listenFacts(),
    ...listenCoreFeatures(),
    ...listenUseCases(),
    ...listenNeverShow(),
  ];
  const listenProblems = () => [...listenProblemsSolved(), ...listenOutcomes()];
  const listenMessaging = () => [
    ...listenDifferentiators(),
    ...listenLimitations(),
    ...listenProofMoment(),
    ...listenStatements(),
  ];
  const listenContext = () => [...listenMoments(), ...listenObjections()];
return (
    <PageFrame className="page-content-enter space-y-7">
      <Button variant="secondary" size="sm" asChild className="-ml-2">
        {/* Was "All profiles" -> /app-profiles. There is no list page any
            more, and the editor is where an app is created, approved and
            switched between, so that is the honest way back. */}
        <Link to="/brand">
          <ArrowLeft className="h-3.5 w-3.5" /> App Profile
        </Link>
      </Button>

      <div data-testid="app-profile-header">
      <PageHeader
        icon={Briefcase}
        /* The app, not the section: the back link already says "App Profile".
           The name also stays where it is actionable, in the delete
           confirmation the founder has to type it. */
        title={profile?.brand_name?.trim() || "App Profile"}
        description={headerSubtitle(profile?.brand_description, profile?.brand_name)}
        actions={
          <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-3">
            {/* Brand hierarchy: status badge, primary edit, research dropdown, delete */}
            {approved ? (
              /* The same state, in the same chrome as the App Profile page's own
                 badge: indigo tint and the check that says "ready". Green was
                 the only green chip in the product and read as a status from a
                 different app; this palette has indigo and coral. */
              <Badge variant="indigo" className="px-3 py-1 transition-none">
                <BadgeCheck className="h-3 w-3" /> Ready for video
              </Badge>
            ) : (
              <Badge variant="secondary" className="px-3 py-1 transition-none">Draft — blocked for video</Badge>
            )}
            <Button variant="secondary" size="sm" asChild>
              <Link to="/brand">Edit</Link>
            </Button>
            {approved && (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={regeneratingEverything || refreshing || researchingNew}
                    busy={regeneratingEverything || refreshing || researchingNew}
                    etaSeconds={BUSY_ETA_SECONDS.refresh}
                    className="gap-1.5"
                    data-testid="research-menu-button"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Research
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="min-w-[220px]">
                  <DropdownMenuLabel className="text-xs">Research actions</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={handleRegenerateEverything}
                    disabled={regeneratingEverything || refreshing || researchingNew}
                    className="text-sm"
                  >
                    {regeneratingEverything ? (
                      <> Refreshing </>
                    ) : (
                      <> <RefreshCw className="h-3.5 w-3.5 mr-2" /> Refresh research & angles </>
                    )}
                    <span className="ml-auto text-xs text-muted-foreground">Applies immediately</span>
                  </DropdownMenuItem>
                  {researched && (
                    <>
                      <DropdownMenuSeparator />
                      <DropdownMenuItem
                        onClick={handleRefreshFromSources}
                        disabled={refreshing || regeneratingEverything || researchingNew}
                        className="text-sm"
                        data-testid="refresh-sources-button"
                      >                        {refreshing ? (
                          <> Re-researching </>
                        ) : (
                          <> <RefreshCw className="h-3.5 w-3.5 mr-2" /> Refresh from sources </>
                        )}
                        <span className="ml-auto text-xs text-muted-foreground">Needs re-approval</span>
                      </DropdownMenuItem>
                    </>
                  )}
                  {hasStoreUrl && (
                    <>
                      <DropdownMenuSeparator />
                      <DropdownMenuItem
                        onClick={handleResearchNewDraft}
                        disabled={researchingNew || regeneratingEverything || refreshing}
                        className="text-sm"
                        data-testid="research-new-draft-button"
                      >                        {researchingNew ? (
                          <> Researching </>
                        ) : (
                          <> <Sparkles className="h-3.5 w-3.5 mr-2" /> Research into new draft </>
                        )}
                        <span className="ml-auto text-xs text-muted-foreground">Creates separate draft</span>
                      </DropdownMenuItem>
                    </>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
            {/* Deletes the profile and everything scoped to it: content angles,
                studio projects, generations, assets and their recorded
                results. Type-to-confirm because the blast radius is every
                finished video, not one regenerable row. */}
            <Button
              variant="secondary"
              size="icon"
              onClick={openConfirm}
              aria-label="Delete app profile"
              title="Delete this app profile and everything built on it"
              data-testid="delete-profile-button"
              className="h-8 w-8 text-muted-foreground hover:text-destructive-text"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          </div>
        }
      />
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Something went wrong</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {notice && (
        <Alert variant="warning">
          <Lightbulb className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}
      {/* A refreshed proposal waits: the approved profile is unchanged
          until the founder applies it. Same contract as the editor's
          pending-refresh alert, reviewed here where the diff will land. */}
      {pendingProposal && (
        <Alert variant="warning" data-testid="pending-proposal-alert">
          <RefreshCw className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertTitle>A refreshed proposal is waiting</AlertTitle>
          <AlertDescription className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <span className="text-muted-foreground">
              Re-research found updates. Your approved profile is unchanged — approving applies the proposal.
            </span>
            <Button
              variant="secondary"
              size="sm"
              className="shrink-0"
              onClick={handleApprovePending}
              disabled={approving}
              busy={approving}
              data-testid="approve-pending-button"
            >
              <BadgeCheck className="h-3.5 w-3.5" />
              {approving ? "Approving" : "Review & approve"}
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {!approved && (
        <Alert variant="warning">
          <ClipboardCheck className="h-4 w-4 text-[color:var(--brand-indigo)]" />
          <AlertTitle>Review &amp; approve before generating</AlertTitle>
          <AlertDescription className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <span className="text-muted-foreground">
              Content angles and template recommendations need an approved, verified profile.
            </span>
            <Button variant="secondary" size="sm" className="shrink-0" asChild>
              <Link to="/brand">Open profile editor</Link>
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Section groups: Essentials, Problems & Outcomes, Messaging,
          Context & Objections, Audience & guardrails. Directly under header,
          no gap above. Accordion-exclusive with persisted single-open state;
          Essentials open by default, the rest collapsed; no bulk
          expand/collapse. */}
      <div className="min-w-0 space-y-7">
        {hasEssentials && (
        <SectionGroup id="essentials" label="Essentials" icon={Layers} summary={essentialsSummary} open={openGroup === "essentials"} onToggle={toggleGroup} listen={{ id: "essentials", label: "Essentials", getBlocks: listenEssentials }}>
        {basics.some(Boolean) ? (
          <ProfileCard testid="profile-facts" eyebrow="Product facts" icon={Info} listen={{ id: "facts", label: "Product facts", getBlocks: listenFacts }}>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_2fr]">
              <ProfileField label="Category" value={basics[0]} />
              <ProfileField label="Platforms" value={basics[1]} />
              <ProfileField label="Tone / voice" value={basics[2]} />
            </div>
          </ProfileCard>
        ) : null}
        {/* The card's heading is the title. Passing the same string again as
            the list's own label printed it twice, one line apart — the label
            is omitted wherever the heading already says it, and kept only
            where the two genuinely differ (Never show, Product facts). */}
        {coreFeatures.length > 0 || useCases.length > 0 ? (
          <CardGrid className="md:grid-cols-2">
            {coreFeatures.length > 0 ? (
              <ProfileCard eyebrow="Core features" icon={Sparkles} listen={{ id: "core-features", label: "Core features", getBlocks: listenCoreFeatures }}>
                <InfoChipList items={coreFeatures} />
              </ProfileCard>
            ) : null}
            {useCases.length > 0 ? (
              <ProfileCard eyebrow="Primary use cases" icon={Compass} listen={{ id: "use-cases", label: "Primary use cases", getBlocks: listenUseCases }}>
                <InfoChipList items={useCases} />
              </ProfileCard>
            ) : null}
          </CardGrid>
        ) : null}
        {/* Labelled as enforced because it is: this list is attached to
            every video prompt, so it is an instruction to the model rather
            than context it may use or ignore. The wording matters — the old
            label promised the same enforcement over a field that had none. */}
        {mustNotShow.length > 0 ? (
          <ProfileCard eyebrow="Never show in the video (enforced)" icon={Ban} tone="enforced" listen={{ id: "never-show", label: "Never show in the video, enforced", getBlocks: listenNeverShow }}>
            <InfoChipList
              items={mustNotShow}
              tone="enforced"
            />
          </ProfileCard>
        ) : null}
        </SectionGroup>
        )}
        {hasProblems && (
        <SectionGroup id="problems" label="Problems & outcomes" icon={Target} summary={problemsSummary} open={openGroup === "problems"} onToggle={toggleGroup} listen={{ id: "problems", label: "Problems & outcomes", getBlocks: listenProblems }}>
          <CardGrid className="md:grid-cols-2">
            {problems.length > 0 ? (
              <ProfileCard eyebrow="Problems solved" icon={CircleAlert} listen={{ id: "problems-solved", label: "Problems solved", getBlocks: listenProblemsSolved }}>
                <InfoChipList items={problems} />
              </ProfileCard>
            ) : null}
            {outcomes.length > 0 ? (
              <ProfileCard eyebrow="Desired outcomes" icon={Trophy} listen={{ id: "desired-outcomes", label: "Desired outcomes", getBlocks: listenOutcomes }}>
                <InfoChipList items={outcomes} />
              </ProfileCard>
            ) : null}
          </CardGrid>
        </SectionGroup>
        )}
        {hasMessaging && (
        <SectionGroup id="messaging" label="Messaging" icon={Megaphone} summary={messagingSummary} open={openGroup === "messaging"} onToggle={toggleGroup} listen={{ id: "messaging", label: "Messaging", getBlocks: listenMessaging }}>
        {profile?.differentiation || profile?.known_limitations || profile?.proof_moment ? (
          <div className="grid grid-cols-1 items-stretch gap-2 md:grid-cols-2">
            {profile?.differentiation ? (
              <div className="h-full md:row-span-2">
                <ProfileCard eyebrow="Differentiators" icon={BadgeCheck} listen={{ id: "differentiators", label: "Differentiators", getBlocks: listenDifferentiators }}>
                  <ProfileField value={profile.differentiation} />
                </ProfileCard>
              </div>
            ) : null}
            {profile?.known_limitations || profile?.proof_moment ? (
              <div className="flex h-full min-w-0 flex-col gap-2">
                {profile?.known_limitations ? (
                    <ProfileCard eyebrow="Known limitations" icon={AlertTriangle} listen={{ id: "limitations", label: "Known limitations", getBlocks: listenLimitations }}>
                    <ProfileField value={profile.known_limitations} />
                  </ProfileCard>
                ) : null}
                {profile?.proof_moment ? (
                    <ProfileCard eyebrow="The proof moment" icon={Star} listen={{ id: "proof-moment", label: "The proof moment", getBlocks: listenProofMoment }}>
                    <ProfileField value={profile.proof_moment} />
                  </ProfileCard>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}
          {Array.isArray(profile?.outcome_statements) && profile.outcome_statements.length > 0 && (
            <ProfileCard eyebrow="Feature-to-outcome statements" icon={ListChecks} listen={{ id: "statements", label: "Feature-to-outcome statements", getBlocks: listenStatements }}>
              <div className="grid grid-cols-1 items-stretch gap-2 md:grid-cols-2">
              {profile.outcome_statements.map((s, i) => (
                <StatementCard
                  key={`${s.outcome}-${i}`}
                  title={s.outcome}
                  spanFull={profile.outcome_statements.length % 2 === 1 && i === profile.outcome_statements.length - 1}
                  rows={[
                    s.who_feels_it && `Who feels it: ${s.who_feels_it}`,
                    s.from_feature && `From: ${s.from_feature}`,
                    s.how_it_helps && `How it helps: ${s.how_it_helps}`,
                  ]}
                />
              ))}
              </div>
            </ProfileCard>
          )}
        </SectionGroup>
        )}
        {hasContext && (
        <SectionGroup id="context" label="Context & objections" icon={MessagesSquare} summary={contextSummary} open={openGroup === "context"} onToggle={toggleGroup} listen={{ id: "context", label: "Context & objections", getBlocks: listenContext }}>
        {usageMoments.length > 0 ? (
          <ProfileCard eyebrow="When the app is reached for" icon={Clock} listen={{ id: "moments", label: "When the app is reached for", getBlocks: listenMoments }}>
            <InfoChipList items={usageMoments} />
          </ProfileCard>
        ) : null}
          {Array.isArray(profile?.viewer_objections) && profile.viewer_objections.length > 0 && (
            <ProfileCard eyebrow="Why they would not try or download" icon={MessageCircleQuestion} listen={{ id: "objections", label: "Why they would not try or download", getBlocks: listenObjections }}>
              <div className="grid grid-cols-1 items-stretch gap-2 md:grid-cols-2">
              {profile.viewer_objections.map((o, i) => (
                <StatementCard
                  key={`${o.objection}-${i}`}
                  title={o.objection}
                  spanFull={profile.viewer_objections.length % 2 === 1 && i === profile.viewer_objections.length - 1}
                  rows={[
                    o.what_they_do_now && `Does now: ${o.what_they_do_now}`,
                    o.honest_answer && `Answer: ${o.honest_answer}`,
                  ]}
                />
              ))}
              </div>
            </ProfileCard>
          )}
        </SectionGroup>
        )}
      </div>

      <Dialog
        open={confirmOpen}
        onOpenChange={(open) => {
          if (submittingDelete.current) return;
          setConfirmOpen(open);
          if (!open) {
            setTypedName("");
            setDeleteError(null);
          }
        }}
      >
        <DialogContent data-testid="delete-profile-dialog">
          <DialogHeader>
            <DialogTitle>Delete {deletableName}?</DialogTitle>
            <DialogDescription>
              This permanently removes the profile and the items listed below from your workspace.
              Dated performance records and the provider call log are kept.
            </DialogDescription>
            {impact ? (
              <>
                <ul className="space-y-1 text-sm" data-testid="delete-profile-impact">
                  <li>Video drafts: {impact.drafts}</li>
                  <li>History items (renders and exports): {impact.generations}</li>
                  <li>Content angles: {impact.angles}</li>
                  {Object.entries(impact.assets || {}).map(([kind, count]) => (
                    <li key={kind}>{ASSET_LABELS[kind] || kind.replaceAll("_", " ")}: {count}</li>
                  ))}
                  {Object.keys(impact.assets || {}).length === 0 && <li>Library uploads: 0</li>}
                </ul>
                <p className="text-sm text-muted-foreground">
                  Cloud media cleanup has to finish before the profile is removed.
                  {impact.provider_voice_retained && " The voice provider may retain the cloned voice. This action removes its sample from your library."}
                </p>
              </>
            ) : !impactError && (
              <p role="status" className="text-sm" data-testid="delete-impact-pending">
                Checking what will be deleted…
              </p>
            )}
            {(impactError || impact?.blocked_reason) && (
              <p role="alert" className="mt-2 text-sm text-destructive-text" data-testid="delete-counts-warning">
                {impactError || impact.blocked_reason}{" "}
                <button type="button" className="underline" onClick={refreshImpact} data-testid="delete-counts-retry">
                  Refresh list
                </button>
              </p>
            )}
          </DialogHeader>

          <label className="block text-sm font-semibold" htmlFor="delete-confirm-name">
            Type <span className="font-semibold">{deletableName}</span> to confirm
          </label>
          <Input
            id="delete-confirm-name"
            value={typedName}
            onChange={(e) => setTypedName(e.target.value)}
            placeholder={deletableName}
            autoComplete="off"
            data-testid="delete-confirm-input"
          />

          {deleteError && (
            <Alert variant="destructive" data-testid="delete-profile-error">
              <AlertTriangle className="h-4 w-4" />
              <AlertDescription>{deleteError}</AlertDescription>
            </Alert>
          )}

          <DialogFooter>
            <Button
              variant="secondary"
              onClick={() => setConfirmOpen(false)}
              disabled={deletingProfile}
            >
              Cancel
            </Button>
            <Button
              variant="accent"
              onClick={handleDeleteProfile}
              disabled={!canDelete}
              busy={deletingProfile}
              data-testid="delete-profile-confirm"
            >
              Delete permanently
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </PageFrame>
  );
}
