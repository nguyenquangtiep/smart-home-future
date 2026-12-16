import { useEffect, useId, useRef, useState, type FocusEvent, type KeyboardEvent } from "react";

interface Props {
  /** Detail lines of the caller's AI allowance, already worded by quotaDetailLines. */
  lines: string[];
}

/** "Chi tiết hạn mức": the allowance details as a popover anchored to its button (N-05).
 *
 *  The popover floats above the button, so opening it never moves the thread or the composer.
 *  It opens and closes with a click or the keyboard alike. Escape closes it and returns focus to
 *  the button; Tab or focus moving out of the control closes it; a pointer press outside closes
 *  it. Focus is never left on the page body while the popover is open. */
export function QuotaDetail({ lines }: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onPointerDown = (event: PointerEvent) => {
      const root = rootRef.current;
      if (root !== null && event.target instanceof Node && !root.contains(event.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const closeAndReturnFocus = () => {
    setOpen(false);
    toggleRef.current?.focus();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape" && open) {
      event.preventDefault();
      closeAndReturnFocus();
    } else if (event.key === "Tab" && !event.shiftKey && event.target === closeRef.current) {
      // Tab leaves the popover's only control: close it, and let focus move on as usual.
      setOpen(false);
    }
  };

  // Focus moving to an element outside the control closes it. A blur without a new target (a
  // press on plain page content, or a Safari button press) is left to the pointer handler above.
  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    const next = event.relatedTarget;
    if (next instanceof Node && !event.currentTarget.contains(next)) setOpen(false);
  };

  return (
    <div className="quota-detail" ref={rootRef} onKeyDown={onKeyDown} onBlur={onBlur}>
      <button
        ref={toggleRef}
        type="button"
        className="quota-detail__toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        Chi tiết hạn mức
      </button>
      {open && (
        <div id={panelId} className="quota-detail__panel" role="region" aria-label="Chi tiết hạn mức">
          <div className="quota-detail__head">
            <span className="quota-detail__title">Chi tiết hạn mức</span>
            <button
              ref={closeRef}
              type="button"
              className="quota-detail__close"
              onClick={closeAndReturnFocus}
            >
              Đóng
            </button>
          </div>
          <ul className="quota-detail__lines">
            {lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
