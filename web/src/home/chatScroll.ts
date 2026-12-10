/** How close to the end of the thread still counts as "reading the latest message". */
export const NEAR_BOTTOM_PX = 96;

/** True when the thread is scrolled to (or within ``NEAR_BOTTOM_PX`` of) its end. New messages
 *  then follow automatically; otherwise the reader keeps their place. */
export function isNearBottom(scrollTop: number, clientHeight: number, scrollHeight: number): boolean {
  return scrollHeight - (scrollTop + clientHeight) <= NEAR_BOTTOM_PX;
}
