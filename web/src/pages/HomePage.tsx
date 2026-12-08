import { useState } from "react";
import { Maximize2, RotateCcw, ScanLine, Box } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { ContextPanel } from "../components/ContextPanel";
import { FloorPlan2D } from "../components/FloorPlan2D";
import { StatusStrip } from "../components/StatusStrip";
import { ActivityFeed } from "../components/ActivityFeed";
import { HouseScene } from "../twin/HouseScene";
import type { CameraView } from "../twin/cameraViews";

/** WebGL is optional: without it the same data stays usable on the 2D plan. */
function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

const WEBGL_AVAILABLE = hasWebGL();

/** Primary screen: status, the 3D house in the centre, context controls on the right, activity below. */
export function HomePage({ active }: { active: boolean }) {
  const { home, devices } = useHome();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [view, setView] = useState<CameraView>({ kind: "fit" });
  const [viewToken, setViewToken] = useState(0);
  const [mode, setMode] = useState<"3d" | "2d">(WEBGL_AVAILABLE ? "3d" : "2d");

  const selected = devices.find((d) => d.id === selectedId) ?? null;
  const room = home.rooms.find((r) => r.id === roomId) ?? null;

  const moveCamera = (next: CameraView) => {
    setView(next);
    setViewToken((t) => t + 1);
  };

  const selectDevice = (deviceId: string) => {
    setSelectedId(deviceId);
    setRoomId(null);
  };

  const focusRoom = (id: string) => {
    const target = home.rooms.find((r) => r.id === id);
    if (target === undefined) return;
    setRoomId(id);
    setSelectedId(null);
    moveCamera({ kind: "room", footprint: target.footprint });
  };

  const resetView = () => {
    setRoomId(null);
    setSelectedId(null);
    moveCamera({ kind: "fit" });
  };

  return (
    <div className="home">
      <StatusStrip />
      <div className="home__main">
        <section className="card stage" aria-labelledby="stage-title">
          <div className="stage__toolbar">
            <div>
              <h2 id="stage-title">Mô hình nhà</h2>
              <p className="muted small">Mô hình giả lập · vị trí và trạng thái lấy từ máy chủ</p>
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
                </>
              )}
              <button
                type="button"
                className="button"
                aria-pressed={mode === "2d"}
                disabled={!WEBGL_AVAILABLE}
                onClick={() => setMode(mode === "3d" ? "2d" : "3d")}
              >
                <Box size={16} aria-hidden="true" /> {mode === "3d" ? "Sơ đồ 2D" : "Mô hình 3D"}
              </button>
            </div>
          </div>

          {/* The 3D canvas stays mounted in 2D mode: unmounting it while its labels are portalled
              into the canvas container breaks React's DOM bookkeeping. */}
          <div className="stage__canvas" role="region" aria-label="Mô hình 3D. Dùng chuột hoặc hai ngón tay để xoay và phóng to. Có thể chọn thiết bị bằng nút trên mô hình hoặc bằng sơ đồ 2D." hidden={mode !== "3d"}>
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
          </div>
          {mode === "2d" && (
            <div className="stage__plan">
              <FloorPlan2D home={home} devices={devices} selectedId={selectedId} onSelect={selectDevice} onFocusRoom={focusRoom} />
            </div>
          )}

          <ul className="legend" aria-label="Chú thích màu">
            <li className="legend__item"><span className="legend__swatch legend__swatch--confirmed" /> Đã xác nhận</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--simulated" /> Giả lập</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--pending" /> Đang chờ xác minh</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--stale" /> Cũ hoặc chưa rõ</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--offline" /> Mất kết nối</li>
          </ul>
        </section>

        <aside className="side">
          <ContextPanel
            selected={selected}
            room={room}
            onSelect={selectDevice}
            onClearSelection={() => setSelectedId(null)}
            onClearRoom={() => {
              setRoomId(null);
              moveCamera({ kind: "fit" });
            }}
          />
        </aside>
      </div>
      <ActivityFeed />
    </div>
  );
}
