import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { INSPECTION_PRESET_ORDER, LIVING_CAMERA_PRESETS, type LivingCameraId } from "../twin/livingCamera";
import { Maximize2, Minimize2, RotateCcw, ScanLine, Box, CircleDot } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { FloorPlan2D } from "../components/FloorPlan2D";
// Each 3D scene is its own chunk, so a visitor who opens the Living house does not download the legacy scene, and the
// reverse. The chunks load when their scene is first shown.
const HouseScene = lazy(() => import("../twin/HouseScene").then((module) => ({ default: module.HouseScene })));
const LivingHouse3D = lazy(() => import("../twin/LivingHouse3D").then((module) => ({ default: module.LivingHouse3D })));
import { LivingPlan2D } from "../twin/LivingPlan2D";
import { SceneBoundary } from "../twin/SceneBoundary";
import { LegacyAssetNotice } from "../twin/Models";
import type { CameraView } from "../twin/cameraViews";
import { FLOOR_VIEWS, roomVisibleInView, type FloorView, type HouseChoice } from "../twin/housePreview";
import { LIVING_HOME } from "../twin/houseModel";
import { LIVING_HOME_ID, livingBindings, sceneMarkers } from "../twin/livingDevices";
import { lightingPlan } from "../twin/livingLights";
import { applianceStates } from "../twin/livingAppliances";
import { useConfirmedCurtainClosures } from "../twin/useConfirmedCurtains";
import { MARKER_COLOUR, MARKER_DISPLAY_DEFAULT, MARKER_DISPLAY_LABEL, MARKER_LABEL, MARKER_STATES, attentionCount, markerIsVisible, markerScenePosition, type MarkerDisplay } from "../twin/livingMarkers";
import { HOUSE_FURNITURE } from "../twin/livingFurnishing";
import { deviceFocusPose, roomInspectionPose, roomWindowPose } from "../twin/livingRoomCamera";
import { DEFAULT_SIMULATED_HOUR, ENVIRONMENT_PRESETS, formatSimulatedHour, presetForHour } from "../twin/environment";
import { isQualitySetting, QUALITY_LEVELS, readQualitySetting, resolveQuality, writeQualitySetting, type DeviceSignals, type QualitySetting } from "../twin/livingQuality";

/** Static device signals used by the automatic quality choice. Read once per setting change, not per frame. */
function deviceSignals(): DeviceSignals {
  const nav = navigator as Navigator & { deviceMemory?: number };
  return {
    hardwareConcurrency: nav.hardwareConcurrency,
    deviceMemory: nav.deviceMemory,
    coarsePointer: typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches,
  };
}

const QUALITY_LABEL = { low: "Thấp", medium: "Vừa", high: "Cao" } as const;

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

const HOUSE_LABEL: Record<HouseChoice, string> = { legacy: "Nhà mẫu hiện tại", living: "Nhà Living" };
const FLOOR_LABEL: Record<FloorView, string> = { overview: "Toàn nhà", ground: "Tầng trệt", upper: "Tầng lầu" };

/** The Living binding is checked once. A problem is logged, so a broken contract is visible rather than silent. */
const LIVING_BINDINGS = livingBindings();
if (LIVING_BINDINGS.problems.length > 0) {
  console.error("Living Home contract problems:", LIVING_BINDINGS.problems);
}

/**
 * The house on its own page. Legacy Home and Living Home (when the session lists it) show backend devices: their
 * state, and their controls through the device drawer. Without the Living home in the session, the Living House
 * is a read-only architectural preview with no devices, states or controls.
 */
