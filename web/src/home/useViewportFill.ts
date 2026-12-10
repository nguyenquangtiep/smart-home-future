import { useLayoutEffect, type RefObject } from "react";

/** Below this many pixels of lost height the viewport change is treated as an on-screen keyboard. */
const KEYBOARD_THRESHOLD_PX = 120;
/** With a keyboard open, keep only a small margin: the space reserved for the bottom navigation
 *  is hidden behind the keyboard anyway. */
const KEYBOARD_MARGIN_PX = 8;
const MIN_HEIGHT_PX = 280;

/**
 * Height that makes an element end at the bottom of the visible viewport, leaving room for what
 * the layout puts below it (``trailing``: content padding and the space reserved for the fixed
 * bottom navigation). ``visualViewport`` shrinks when a virtual keyboard opens, so the composer
 * stays above it. Pure, unit tested.
 */
export function fillHeight(input: {
  top: number;
  viewportHeight: number;
  viewportOffsetTop: number;
  layoutHeight: number;
  trailing: number;
}): number {
  const keyboard = input.layoutHeight - input.viewportHeight > KEYBOARD_THRESHOLD_PX;
  const below = keyboard ? Math.min(input.trailing, KEYBOARD_MARGIN_PX) : input.trailing;
  const bottom = input.viewportHeight + input.viewportOffsetTop - below;
  return Math.max(Math.floor(bottom - input.top), MIN_HEIGHT_PX);
}

/** Space the document keeps below ``element`` (padding of its ancestors), in pixels. */
function trailingSpace(element: HTMLElement): number {
  let total = 0;
  for (let node = element.parentElement; node !== null && node !== document.documentElement; node = node.parentElement) {
    const style = getComputedStyle(node);
    total += parseFloat(style.paddingBottom) || 0;
    total += parseFloat(style.borderBottomWidth) || 0;
  }
  return Math.ceil(total);
}

/** Keeps ``ref``'s height fitted to the visible viewport while ``active``. */
export function useViewportFill(ref: RefObject<HTMLElement | null>, active: boolean): void {
  useLayoutEffect(() => {
    const element = ref.current;
    if (!active || element === null) return;
    const viewport = window.visualViewport;
    const update = () => {
      const height = `${fillHeight({
        // Both values are in layout-viewport coordinates, so page scroll cancels out.
        top: element.getBoundingClientRect().top,
        viewportHeight: viewport?.height ?? window.innerHeight,
        viewportOffsetTop: viewport?.offsetTop ?? 0,
        layoutHeight: window.innerHeight,
        trailing: trailingSpace(element),
      })}px`;
      if (element.style.height !== height) element.style.height = height;
    };
    update();
    viewport?.addEventListener("resize", update);
    viewport?.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, { passive: true });
    // Content above the page (the safety banner) can change height: refit then too.
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    if (element.parentElement) observer?.observe(element.parentElement);
    return () => {
      viewport?.removeEventListener("resize", update);
      viewport?.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update);
      observer?.disconnect();
      element.style.height = "";
    };
  }, [ref, active]);
}
