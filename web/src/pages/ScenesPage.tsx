import { useMemo, useState } from "react";
import type { CapabilityKind, CommandValue, DeviceView, Scene, SceneRun, SceneStep } from "../api/types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useHome } from "../home/HomeProvider";
import { CAPABILITY_LABEL, commandText } from "../home/labels";
import {
  MAX_SCENE_STEPS,
  RUN_STATUS_LABEL,
  STEP_STATUS_LABEL,
  addStep,
  defaultValueFor,
  draftProblem,
  moveStep,
  removeStep,
  replaceStep,
  runSummary,
  scriptableCapabilities,
  stepReasonText,
  stepsOf,
  valueEditorFor,
  valueProblem,
} from "../home/sceneDraft";
import { useScenes } from "../home/useScenes";

interface Draft {
  id: string | null;
  name: string;
  steps: SceneStep[];
}

const EMPTY_DRAFT: Draft = { id: null, name: "", steps: [] };

export function ScenesPage() {
  const { home, role, devices, csrfToken } = useHome();
  const scenes = useScenes(home.id, role, csrfToken);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Scene | null>(null);
  const canEdit = role === "owner";
  const canRun = role !== "guest";

  const selected = scenes.scenes.find((scene) => scene.id === selectedId) ?? null;
  const runsOfSelected = useMemo(
    () => (selected ? scenes.runs.filter((run) => run.scene_id === selected.id) : []),
    [scenes.runs, selected],
  );
  const shownRun =
    scenes.activeRun && selected && scenes.activeRun.scene_id === selected.id
      ? scenes.activeRun
      : (runsOfSelected[0] ?? null);

  const openNew = () => {
    setSelectedId(null);
    setDraft({ ...EMPTY_DRAFT, steps: [] });
  };
  const openEdit = (scene: Scene) => {
    setSelectedId(scene.id);
    setDraft({ id: scene.id, name: scene.name, steps: stepsOf(scene) });
  };

  return (
    <div className="page scenes-page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Cảnh</h1>
          <p className="page-sub">Chuỗi lệnh chạy lần lượt. Dừng ngay khi một bước chưa được xác minh.</p>
        </div>
        {canEdit && (
          <button type="button" className="button button--primary" onClick={openNew}>
            Tạo cảnh
          </button>
        )}
      </header>

      {role === "guest" && <p className="page-note">Khách chỉ xem cảnh. Chạy cảnh cần quyền thành viên.</p>}
      {scenes.message !== null && (
        <p className="page-note" role="alert">
          {scenes.message}
        </p>
      )}

      <div className="scenes-layout">
        <section className="scenes-list" aria-label="Danh sách cảnh">
          {scenes.status === "loading" && <p className="page-note">Đang tải cảnh…</p>}
          {scenes.status === "error" && (
            <p className="page-note" role="alert">
              Không tải được cảnh. <button type="button" className="link-button" onClick={scenes.reload}>Thử lại</button>
            </p>
          )}
          {/* L-08: the header's "Tạo cảnh" button is the one create control; the empty note only states the situation. */}
          {scenes.status === "ready" && scenes.scenes.length === 0 && <p className="page-note">Chưa có cảnh nào.</p>}
          <ul className="scene-cards">
            {scenes.scenes.map((scene) => (
              <li key={scene.id} className={scene.id === selectedId ? "scene-row scene-row--active" : "scene-row"}>
                <button
                  type="button"
                  className="scene-card"
                  aria-pressed={scene.id === selectedId}
                  onClick={() => {
                    setSelectedId(scene.id);
                    setDraft(null);
                  }}
                >
                  <span className="scene-card__name">{scene.name}</span>
                  <span className="scene-card__meta">{scene.steps.length} bước</span>
                </button>
                <div className="scene-card__actions">
                  {canRun && (
                    <button
                      type="button"
                      className="button"
                      disabled={scenes.activeRun?.status === "running"}
                      onClick={() => {
                        // Select the scene too, so its progress is shown where the person is looking.
                        setSelectedId(scene.id);
                        setDraft(null);
                        void scenes.run(scene.id);
                      }}
                    >
                      Chạy
                    </button>
                  )}
                  {canEdit && (
                    <>
                      <button type="button" className="button button--quiet" onClick={() => openEdit(scene)}>
                        Sửa
                      </button>
                      <button type="button" className="button button--quiet" onClick={() => setPendingDelete(scene)}>
                        Xóa
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="scenes-detail" aria-label="Chi tiết cảnh">
          {draft !== null && canEdit ? (
            <SceneEditor
              key={draft.id ?? "new"}
              initial={draft}
              devices={devices}
              onCancel={() => setDraft(null)}
              onSave={async (next) => {
                const ok = await scenes.save(next);
                if (ok) setDraft(null);
                return ok;
              }}
            />
          ) : selected ? (
            <SceneDetail scene={selected} run={shownRun} history={runsOfSelected.slice(0, 5)} devices={devices} />
          ) : scenes.scenes.length > 0 ? (
            <p className="page-note">Chọn một cảnh để xem các bước và kết quả chạy.</p>
          ) : null}
        </section>
      </div>

      {pendingDelete && (
        <ConfirmDialog
          title="Xóa cảnh?"
          body={`Cảnh “${pendingDelete.name}” sẽ bị xóa. Lịch sử các lần đã chạy vẫn được giữ.`}
          confirmLabel="Xóa cảnh"
          onCancel={() => setPendingDelete(null)}
          onConfirm={() => {
            const target = pendingDelete;
            setPendingDelete(null);
            if (selectedId === target.id) setSelectedId(null);
            void scenes.remove(target.id);
          }}
        />
      )}
    </div>
  );
}

function SceneDetail({
  scene,
  run,
  history,
  devices,
}: {
  scene: Scene;
  run: SceneRun | null;
  history: SceneRun[];
  devices: DeviceView[];
}) {
  return (
    <article className="scene-detail">
      <h2 className="scene-detail__title">{scene.name}</h2>
      <ol className="scene-steps">
        {scene.steps.map((step, index) => (
          <li key={index} className="scene-step">
            <span className="scene-step__index">{index + 1}</span>
            <span className="scene-step__device">{deviceName(devices, step.device_id)}</span>
            <span className="scene-step__action">
              {commandText(step.capability, step.value, ": ")}
            </span>
          </li>
        ))}
      </ol>
      {run && <RunProgress run={run} />}
      {history.length > 1 && (
        <div className="scene-history">
          <h3 className="scene-history__title">Lần chạy gần đây</h3>
          <ul>
            {history.map((item) => (
              <li key={item.id}>
                <span>{new Date(item.started_at).toLocaleString("vi-VN")}</span>
                <span>{RUN_STATUS_LABEL[item.status]}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

function RunProgress({ run }: { run: SceneRun }) {
  return (
    <section className={`run run--${run.status}`} aria-live="polite" aria-label="Kết quả chạy cảnh">
      <header className="run__head">
        <strong>{RUN_STATUS_LABEL[run.status]}</strong>
        <span>{runSummary(run)}</span>
      </header>
      <ol className="run__steps">
        {run.steps.map((step) => (
          <li key={step.position} className={`run__step run__step--${step.status}`}>
            <span className="run__index">{step.position}</span>
            <span className="run__device">{step.device_name}</span>
            <span className="run__state">{STEP_STATUS_LABEL[step.status]}</span>
            {stepReasonText(step.reason) && <span className="run__reason">{stepReasonText(step.reason)}</span>}
          </li>
        ))}
      </ol>
    </section>
  );
}

function SceneEditor({
  initial,
  devices,
  onSave,
  onCancel,
}: {
  initial: Draft;
  devices: DeviceView[];
  onSave: (draft: Draft) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial.name);
  const [steps, setSteps] = useState<SceneStep[]>(initial.steps);
  const [saving, setSaving] = useState(false);
  const problem = draftProblem(name, steps);
  const commandable = devices.filter((device) => scriptableCapabilities(device).length > 0);

  const save = async () => {
    if (problem !== null) return;
    setSaving(true);
    await onSave({ id: initial.id, name, steps });
    setSaving(false);
  };

  return (
    <form
      className="scene-editor"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <h2 className="scene-detail__title">{initial.id ? "Sửa cảnh" : "Cảnh mới"}</h2>
      <label className="field">
        <span className="field__label">Tên cảnh</span>
        <input
          className="scene-field"
          value={name}
          maxLength={60}
          onChange={(event) => setName(event.target.value)}
          placeholder="Ví dụ: Đi ngủ"
        />
      </label>

      <ol className="scene-steps scene-steps--editable">
        {steps.map((step, index) => (
          <StepRow
            key={index}
            index={index}
            step={step}
            devices={commandable}
            last={index === steps.length - 1}
            onChange={(next) => setSteps((current) => replaceStep(current, index, next))}
            onMove={(direction) => setSteps((current) => moveStep(current, index, direction))}
            onRemove={() => setSteps((current) => removeStep(current, index))}
          />
        ))}
      </ol>

      <button
        type="button"
        className="button button--quiet"
        disabled={steps.length >= MAX_SCENE_STEPS || commandable.length === 0}
        onClick={() => {
          const first = commandable[0];
          if (!first) return;
          const capability = scriptableCapabilities(first)[0] ?? "on_off";
          setSteps((current) =>
            addStep(current, { device_id: first.id, capability, value: defaultValueFor(capability) }),
          );
        }}
      >
        + Thêm bước
      </button>

      {problem !== null && steps.length > 0 && <p className="page-note">{problem}</p>}

      <div className="scene-editor__actions">
        <button type="button" className="button" onClick={onCancel}>
          Hủy
        </button>
        <button type="submit" className="button button--primary" disabled={problem !== null || saving}>
          {saving ? "Đang lưu…" : "Lưu cảnh"}
        </button>
      </div>
    </form>
  );
}

function StepRow({
  index,
  step,
  devices,
  last,
  onChange,
  onMove,
  onRemove,
}: {
  index: number;
  step: SceneStep;
  devices: DeviceView[];
  last: boolean;
  onChange: (step: SceneStep) => void;
  onMove: (direction: -1 | 1) => void;
  onRemove: () => void;
}) {
  const device = devices.find((candidate) => candidate.id === step.device_id) ?? devices[0];
  const capabilities = device ? scriptableCapabilities(device) : [];
  const editor = valueEditorFor(step.capability);
  const problem = valueProblem(step.capability, step.value);
  const label = `Bước ${index + 1}`;

  const pickDevice = (deviceId: string) => {
    const next = devices.find((candidate) => candidate.id === deviceId);
    const kind: CapabilityKind = next ? (scriptableCapabilities(next)[0] ?? "on_off") : "on_off";
    onChange({ device_id: deviceId, capability: kind, value: defaultValueFor(kind) });
  };
  const pickCapability = (kind: CapabilityKind) => onChange({ device_id: step.device_id, capability: kind, value: defaultValueFor(kind) });
  const pickValue = (value: CommandValue) => onChange({ ...step, value });

  return (
    <li className="scene-step scene-step--row">
      <span className="scene-step__index">{index + 1}</span>
      <select className="scene-field" aria-label={`${label}: thiết bị`} value={step.device_id} onChange={(event) => pickDevice(event.target.value)}>
        {devices.map((candidate) => (
          <option key={candidate.id} value={candidate.id}>
            {candidate.name}
          </option>
        ))}
      </select>
      <select className="scene-field" aria-label={`${label}: khả năng`} value={step.capability} onChange={(event) => pickCapability(event.target.value as CapabilityKind)}>
        {capabilities.map((kind) => (
          <option key={kind} value={kind}>
            {CAPABILITY_LABEL[kind]}
          </option>
        ))}
      </select>
      {editor.kind === "toggle" && (
        <select className="scene-field" aria-label={`${label}: giá trị`} value={String(step.value)} onChange={(event) => pickValue(event.target.value === "true")}>
          <option value="true">Bật</option>
          <option value="false">Tắt</option>
        </select>
      )}
      {editor.kind === "number" && (
        <span className="scene-step__number">
          <input
            className="scene-field"
            type="number"
            aria-label={`${label}: giá trị`}
            min={editor.min}
            max={editor.max}
            step={editor.step}
            value={typeof step.value === "number" ? step.value : ""}
            onChange={(event) => pickValue(Number(event.target.value))}
          />
          <span>{editor.unit}</span>
        </span>
      )}
      {editor.kind === "choice" && (
        <select className="scene-field" aria-label={`${label}: giá trị`} value={String(step.value)} onChange={(event) => pickValue(event.target.value)}>
          {editor.options.map((option) => (
            <option key={option} value={option}>
              {option === "locked" ? "Khóa" : option === "unlocked" ? "Mở khóa" : option}
            </option>
          ))}
        </select>
      )}
      <span className="scene-step__tools">
        <button type="button" className="button button--quiet" aria-label={`${label}: lên`} disabled={index === 0} onClick={() => onMove(-1)}>
          ↑
        </button>
        <button type="button" className="button button--quiet" aria-label={`${label}: xuống`} disabled={last} onClick={() => onMove(1)}>
          ↓
        </button>
        <button type="button" className="button button--quiet" aria-label={`${label}: xóa`} onClick={onRemove}>
          ×
        </button>
      </span>
      {problem !== null && <span className="scene-step__problem">{problem}</span>}
      {step.capability === "lock" && step.value === "unlocked" && (
        <span className="scene-step__problem">Mở khóa cần người xác nhận; cảnh sẽ dừng ở bước này.</span>
      )}
    </li>
  );
}

function deviceName(devices: DeviceView[], deviceId: string): string {
  return devices.find((device) => device.id === deviceId)?.name ?? deviceId;
}
