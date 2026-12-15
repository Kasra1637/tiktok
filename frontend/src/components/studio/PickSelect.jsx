import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

/**
 * The unified selection design (Kasra's order, Dec 11 2026,
 * approved from his mock): every pick in the Hook container
 * and in Place and Wardrobe, on both pages, wears ONE face —
 *
 *   - a list pick is ONE button showing only its current
 *     choice, with a small chevron at its right edge; the
 *     option list stays hidden until the button opens it —
 *     no pill rows, no segmented groups, no stacked options,
 *     no sliders;
 *   - the picks stand as columns in one row, separated by
 *     polished hairline dividers that fade gently at their
 *     top and bottom ends (the .pick-row treatment in
 *     index.css, over the section-trio grid);
 *   - a pick's full value lives ONLY inside its own
 *     drop-down — on the button's face and in its menu.
 *     The shared info line that stood under the row under
 *     the Dec 11 design (naming only the pick just changed,
 *     its space always reserved) is removed whole by
 *     Kasra's order of Dec 12 2026, stated as a standing
 *     law: all the information belongs to its designated
 *     UI and toggle, not sitting outside anywhere else.
 *     In practice the line read as stray text at the row's
 *     left — "Woman" after a Clothing for pick, "First-
 *     frame match on" after a tool flip — so no such line
 *     stands anywhere now, and no space is reserved for
 *     one: selecting or flipping a pick writes no text
 *     outside its own toggle.
 *
 * Every selection button shares one height, one border and
 * one quiet face (.pick-select-button); the titles keep the
 * shared eyebrow face the groups already wear. Every option,
 * word and behaviour stays exactly as reachable as it was —
 * the design rearranges the picks, it removes nothing.
 *
 * The same day's fix round (Kasra's orders, from his live
 * screenshots) adds the standing rules the stylesheet states
 * with the faces: a button stays contained in its own column
 * (the row stretches its cells' contents; a long name
 * ellipsizes inside the button and stands whole in the
 * button's menu), every head in the row stands at the one
 * fixed .pick-head height so the buttons share one baseline,
 * a pick shows at most three options (Kasra's universal three
 * cap — the dealt sets are capped where they are dealt), and
 * the menu carries no scroller: it sizes to its three options
 * at most, and long option text wraps inside it.
 *
 * PickDropDown is the list pick's button + menu, drawn by
 * the app like every dropdown here (the AppSelect contract,
 * ADRs 0162/0163: focus stays on the button, Escape and an
 * outside press close, the chosen option wears the selection
 * indigo with a check). Its rest pattern is the voice pick's:
 * while no pick stands (current outside the options), the
 * button shows the resting option's label — or restLabel
 * where the seat names one ("Not set") — and no option
 * reads as chosen.
 *
 * The menu's direction is measured, never assumed (Dec 14
 * 2026, Kasra's live report): a list that opens near the
 * page bottom opened downward into the Create wizard's
 * sticky bottom bar, and a choice sat hidden under the bar.
 * At open the control measures the room below its button —
 * bounded by the sticky bar's top edge wherever that bar
 * stands — and when that room cannot hold the list while
 * the room above is larger, the menu opens upward instead
 * (.pick-select-menu-up in index.css). The options, their
 * order, their words and the pick wiring are untouched:
 * only the side the list stands on ever changes.
 *
 * PickRow is the row shell: it carries the columns and the
 * dividers (through its CSS) — nothing else stands under
 * it. The Opening Tools stand inside the hook picks rows
 * since Dec 11 2026 (Kasra's layout order), as one column
 * among the picks beside them.
 */
export function PickRow({ children, rowClassName = "" }) {
  return <div className={`pick-row ${rowClassName}`}>{children}</div>;
}

