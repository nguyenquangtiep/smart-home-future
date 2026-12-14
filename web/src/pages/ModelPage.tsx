import { lazy, Suspense, useCallback, useState } from "react";
import { Maximize2, Minimize2, RotateCcw, ScanLine, Box, CircleDot } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { FloorPlan2D } from "../components/FloorPlan2D";
// The 3D scene is its own chunk: it downloads when the person first shows it.
const HouseScene = lazy(() => import("../twin/HouseScene").then((module) => ({ default: module.HouseScene })));
import { SceneBoundary } from "../twin/SceneBoundary";
import { LegacyAssetNotice } from "../twin/Models";
import type { CameraView } from "../twin/cameraViews";

/** WebGL is optional: without it the same data stays usable on the 2D plan. */
function probeWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
    if (gl === null) return false;
    // The probe only checks support: release its context at once, browsers cap how many are alive.
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}

const WEBGL_AVAILABLE = probeWebGL();

/**
 * The apartment on its own page. Its devices show their backend state, and their controls are in the device drawer.
 * When WebGL is unavailable the same data is drawn on the 2D plan.
 */
export function ModelPage({ active }: { active: boolean }) {
  const { home, devices } = useHome();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [view, setView] = useState<CameraView>({ kind: "fit" });
  const [viewToken, setViewToken] = useState(0);
  const [preferred, setPreferred] = useState<"3d" | "2d">("3d");
  const [showHotspots, setShowHotspots] = useState(true);
  // Full-screen 3D for small screens: the apartment gets the whole viewport, the device drawer stays on top.
  const [expanded, setExpanded] = useState(false);
  // A failed scene (missing WebGL, or an error while drawing) is never mounted again in this visit.
  const [sceneFailed, setSceneFailed] = useState(false);
  const sceneAvailable = WEBGL_AVAILABLE && !sceneFailed;
  const mode: "3d" | "2d" = sceneAvailable ? preferred : "2d";

  // The device drawer opens for the apartment's devices.
  const selected = devices.find((d) => d.id === selectedId) ?? null;
  const room = home.rooms.find((r) => r.id === roomId) ?? null;
  const roomName = (id: string) => home.rooms.find((r) => r.id === id)?.name ?? "Chưa gán phòng";

  const moveCamera = (next: CameraView) => {
    setView(next);
    setViewToken((t) => t + 1);
  };

  const selectDevice = useCallback((deviceId: string) => setSelectedId(deviceId), []);
  const closeDrawer = useCallback(() => setSelectedId(null), []);


  const focusRoom = (id: string) => {
    const target = home.rooms.find((r) => r.id === id);
    if (target === undefined) return;
    setRoomId(id);
    moveCamera({ kind: "room", footprint: target.footprint });
  };


  const resetView = () => {
    setRoomId(null);
    setSelectedId(null);
    moveCamera({ kind: "fit" });
  };

  const selectedDescription = room !== null
    ? `Đang xem: ${room.name}`
    : "Mô hình giả lập · vị trí và trạng thái lấy từ máy chủ";

  return (
    <div className={`model${selected !== null ? " model--drawer" : ""}`}>
      <section className={`card stage${expanded ? " stage--expanded" : ""}`} aria-labelledby="stage-title">
        <div className="stage__toolbar">
          <div className="stage__heading">
            <h2 id="stage-title">Mô hình căn hộ</h2>
            <p className="muted small">{selectedDescription}</p>
          </div>
          <div className="stage__actions" role="toolbar" aria-label="Điều khiển góc nhìn">
            {mode === "3d" && (
              <>
                <button type="button" className="button button--quiet" onClick={resetView} title="Đặt lại góc nhìn">
                  <RotateCcw size={16} aria-hidden="true" /> Đặt lại
                </button>
                <button type="button" className="button button--quiet" onClick={() => moveCamera({ kind: "top" })}>
                  <ScanLine size={16} aria-hidden="true" /> Từ trên
                </button>
                <button type="button" className="button button--quiet" onClick={() => moveCamera({ kind: "fit" })}>
                  <Maximize2 size={16} aria-hidden="true" /> Toàn cảnh
                </button>
                <button
                  type="button"
                  className="button button--quiet"
                  aria-pressed={!showHotspots}
                  onClick={() => setShowHotspots((shown) => !shown)}
                >
                  <CircleDot size={16} aria-hidden="true" /> {showHotspots ? "Ẩn điểm điều khiển" : "Hiện điểm điều khiển"}
                </button>
                <button
                  type="button"
                  className="button button--quiet"
                  aria-pressed={expanded}
                  onClick={() => setExpanded((on) => !on)}
                >
                  {expanded ? <Minimize2 size={16} aria-hidden="true" /> : <Maximize2 size={16} aria-hidden="true" />}
                  {expanded ? " Thu nhỏ" : " Toàn màn hình"}
                </button>
              </>
            )}
            <button
              type="button"
              className="button"
              aria-pressed={mode === "2d"}
              disabled={!sceneAvailable}
              onClick={() => setPreferred(mode === "3d" ? "2d" : "3d")}
            >
              <Box size={16} aria-hidden="true" /> {mode === "3d" || !sceneAvailable ? "Sơ đồ 2D" : "Mô hình 3D"}
            </button>
          </div>
        </div>

        {/* Its labels are portalled into the canvas container, so the whole container unmounts with the canvas. */}
        <LegacyAssetNotice />
        {sceneAvailable && (
          <div
            className={`stage__canvas${showHotspots ? "" : " stage__canvas--clean"}`}
            role="region"
            aria-label="Mô hình 3D. Dùng chuột hoặc hai ngón tay để xoay và phóng to. Có thể chọn thiết bị bằng nút trên mô hình hoặc bằng sơ đồ 2D."
            hidden={mode !== "3d"}
          >
            <SceneBoundary onFailure={() => setSceneFailed(true)}>
              <Suspense fallback={null}>
                <HouseScene
                  home={home}
                  devices={devices}
                  selectedId={selectedId}
                  active={active && mode === "3d"}
                  view={view}
                  viewToken={viewToken}
                  onSelect={selectDevice}
                  onFocusRoom={focusRoom}
                />
              </Suspense>
            </SceneBoundary>
          </div>
        )}
        {mode === "2d" && (
          <div className="stage__plan">
            {!sceneAvailable && (
              <p className="muted small" role="status">
                Trình duyệt này không hiển thị được mô hình 3D, nên trang dùng sơ đồ 2D với cùng dữ liệu và thao tác.
              </p>
            )}
            <FloorPlan2D home={home} devices={devices} selectedId={selectedId} onSelect={selectDevice} onFocusRoom={focusRoom} />
          </div>
        )}
        <ul className="legend" aria-label="Chú thích màu">
          <li className="legend__item"><span className="legend__swatch legend__swatch--pending" /> Đang chờ xác minh</li>
          <li className="legend__item"><span className="legend__swatch legend__swatch--stale" /> Cũ hoặc chưa rõ</li>
          <li className="legend__item"><span className="legend__swatch legend__swatch--offline" /> Mất kết nối</li>
        </ul>
      </section>

      {selected !== null && (
        <DeviceDrawer key={selected.id} device={selected} roomName={roomName(selected.room_id)} onClose={closeDrawer} />
      )}
    </div>
  );
}
