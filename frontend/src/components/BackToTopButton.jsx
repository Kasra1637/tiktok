import { useEffect, useState } from "react";
import { ArrowUp } from "lucide-react";

/* The scroll depth at which the button stands (Kasra's order,
   Dec 24 2026): about two thirds of a screen, so a short page
   that never scrolls this far never shows it. */
const SHOW_AFTER_PX = 600;

/**
 * The one back-to-top button (Kasra's order, Dec 24 2026): the
 * same round indigo button, wearing the logo tile's gradient and
 * glow, stands in the app frame (AppShell) and in the marketing
 * frame (Marketing) — one component, one behaviour, no per-page
 * variants. Hidden at the top of a page; once the founder has
 * scrolled past SHOW_AFTER_PX it fades in at the bottom right,
 * clear of the centred ListenDock, and fades out again near the
 * top. One tap smooth-scrolls back to the top.
 */
export function BackToTopButton() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const onScroll = () => setVisible(window.scrollY > SHOW_AFTER_PX);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <button
      type="button"
      data-testid="back-to-top"
      aria-label="Back to top"
      aria-hidden={!visible}
      tabIndex={visible ? 0 : -1}
      onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
      className={`fixed bottom-4 right-4 z-40 flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-br from-[color:var(--brand-indigo)] to-[color:var(--brand-indigo-dark)] text-white shadow-[var(--glow-indigo)] transition-opacity duration-300 ${
        visible ? "opacity-100" : "pointer-events-none opacity-0"
      }`}
    >
      <ArrowUp className="h-5 w-5" aria-hidden="true" />
    </button>
  );
}

export default BackToTopButton;
