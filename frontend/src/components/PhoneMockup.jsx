/**
 * The one phone (Kasra's order, Dec 9 2026): the landing page
 * header's phone mockup is the app's only phone. Until this
 * round the phone stood hand-built inside the hero story —
 * its bezel, screen, notch and home bar written for that one
 * seat — and the Demo + CTA previews stood bare: the editor's
 * stage frame in a plain rounded box, the Export ready player
 * in a plain rounded frame. Kasra ordered both previews
 * presented inside that exact phone, so the phone is lifted
 * into this one shared component and worn by all three seats:
 * the header's hero story, the Demo + CTA editor's preview
 * and the Export ready section's preview.
 *
 * The skin is the header phone's own, moved whole into the
 * .phone-mockup rules in index.css — the bezel body (9px
 * padding, the hairline indigo border, the 34px radius, the
 * dark gradient and its elevation shadows), the screen (26px
 * radius, its layered background and inset ring, the glass
 * sheen lying over it), the Dynamic Island notch with its
 * camera dot, and the home bar. Nothing about the header's
 * look changes: the hero keeps its own size and float through
 * the classes its seat adds, and its pages stand inside the
 * screen exactly as they stood. A seat adds only its layout
 * over the skin — the previews keep their locked sizes (the
 * Dec 9 2026 preview lock on the editor's frame, the Export
 * player's own 300px cap) — so the phone itself can never
 * drift between seats.
 *
 * A presentation shell, nothing more: it owns no state, no
 * playback and no behaviour. The notch, the home bar and the
 * screen's sheen are pointer-events-none in the stylesheet,
 * so a seat's own controls inside the screen work exactly as
 * they did bare.
 *
 * The notch has an opt-out (Kasra's order, Dec 23 2026):
 * the camera island pill sits over the Demo + CTA previews'
 * own pictures, so both CTA phones — the editor's preview
 * and the Export ready preview — pass `notch={false}` and
 * their screens start clean at the top. The hero's phone
 * keeps the island: it is the landing page's picture of a
 * real phone, pill and all. The home bar stays in every
 * seat, and the .phone-mockup-notch rules stay in the
 * stylesheet for the hero.
 */
export function PhoneMockup({ className = "", screenClassName = "", testId, ariaHidden = false, notch = true, children }) {
  return (
    <div
      className={`phone-mockup${className ? ` ${className}` : ""}`}
      data-testid={testId}
      aria-hidden={ariaHidden || undefined}
    >
      <div className={`phone-mockup-screen${screenClassName ? ` ${screenClassName}` : ""}`}>
        {notch && <div className="phone-mockup-notch" aria-hidden="true" />}
        {children}
        <div className="phone-mockup-homebar" aria-hidden="true" />
      </div>
    </div>
  );
}