export function PickDropDown({
  options,
  current,
  onChange,
  disabled = false,
  testId,
  ariaLabel,
  restValue,
  restLabel,
  dataValue,
  note,
}) {
  const [open, setOpen] = useState(false);
  const [dropUp, setDropUp] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const wrapRef = useRef(null);
  const buttonRef = useRef(null);
  const listRef = useRef(null);

  const found = options.findIndex((option) => option.value === current);
  const restFound = options.findIndex((option) => option.value === restValue);
  const buttonLabel = found >= 0
    ? options[found].label
    : restLabel ?? (restFound >= 0 ? options[restFound].label : "");

  // Whether the list must open upward: the room below the
  // button — the viewport's height, cut at the sticky bottom
  // bar's top edge wherever that bar stands, since no list
  // may open underneath it — cannot hold the menu, and the
  // room above the button is the larger side. Measured at
  // open with an estimate (an option row stands 32px at its
  // one-line height, plus the menu's own padding and border),
  // then corrected with the menu's real height once it stands.
  const measureDropUp = (menuHeight) => {
    const button = buttonRef.current;
    if (!button || typeof window === "undefined") return false;
    const rect = button.getBoundingClientRect();
    let floor = window.innerHeight || 0;
    const bar = document.querySelector('[data-testid="wizard-arrows"]');
    if (bar) {
      const barRect = bar.getBoundingClientRect();
      if (barRect.top > rect.bottom) floor = Math.min(floor, barRect.top - 8);
    }
    const below = floor - rect.bottom - 6;
    const above = rect.top - 6;
    return below < menuHeight && above > below;
  };

  const openMenu = () => {
    if (disabled) return;
    setDropUp(measureDropUp(options.length * 40 + 10));
    setOpen(true);
    setActiveIndex(found >= 0 ? found : restFound >= 0 ? restFound : 0);
    buttonRef.current?.focus();
  };
  const closeMenu = () => setOpen(false);
  const choose = (index) => {
    const option = options[index];
    setOpen(false);
    buttonRef.current?.focus();
    if (option && option.value !== current) {
      onChange?.(option.value);
    }
  };
  const moveActive = (delta) => {
    setActiveIndex((index) => {
      if (options.length === 0) return -1;
      const next = index < 0 ? (delta > 0 ? 0 : options.length - 1)
        : (((index + delta) % options.length) + options.length) % options.length;
      return next;
    });
  };
  const onButtonKeyDown = (event) => {
    if (disabled) return;
    const { key } = event;
    if (!open) {
      if (key === "ArrowDown" || key === "ArrowUp") {
        event.preventDefault();
        openMenu();
      }
      return;
    }
    switch (key) {
      case "ArrowDown":
        event.preventDefault();
        moveActive(1);
        break;
      case "ArrowUp":
        event.preventDefault();
        moveActive(-1);
        break;
      case "Home":
        event.preventDefault();
        setActiveIndex(options.length ? 0 : -1);
        break;
      case "End":
        event.preventDefault();
        setActiveIndex(options.length ? options.length - 1 : -1);
        break;
      case "Enter":
      case " ":
        event.preventDefault();
        if (activeIndex >= 0) choose(activeIndex);
        else setOpen(false);
        break;
      case "Escape":
        event.preventDefault();
        setOpen(false);
        break;
      case "Tab":
        setOpen(false);
        break;
      default:
        break;
    }
  };
  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open ]);
  useEffect(() => {
    if (open && activeIndex >= 0) {
      listRef.current
        ?.querySelector(`[data-index="${activeIndex}"]`)
        ?.scrollIntoView?.({ block: "nearest" });
    }
  }, [open, activeIndex]);
  // The open-time estimate is corrected with the menu's real
  // height once it stands (a wrapped option row stands taller
  // than the estimate's one line), so the side the list stands
  // on is settled by the list itself, not the guess.
  useEffect(() => {
    if (!open) return;
    const menu = listRef.current;
    if (!menu || menu.offsetHeight <= 0) return;
    setDropUp(measureDropUp(menu.offsetHeight));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open ]);

  return (
    <div
      className="pick-select"
      data-testid={testId}
      data-value={dataValue ?? (current || "")}
      ref={wrapRef}
    >
      <button
        ref={buttonRef}
        type="button"
        disabled={disabled}
        data-testid={testId ? `${testId}-button` : undefined}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        className="pick-select-button focus-ring"
        onClick={() => (open ? closeMenu() : openMenu())}
        onKeyDown={onButtonKeyDown}
      >
        <span className="pick-select-label">{buttonLabel}</span>
        <ChevronDown
          aria-hidden="true"
          className={`h-4 w-4 shrink-0 ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div
          className={dropUp ? "pick-select-menu pick-select-menu-up" : "pick-select-menu"}
          role="listbox"
          aria-label={ariaLabel}
          data-placement={dropUp ? "up" : "down"}
          data-testid={testId ? `${testId}-menu` : undefined}
          ref={listRef}
        >
          {options.map((option, index) => {
            const picked = index === found;
            return (
              <button
                key={option.value || "auto"}
                type="button"
                role="option"
                aria-selected={picked}
                data-index={index}
                data-value={option.value}
                data-testid={testId ? `${testId}-${option.value || "auto"}` : undefined}
                className={`pick-select-option ${picked ? "pick-select-option-picked" : ""} ${index === activeIndex ? "pick-select-option-active" : ""}`}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => choose(index)}
              >
                <span className="pick-select-check" aria-hidden="true">
                  {picked && <Check className="h-4 w-4" />}
                </span>
                <span>{option.label}</span>
              </button>
            );
          })}
        </div>
      )}
      {note ? (
        // The standing explanation note (Kasra's order, Dec 12
        // 2026): one or two short plain lines under the pick, in
        // the Opening Tools link note's face (.pick-note in
        // index.css), saying what the selection means — what it
        // steers, what choosing it changes. It is a fixed
        // explanation of the pick itself, never a restatement of
        // the pick's current value: values still live only
        // inside their own drop-down.
        <p className="pick-note" data-testid={testId ? `${testId}-note` : undefined}>
          {note}
        </p>
      ) : null}
    </div>
  );
}