export function ModelPage({
  active,
  houseChoice,
  onHouseChange,
}: {
  active: boolean;
  houseChoice: HouseChoice;
  onHouseChange: (choice: HouseChoice) => void;
}) {
  const { home, devices, commands } = useHome();
  // The active home is Living only when the session lists it. A Living choice without that home is the preview.
  const liveHome = home.id === LIVING_HOME_ID;
  const living = liveHome || houseChoice === "living";
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [floorView, setFloorView] = useState<FloorView>("overview");
  const [view, setView] = useState<CameraView>({ kind: "fit" });
  // Living camera preset (reference or inspection view). Any other camera move turns it off.
  const [preset, setPreset] = useState<LivingCameraId | null>(null);
  // Interior room chosen for an eye-level inspection view. Any other camera move clears it.
  const [inspectRoomId, setInspectRoomId] = useState<string | null>(null);
  /** When set, the room inspection looks at its window instead of a room corner. */
  const [inspectWindow, setInspectWindow] = useState(false);
  /** How device markers are drawn (livingMarkers.ts). Presentation only: it never changes a device or sends a command. */
  const [markerDisplay, setMarkerDisplay] = useState<MarkerDisplay>(MARKER_DISPLAY_DEFAULT);
  /** Living device the eye-level view looks at (a device focus). Null means the room view. */
  const [focusDeviceId, setFocusDeviceId] = useState<string | null>(null);
  // Simulated clock for the lighting only. It never sends a command or changes a confirmed device state.
  const [simulatedHour, setSimulatedHour] = useState<number>(DEFAULT_SIMULATED_HOUR);
  // Rendering quality chosen by the user (saved in this browser). Automatic resolves to a level from the device.
  const [qualitySetting, setQualitySetting] = useState<QualitySetting>(() => readQualitySetting(window.localStorage));
  const quality = useMemo(() => resolveQuality(qualitySetting, deviceSignals()), [qualitySetting]);
  // Hides the walls close to the inspection camera. It is on by default, because small rooms need it.
  const [cutaway, setCutaway] = useState(true);
  // Hides the procedural exterior seen through the windows, for inspection only. The lighting is not affected.
  const [showExterior, setShowExterior] = useState<boolean>(true);
  const chooseQuality = (value: string) => {
    if (!isQualitySetting(value)) return;
    setQualitySetting(value);
    writeQualitySetting(window.localStorage, value);
  };
  const [viewToken, setViewToken] = useState(0);
  const [preferred, setPreferred] = useState<"3d" | "2d">("3d");
  const [showHotspots, setShowHotspots] = useState(true);
  // Full-screen 3D for small screens: the apartment gets the whole viewport, the device drawer stays on top.
  const [expanded, setExpanded] = useState(false);
  // On phones the advanced inspection controls start collapsed so the 3D viewport stays in view (V6.1 phase 4E).
  const [advancedOpen, setAdvancedOpen] = useState(false);
  // A failed scene (missing WebGL, or an error while drawing) is never mounted again in this visit.
  const [sceneFailed, setSceneFailed] = useState(false);
  const sceneAvailable = WEBGL_AVAILABLE && !sceneFailed;
  const mode: "3d" | "2d" = sceneAvailable ? preferred : "2d";

  // The device drawer opens for the active home's devices. The Living preview has no devices, so it opens nothing.
  const selected = living && !liveHome ? null : (devices.find((d) => d.id === selectedId) ?? null);
  // Living device markers exist only when the Living home is active. Each one carries a backend-derived state.
  const markers = useMemo(() => (liveHome ? sceneMarkers(LIVING_BINDINGS.bindings, devices, commands) : []), [liveHome, devices, commands]);
  // Confirmed state of the registered lights. Only the backend value (and its trust status) decides a light.
  const lighting = useMemo(() => (liveHome ? lightingPlan(devices, LIVING_BINDINGS.bindings) : []), [liveHome, devices]);
  const appliances = useMemo(() => (liveHome ? applianceStates(devices, LIVING_BINDINGS.bindings) : []), [liveHome, devices]);
  // Curtain panels follow the confirmed backend position. Held values are cleared when Living Home is not active.
  const curtainClosures = useConfirmedCurtainClosures(LIVING_BINDINGS.bindings, devices, liveHome);
  // Markers drawn in the scene and on the plan. Attention states stay visible in every mode except hidden; see markerIsVisible.
  const visibleMarkers = useMemo(
    () =>
      markers.filter((marker) =>
        markerIsVisible(marker, markerDisplay, {
          roomId: roomId,
          deviceId: focusDeviceId ?? selectedId,
          inspectingRoomId: inspectRoomId,
        }),
      ),
    [markers, markerDisplay, roomId, focusDeviceId, selectedId, inspectRoomId],
  );
  const attentionMarkers = useMemo(() => attentionCount(markers), [markers]);
  const room = !living ? (home.rooms.find((r) => r.id === roomId) ?? null) : null;
  const livingRoom = living ? (LIVING_HOME.rooms.find((r) => r.id === roomId) ?? null) : null;
  const roomName = (id: string) => home.rooms.find((r) => r.id === id)?.name ?? "Chưa gán phòng";

  const moveCamera = (next: CameraView) => {
    setPreset(null);
    setInspectRoomId(null);
    setFocusDeviceId(null);
    setView(next);
    setViewToken((t) => t + 1);
  };

  const selectDevice = useCallback((deviceId: string) => setSelectedId(deviceId), []);
  const closeDrawer = useCallback(() => setSelectedId(null), []);

  /** Switching house resets floor, room and drawer so no selection from one house leaks into the other. */
  const switchHouse = (next: HouseChoice) => {
    if (next === houseChoice) return;
    onHouseChange(next);
    setFloorView("overview");
    setRoomId(null);
    setSelectedId(null);
    moveCamera({ kind: "fit" });
  };

  const focusRoom = (id: string) => {
    const target = home.rooms.find((r) => r.id === id);
    if (target === undefined) return;
    setRoomId(id);
    moveCamera({ kind: "room", footprint: target.footprint });
  };

  const focusLivingRoom = (id: string) => {
    const target = LIVING_HOME.rooms.find((r) => r.id === id);
    if (target === undefined) return;
    setRoomId(id);
    // A room on a hidden floor brings its floor into view, so the selection is never invisible.
    if (!roomVisibleInView(LIVING_HOME, id, floorView)) {
      const floorLevel = LIVING_HOME.floors.find((floor) => floor.id === target.floorId)?.level;
      setFloorView(floorLevel === 0 ? "ground" : "upper");
    }
    moveCamera({ kind: "room", footprint: target.footprint });
  };

  const chooseLivingRoom = (id: string | null) => {
    setRoomId(id);
    if (id !== null) focusLivingRoom(id);
  };

  const roomPose = useMemo(() => {
    if (inspectRoomId === null) return null;
    if (focusDeviceId !== null) {
      // Device focus: the shared pose from the device's canonical scene position. Falls back to the room view when no clear pose exists.
      const binding = LIVING_BINDINGS.bindings.find((b) => b.id === focusDeviceId);
      const devicePose = binding === undefined ? null : deviceFocusPose(LIVING_HOME, binding.roomId, markerScenePosition(LIVING_HOME, binding), HOUSE_FURNITURE);
      if (devicePose !== null) return devicePose;
    }
    const windowPose = inspectWindow ? roomWindowPose(LIVING_HOME, inspectRoomId, HOUSE_FURNITURE) : null;
    return windowPose ?? roomInspectionPose(LIVING_HOME, inspectRoomId, HOUSE_FURNITURE);
  }, [inspectRoomId, inspectWindow, focusDeviceId]);

  /** Eye-level view of one interior room. The room's floor is shown, as plan selection does. */
  const inspectRoom = (id: string | null) => {
    const target = id === null ? undefined : LIVING_HOME.rooms.find((r) => r.id === id);
    if (target === undefined) {
      moveCamera({ kind: "fit" });
      return;
    }
    setRoomId(id);
    if (!roomVisibleInView(LIVING_HOME, target.id, floorView)) {
      const floorLevel = LIVING_HOME.floors.find((floor) => floor.id === target.floorId)?.level;
      setFloorView(floorLevel === 0 ? "ground" : "upper");
    }
    setPreset(null);
    setFocusDeviceId(null);
    setInspectRoomId(target.id);
    setViewToken((t) => t + 1);
  };

  /** Eye-level view of one living device. Its room and floor are shown, as room selection does. Null clears the focus. */
  const inspectDevice = (id: string | null) => {
    const binding = id === null ? undefined : LIVING_BINDINGS.bindings.find((b) => b.id === id);
    if (binding === undefined) {
      setFocusDeviceId(null);
      return;
    }
    const target = LIVING_HOME.rooms.find((r) => r.id === binding.roomId);
    if (target === undefined) return;
    setRoomId(target.id);
    if (!roomVisibleInView(LIVING_HOME, target.id, floorView)) {
      const floorLevel = LIVING_HOME.floors.find((floor) => floor.id === target.floorId)?.level;
      setFloorView(floorLevel === 0 ? "ground" : "upper");
    }
    setPreset(null);
    setInspectRoomId(target.id);
    setFocusDeviceId(binding.id);
    setViewToken((t) => t + 1);
  };

  /**
   * Choosing a floor view leaves any eye-level room or device inspection, so the camera moves to the floor. The selected
   * room is kept only when that room is on the newly shown floor.
   */
  const chooseFloor = (next: FloorView) => {
    setFloorView(next);
    setInspectRoomId(null);
    setFocusDeviceId(null);
    if (roomId !== null && !roomVisibleInView(LIVING_HOME, roomId, next)) setRoomId(null);
    setViewToken((t) => t + 1);
  };

  const resetView = () => {
    setRoomId(null);
    setSelectedId(null);
    moveCamera({ kind: "fit" });
  };

  const selectedDescription = living
    ? livingRoom !== null
      ? `Đang xem: ${livingRoom.name}`
      : liveHome
        ? "Nhà Living · thiết bị mô phỏng do máy chủ quản lý"
        : "Bản xem trước kiến trúc · không có thiết bị hay trạng thái"
    : room !== null
      ? `Đang xem: ${room.name}`
      : "Mô hình giả lập · vị trí và trạng thái lấy từ máy chủ";

  return (
    <div className={`model${selected !== null ? " model--drawer" : ""}`}>
      <section className={`card stage${expanded ? " stage--expanded" : ""}`} aria-labelledby="stage-title">
        <div className="stage__toolbar">
          <div className="stage__heading">
            <h2 id="stage-title">{living ? "Mô hình nhà Living" : "Mô hình căn hộ"}</h2>
            <p className="muted small">{selectedDescription}</p>
          </div>
          <div className="stage__actions" role="toolbar" aria-label="Điều khiển góc nhìn">
            <div className="segmented" role="group" aria-label="Chọn nhà hiển thị">
              {(["legacy", "living"] as const).map((choice) => (
                <button
                  key={choice}
                  type="button"
                  className="button button--quiet"
                  aria-pressed={houseChoice === choice}
                  onClick={() => switchHouse(choice)}
                >
                  {HOUSE_LABEL[choice]}
                </button>
              ))}
            </div>
            {living && (
              <div className="segmented" role="group" aria-label="Chọn tầng">
                {FLOOR_VIEWS.map((option) => (
                  <button
                    key={option}
                    type="button"
                    className="button button--quiet"
                    aria-pressed={floorView === option}
                    onClick={() => chooseFloor(option)}
                  >
                    {FLOOR_LABEL[option]}
                  </button>
                ))}
              </div>
            )}
            {mode === "3d" && living && (
              <button
                type="button"
                className="button button--quiet"
                aria-pressed={preset === "reference"}
                onClick={() => {
                  setFloorView("ground");
                  setRoomId("lh-living");
                  setInspectRoomId(null);
                  setPreset("reference");
                  setViewToken((t) => t + 1);
                }}
              >
                Phòng khách · ngang mắt
              </button>
            )}
            {mode === "3d" && living && (
              <button
                type="button"
                className="button button--quiet stage__advanced-toggle"
                aria-expanded={advancedOpen}
                aria-controls="stage-advanced"
                onClick={() => setAdvancedOpen((open) => !open)}
              >
                {advancedOpen ? "Ẩn điều khiển nâng cao" : "Điều khiển nâng cao"}
              </button>
            )}
            <div id="stage-advanced" className={`stage__advanced${advancedOpen ? " stage__advanced--open" : ""}`}>
              {mode === "3d" && living && (
                <div className="timectl" role="group" aria-label="Giờ mô phỏng ánh sáng">
                  <span className="timectl__label">Giờ mô phỏng</span>
                  {ENVIRONMENT_PRESETS.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className="button button--quiet"
                      aria-pressed={presetForHour(simulatedHour) === item.id}
                      onClick={() => setSimulatedHour(item.hour)}
                    >
                      {item.label}
                    </button>
                  ))}
                  <input
                    type="range"
                    className="timectl__slider"
                    min={0}
                    max={23.5}
                    step={0.5}
                    value={simulatedHour}
                    aria-label="Chỉnh giờ mô phỏng"
                    aria-valuetext={formatSimulatedHour(simulatedHour)}
                    onChange={(event) => setSimulatedHour(Number(event.target.value))}
                  />
                  <span className="timectl__value">{formatSimulatedHour(simulatedHour)}</span>
                  <span className="timectl__note">Ánh sáng mô phỏng, không phải số đo thực tế</span>
                </div>
              )}
              {mode === "3d" && living && (
                <details className="inspect">
                  <summary>Kiểm tra chi tiết</summary>
                  <div className="inspect__choices">
                    <label className="inspect__room">
                      <span>Phòng</span>
                      <select value={inspectRoomId ?? ""} onChange={(event) => inspectRoom(event.target.value === "" ? null : event.target.value)}>
                        <option value="">Chọn phòng để xem ngang mắt</option>
                        {LIVING_HOME.rooms
                          .filter((room) => room.kind === "interior")
                          .map((room) => (
                            <option key={room.id} value={room.id}>
                              {room.name}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label className="inspect__room">
                      <span>Điểm đánh dấu</span>
                      <select value={markerDisplay} onChange={(event) => setMarkerDisplay(event.target.value as MarkerDisplay)}>
                        {(Object.keys(MARKER_DISPLAY_LABEL) as MarkerDisplay[]).map((mode) => (
                          <option key={mode} value={mode}>
                            {MARKER_DISPLAY_LABEL[mode]}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="inspect__room">
                      <span>Thiết bị</span>
                      <select value={focusDeviceId ?? ""} onChange={(event) => inspectDevice(event.target.value === "" ? null : event.target.value)}>
                        <option value="">Không chọn thiết bị</option>
                        {LIVING_BINDINGS.bindings.map((binding) => (
                          <option key={binding.id} value={binding.id}>
                            {binding.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="inspect__room">
                      <span>Chất lượng</span>
                      <select value={qualitySetting} onChange={(event) => chooseQuality(event.target.value)}>
                        <option value="auto">Tự động (đang dùng: {QUALITY_LABEL[quality]})</option>
                        {QUALITY_LEVELS.map((level) => (
                          <option key={level} value={level}>
                            {QUALITY_LABEL[level]}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="inspect__check">
                      <input type="checkbox" checked={inspectWindow} onChange={(event) => setInspectWindow(event.target.checked)} />
                      <span>Nhìn về cửa sổ khi xem phòng</span>
                    </label>
                    <label className="inspect__check">
                      <input type="checkbox" checked={showExterior} onChange={(event) => setShowExterior(event.target.checked)} />
                      <span>Hiện cảnh ngoài cửa sổ</span>
                    </label>
                    <label className="inspect__check">
                      <input type="checkbox" checked={cutaway} onChange={(event) => setCutaway(event.target.checked)} />
                      <span>Ẩn tường gần camera khi xem phòng</span>
                    </label>
                    {INSPECTION_PRESET_ORDER.map((id) => (
                      <button
                        key={id}
                        type="button"
                        className="button button--quiet"
                        aria-pressed={preset === id}
                        onClick={() => {
                          setFloorView(id === "overview" ? "overview" : "ground");
                          if (id !== "overview") setRoomId("lh-living");
                          setInspectRoomId(null);
                          setPreset(id);
                          setViewToken((t) => t + 1);
                        }}
                      >
                        {LIVING_CAMERA_PRESETS[id].label}
                      </button>
                    ))}
                  </div>
                </details>
              )}
            </div>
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
                {!living && (
                  <button
                    type="button"
                    className="button button--quiet"
                    aria-pressed={!showHotspots}
                    onClick={() => setShowHotspots((shown) => !shown)}
                  >
                    <CircleDot size={16} aria-hidden="true" /> {showHotspots ? "Ẩn điểm điều khiển" : "Hiện điểm điều khiển"}
                  </button>
                )}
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

        {living && !liveHome && (
          <p className="notice notice--preview" role="note">
            Nhà Living đang là bản xem trước kiến trúc. Tài khoản này chưa có quyền truy cập nhà Living trên máy chủ, nên không
            hiển thị trạng thái và không thể điều khiển thiết bị.
          </p>
        )}
        {liveHome && attentionMarkers > 0 && (
          <p className="notice" role="status">
            {attentionMarkers} thiết bị cần chú ý (chờ xác minh, lỗi, từ chối, không rõ hoặc mất kết nối). Cảnh báo này luôn hiện, kể cả khi ẩn điểm đánh dấu.
          </p>
        )}
        {liveHome && (
          <p className="notice" role="note">
            Thiết bị nhà Living là thiết bị mô phỏng do máy chủ quản lý. Điểm màu hiển thị trạng thái máy chủ đã xác nhận;
            lệnh điều khiển đi qua cùng luồng kiểm soát như nhà mẫu.
          </p>
        )}

        {/* The legacy canvas is mounted only outside Living mode. Its labels are portalled into the canvas container, so
            the whole container unmounts with the canvas. Phase 6F checked both directions in the browser: no page errors,
            and label counts match the visible house (see eval/results/performance_6f/switch-check-*). */}
        {!living && <LegacyAssetNotice />}
        {sceneAvailable && !living && (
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
        {living && mode === "3d" && sceneAvailable && (
          <div className="stage__canvas" role="region" aria-label="Mô hình 3D nhà Living. Dùng chuột hoặc hai ngón tay để xoay và phóng to.">
            <SceneBoundary onFailure={() => setSceneFailed(true)}>
              <Suspense fallback={null}>
                <LivingHouse3D
                  floorView={floorView}
                  selectedRoomId={roomId}
                  onSelectRoom={chooseLivingRoom}
                  view={view}
                  viewToken={viewToken}
                  active={active}
                  preset={preset}
                  roomPose={roomPose}
                  inspectedRoomId={inspectRoomId}
                  quality={quality}
                  cutaway={cutaway}
                  markers={visibleMarkers}
                  onSelectMarker={liveHome ? selectDevice : undefined}
                  curtainClosures={curtainClosures}
                  simulatedHour={simulatedHour}
                  lighting={lighting}
                  appliances={appliances}
                  exteriorVisible={showExterior}
                />
              </Suspense>
            </SceneBoundary>
          </div>
        )}
        {mode === "2d" && !living && (
          <div className="stage__plan">
            {!sceneAvailable && (
              <p className="muted small" role="status">
                Trình duyệt này không hiển thị được mô hình 3D, nên trang dùng sơ đồ 2D với cùng dữ liệu và thao tác.
              </p>
            )}
            <FloorPlan2D home={home} devices={devices} selectedId={selectedId} onSelect={selectDevice} onFocusRoom={focusRoom} />
          </div>
        )}
        {mode === "2d" && living && (
          <div className="stage__plan">
            {!sceneAvailable && (
              <p className="muted small" role="status">
                Trình duyệt này không hiển thị được mô hình 3D, nên trang dùng sơ đồ 2D của nhà Living.
              </p>
            )}
            <LivingPlan2D
              floorView={floorView}
              selectedRoomId={roomId}
              onSelectRoom={focusLivingRoom}
              markers={visibleMarkers}
              onSelectMarker={liveHome ? selectDevice : undefined}
            />
          </div>
        )}

        {!living && (
          <ul className="legend" aria-label="Chú thích màu">
            <li className="legend__item"><span className="legend__swatch legend__swatch--pending" /> Đang chờ xác minh</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--stale" /> Cũ hoặc chưa rõ</li>
            <li className="legend__item"><span className="legend__swatch legend__swatch--offline" /> Mất kết nối</li>
          </ul>
        )}
        {liveHome && (
          <ul className="legend" aria-label="Chú thích trạng thái thiết bị nhà Living">
            {MARKER_STATES.map((state) => (
              <li key={state} className="legend__item">
                <span className="legend__swatch" style={{ background: MARKER_COLOUR[state] }} aria-hidden="true" /> {MARKER_LABEL[state]}
              </li>
            ))}
          </ul>
        )}
      </section>

      {selected !== null && (
        <DeviceDrawer key={selected.id} device={selected} roomName={roomName(selected.room_id)} onClose={closeDrawer} />
      )}
    </div>
  );
}
