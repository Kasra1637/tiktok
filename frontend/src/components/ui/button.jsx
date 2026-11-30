import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva } from "class-variance-authority";

import { cn } from "@/lib/utils"
import { formatBusyCountdown, busyRemainingSeconds, BUSY_ETA_THRESHOLD_SECONDS } from "../../lib/busyEta"

const buttonVariants = cva(
  "btn-studio inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl text-sm font-semibold transition-[background-color,border-color,color,box-shadow,transform] duration-300 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0 hover:-translate-y-[1px] active:translate-y-0 motion-reduce:hover:-translate-y-0",
  {
    variants: {
      variant: {
        default:
          "btn-bevel-accent rounded-full bg-primary text-primary-foreground",
        /* Destructive: a dark button that says what it does.
         *
         * The fill was `--destructive` (a solid red), which made the one
         * button in the app that cannot be undone the loudest thing on the
         * screen. The surface is the studio's dark material now, and the red
         * survives where it carries meaning — the label, the icon, and the
         * hover — so the action still reads as destructive without shouting
         * across the page. */
        destructive:
          "btn-bevel-neutral border border-[color:var(--hairline-strong)] bg-secondary/70 text-destructive-text hover:border-destructive/45 hover:bg-destructive/10 hover:text-destructive-text",
        /* One secondary style for the whole app (ADR 0336, Kasra's
           ruling): the pill matched to the sidebar's Show me around
           button — full-round radius, hairline border, the 30%
           secondary fill — carried by .btn-secondary-pill in
           index.css. The outline and ghost variants competed with
           it as second and third secondary looks; both are retired
           and every call site wears this one. */
        secondary:
          "btn-secondary-pill pill-studio text-foreground",
        link: "text-[color:var(--brand-indigo)] underline-offset-4 hover:underline hover:-translate-y-0 after:hidden",
        /* Brand variants — indigo is the studio's action colour; coral was
           retired from button surfaces (ADR 0010). `brand` is now the dark
           *selected* surface: the same slate family as `secondary` with the
           indigo hairline that marks selection everywhere else. Its two call
           sites mean "this one is chosen" (an active thumb verdict, the
           onward Demo + CTA), which a second CTA colour never expressed.
           Soft top bevel + gentle hover sheen are shared across all studio
           pages and Landing. Text and icons never animate. */
        brand:
          "btn-bevel-brand border border-[color:var(--indigo-35)] bg-secondary font-semibold text-foreground hover:border-[color:var(--indigo-45)] hover:bg-secondary",
        accent:
          "btn-bevel-accent rounded-full border border-white/15 bg-[color:var(--brand-indigo)] font-semibold text-white hover:border-white/25",
      },
      size: {
        default: "h-11 px-5 py-2.5",
        sm: "h-9 rounded-lg px-4 py-1.5 text-xs",
        lg: "h-[52px] rounded-xl px-10 py-3 text-sm",
        icon: "h-11 w-11",
      },
    },
    /* The primary buttons wear the secondary pill's shape (Kasra's
       order, Nov 29 2026): the two bluish filled variants — default
       and accent — are full-round at EVERY size. The size classes
       carry their own radius (sm rounded-lg, lg rounded-xl), which
       tailwind-merge would let stand over the variant's, so the
       pill is restated here where cva emits it after the size. The
       other variants keep the base family: destructive and brand
       stand on rounded-xl, link is a text face, and secondary is
       already the pill (.btn-secondary-pill). */
    compoundVariants: [
      { variant: "default", size: "sm", class: "rounded-full" },
      { variant: "default", size: "lg", class: "rounded-full" },
      { variant: "accent", size: "sm", class: "rounded-full" },
      { variant: "accent", size: "lg", class: "rounded-full" },
    ],
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

/* Unified busy state: a looping sheen sweep on the button itself (`.btn-studio[data-busy]`).
   The label names the work concisely ("Tailoring your template", never dotted, never
   a "Reading X of Y…" line beside it) and the sweep carries the wait. Text
   and icons never animate; only the fill layer moves. Callers keep owning
   `disabled`: busy describes the work, not whether the control accepts input.
   Counted jobs pass `progress` (0–1) for a determinate hold; absent progress
   keeps the looping sweep — so a counted job shows real position while an
   unknowable one keeps the breathing sweep.
   A generation wait (busy with etaSeconds >= 10, the mandatory wait every
   generation CTA carries) wears the "Use this photo" dark surface while it
   runs — the `secondary` variant, the same dark slate, hairline border and
   light text — and counts its wait down inside the button ("· 30s" to
   "· 0s", holding at 0s if the endpoint runs long). The CTA's own text,
   icon, size and layout never change; only the surface and the count do, and
   both revert when the work finishes. Determinate jobs keep their real
   position instead of a countdown, and asChild links never take one. A
   caller that outlives this button may pass `busyStartedAt` (the flight's
   start, ms epoch): the count then derives from the elapsed real time, so
   an unmount/remount mid-wait resumes it instead of restarting it. */
const Button = React.forwardRef(({ className, variant, size, asChild = false, busy = false, progress = null, etaSeconds = null, busyStartedAt = null, style, children, ...props }, ref) => {
  const Comp = asChild ? Slot : "button"
  // `?? NaN`: Number(null) is 0, so a missing progress must not coerce — an
  // absent progress stays indeterminate and keeps the looping sweep.
  const fraction = Number(progress ?? NaN);
  const determinate = Boolean(busy) && Number.isFinite(fraction);
  const clamped = determinate ? Math.min(1, Math.max(0, fraction)) : 0;
  // A generation wait is the only busy state that changes surface and counts
  // down: saves, approvals, deletes and uploads carry no etaSeconds, and a
  // determinate job already shows its real position.
  const generatingWait = Boolean(busy) && !determinate && Number(etaSeconds) >= BUSY_ETA_THRESHOLD_SECONDS;
  const effectiveVariant = generatingWait ? "secondary" : variant;
  // A wait whose start the caller kept (`busyStartedAt`, ms epoch) derives
  // its remaining seconds from the elapsed real time since that start, not
  // from this button's own mount: the wizard mounts only the step in view,
  // so the button unmounts when the founder steps away mid-wait, and a
  // remount must resume the count where the wait actually is — never
  // restart the full estimate. Without a start the count is the button's
  // own decrementing state, exactly as before.
  const startedAtMs = busyStartedAt === null || busyStartedAt === undefined ? NaN : Number(busyStartedAt);
  const anchored = generatingWait && Number.isFinite(startedAtMs);
  const [remainingSeconds, setRemainingSeconds] = React.useState(() => (
    generatingWait ? busyRemainingSeconds(etaSeconds, startedAtMs) : null
  ));
  React.useEffect(() => {
    if (!generatingWait) {
      setRemainingSeconds(null);
      return undefined;
    }
    if (anchored) {
      const tick = () => setRemainingSeconds(busyRemainingSeconds(etaSeconds, startedAtMs));
      tick();
      const id = setInterval(tick, 1000);
      return () => clearInterval(id);
    }
    setRemainingSeconds(Math.round(Number(etaSeconds)));
    const id = setInterval(() => {
      setRemainingSeconds((prev) => (prev === null ? null : Math.max(0, prev - 1)));
    }, 1000);
    return () => clearInterval(id);
  }, [generatingWait, etaSeconds, anchored, startedAtMs]);
  // The link face is text, not a fill: its busy state cannot ride
  // the sweep, so a busy link wears the text links' shared pulse
  // class while its process runs (Kasra's order, Nov 29 2026).
  const linkBusy = Boolean(busy) && effectiveVariant === "link";
  const countdownSuffix = generatingWait && remainingSeconds !== null
    ? formatBusyCountdown(remainingSeconds)
    : null;
  const showCountdown = !asChild && countdownSuffix !== null;
  if (asChild) {
    // Slot clones the single child element; a second node would break
    // Children.only. asChild links never take a countdown (they are not busy CTAs).
    return (
      <Comp
        className={cn(buttonVariants({ variant: effectiveVariant, size }), linkBusy && "text-link-busy", className)}
        ref={ref}
        data-busy={busy || undefined}
        data-progress={determinate ? "true" : undefined}
        data-generating={generatingWait || undefined}
        aria-busy={busy || undefined}
        style={determinate ? { ...style, "--busy-progress": `${Math.round(clamped * 100)}%` } : style}
        {...props}
      >
        {children}
      </Comp>
    );
  }
  return (
    <Comp
      className={cn(buttonVariants({ variant: effectiveVariant, size }), linkBusy && "text-link-busy", className)}
      ref={ref}
      data-busy={busy || undefined}
      data-progress={determinate ? "true" : undefined}
      data-eta={generatingWait ? Math.round(Number(etaSeconds)) : undefined}
      data-generating={generatingWait || undefined}
      aria-busy={busy || undefined}
      style={determinate ? { ...style, "--busy-progress": `${Math.round(clamped * 100)}%` } : style}
      {...props}>
      {children}
      {showCountdown && (
        <span data-testid="busy-eta" className="font-normal opacity-80">{countdownSuffix}</span>
      )}
    </Comp>
  );
})
Button.displayName = "Button"

export { Button, buttonVariants }
