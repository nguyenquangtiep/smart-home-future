import { useEffect, useRef, useState } from "react";
import { ApiError, apiRequest } from "../api/client";
import type { AiInteraction, AiInteractionPage, GovernanceSummary } from "../api/types";
import { historyQuery, summaryQuery, type GovernanceFilters } from "./format";

export type Loadable<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

export function governanceErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return "Chỉ chủ nhà xem được trang quản trị AI.";
  }
  return "Không tải được dữ liệu. Hãy thử lại.";
}

/** Metrics over the whole selected range. A new range discards the old result, so no stale numbers stay. */
export function useGovernanceSummary(
  homeId: string,
  range: { from: string; to: string },
  reloadKey: number,
): Loadable<GovernanceSummary> {
  const [state, setState] = useState<Loadable<GovernanceSummary>>({ status: "loading" });
  const query = summaryQuery(range);
  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    apiRequest<GovernanceSummary>(`/api/v1/homes/${homeId}/ai-interactions/summary${query}`, {
      signal: controller.signal,
    })
      .then((data) => setState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState({ status: "error", message: governanceErrorMessage(error) });
      });
    return () => controller.abort();
  }, [homeId, query, reloadKey]);
  return state;
}

export interface InteractionList {
  items: AiInteraction[];
  nextCursor: string | null;
  loading: boolean;
  error: string | null;
  loadMore: () => void;
}

/**
 * Paged history. Changing a filter starts again from the first page; "load more" appends the next
 * page under the same filters. Responses for an older filter are ignored.
 */
export function useInteractionList(
  homeId: string,
  filters: GovernanceFilters,
  pageSize: number,
  reloadKey: number,
): InteractionList {
  const [items, setItems] = useState<AiInteraction[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const generation = useRef(0);

  const fetchPage = (cursor: string | null, append: boolean) => {
    generation.current += 1;
    const current = generation.current;
    setLoading(true);
    setError(null);
    apiRequest<AiInteractionPage>(
      `/api/v1/homes/${homeId}/ai-interactions?${historyQuery(filters, cursor, pageSize)}`,
    )
      .then((page) => {
        if (current !== generation.current) return;
        setItems((previous) => (append ? [...previous, ...page.items] : page.items));
        setNextCursor(page.next_cursor);
      })
      .catch((failure: unknown) => {
        if (current !== generation.current) return;
        setError(governanceErrorMessage(failure));
      })
      .finally(() => {
        if (current === generation.current) setLoading(false);
      });
  };

  const filterKey = JSON.stringify(filters);
  useEffect(() => {
    fetchPage(null, false);
    // Only the filters, page size and reload key restart the list; fetchPage reads them directly.
  }, [homeId, filterKey, pageSize, reloadKey]);

  const loadMore = () => {
    if (nextCursor !== null && !loading) fetchPage(nextCursor, true);
  };

  return { items, nextCursor, loading, error, loadMore };
}
