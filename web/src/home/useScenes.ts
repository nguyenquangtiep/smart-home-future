import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, readErrorDetail } from "../api/client";
import type { Role, Scene, SceneRun, SceneStep } from "../api/types";
import { isRunFinished } from "./sceneDraft";

const RUN_POLL_MS = 400;
const RUN_HISTORY_LIMIT = 20;

export interface ScenesState {
  status: "loading" | "ready" | "error";
  scenes: Scene[];
  runs: SceneRun[];
  activeRun: SceneRun | null;
  message: string | null;
}

export interface ScenesActions {
  save: (draft: { id: string | null; name: string; steps: SceneStep[] }) => Promise<boolean>;
  remove: (sceneId: string) => Promise<boolean>;
  run: (sceneId: string) => Promise<void>;
  reload: () => void;
}

function failureMessage(status: number, payload: unknown): string {
  const detail = readErrorDetail(payload);
  if (detail) return detail.message;
  return status === 0 ? "Không kết nối được máy chủ." : `Lỗi ${status}. Thử lại sau.`;
}

/** Scenes for one home. Guests list scenes but get no run history (the server refuses it). */
export function useScenes(homeId: string, role: Role, csrfToken: string): ScenesState & ScenesActions {
  const [state, setState] = useState<ScenesState>({
    status: "loading",
    scenes: [],
    runs: [],
    activeRun: null,
    message: null,
  });
  const [reloads, setReloads] = useState(0);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      const scenes = await apiFetch(`/api/v1/homes/${homeId}/scenes`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (scenes.status !== 200) {
        setState((current) => ({ ...current, status: "error", message: failureMessage(scenes.status, scenes.payload) }));
        return;
      }
      let runs: SceneRun[] = [];
      if (role !== "guest") {
        const history = await apiFetch(`/api/v1/homes/${homeId}/scene-runs?limit=${RUN_HISTORY_LIMIT}`, {
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        if (history.status === 200 && Array.isArray(history.payload)) runs = history.payload as SceneRun[];
      }
      setState((current) => ({
        ...current,
        status: "ready",
        scenes: scenes.payload as Scene[],
        runs,
        message: current.message,
      }));
    };
    load().catch(() => {
      if (!controller.signal.aborted) {
        setState((current) => ({ ...current, status: "error", message: "Không kết nối được máy chủ." }));
      }
    });
    return () => controller.abort();
  }, [homeId, role, reloads]);

  const reload = useCallback(() => setReloads((count) => count + 1), []);

  const save: ScenesActions["save"] = async (draft) => {
    const path = draft.id ? `/api/v1/homes/${homeId}/scenes/${draft.id}` : `/api/v1/homes/${homeId}/scenes`;
    const { status, payload } = await apiFetch(path, {
      method: draft.id ? "PUT" : "POST",
      body: { name: draft.name.trim(), steps: draft.steps },
      csrfToken,
    });
    if (status !== 200 && status !== 201) {
      setState((current) => ({ ...current, message: failureMessage(status, payload) }));
      return false;
    }
    setState((current) => ({ ...current, message: null }));
    reload();
    return true;
  };

  const remove: ScenesActions["remove"] = async (sceneId) => {
    const { status, payload } = await apiFetch(`/api/v1/homes/${homeId}/scenes/${sceneId}`, {
      method: "DELETE",
      csrfToken,
    });
    if (status !== 204 && status !== 200) {
      setState((current) => ({ ...current, message: failureMessage(status, payload) }));
      return false;
    }
    setState((current) => ({ ...current, message: null }));
    reload();
    return true;
  };

  const run: ScenesActions["run"] = async (sceneId) => {
    const started = await apiFetch(`/api/v1/homes/${homeId}/scenes/${sceneId}/runs`, {
      method: "POST",
      csrfToken,
      headers: { "Idempotency-Key": crypto.randomUUID() },
    });
    if (started.status !== 202) {
      setState((current) => ({ ...current, message: failureMessage(started.status, started.payload) }));
      return;
    }
    let current = started.payload as SceneRun;
    setState((previous) => ({ ...previous, activeRun: current, message: null }));
    // Poll until the run is final. The server finishes it; this only shows its progress.
    while (!isRunFinished(current) && mounted.current) {
      await new Promise((resolve) => setTimeout(resolve, RUN_POLL_MS));
      if (!mounted.current) return;
      const next = await apiFetch(`/api/v1/homes/${homeId}/scene-runs/${current.id}`);
      if (next.status !== 200) break;
      current = next.payload as SceneRun;
      setState((previous) => ({ ...previous, activeRun: current }));
    }
    if (mounted.current) reload();
  };

  return { ...state, save, remove, run, reload };
}
