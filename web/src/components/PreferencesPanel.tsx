import { useState } from "react";
import type { PreferenceItem, Role } from "../api/types";
import { isSteppedValue, preferenceStatusLabel } from "../home/preferences";
import { usePreferences } from "../home/usePreferences";

interface Props {
  homeId: string;
  role: Role;
  csrfToken: string;
}

/** Sở thích của tôi: the person's own explicit preferences in this home (ADR 0017). Saving needs an
 *  explicit confirmation tick. A preference never switches a device on or unlocks anything; it only
 *  fills a missing temperature in a suggested plan, which still needs the usual confirmation. */
export function PreferencesPanel({ homeId, role, csrfToken }: Props) {
  const prefs = usePreferences(homeId, role, csrfToken);

  if (prefs.status === "unavailable") {
    return <p className="preferences__note">Sở thích cá nhân dành cho thành viên của hộ.</p>;
  }

  return (
    <section className="preferences" aria-labelledby="preferences-title">
      <h2 id="preferences-title" className="preferences__title">Sở thích của tôi</h2>
      <p className="preferences__note">
        Chỉ bạn thấy. Dùng khi yêu cầu thiếu nhiệt độ. Sở thích không bật thiết bị, không mở khóa và
        không thay thế bước xác nhận.
      </p>

      {prefs.status === "loading" ? <p role="status">Đang tải…</p> : null}
      {prefs.status === "error" ? <p role="alert">{prefs.message}</p> : null}

      {prefs.status === "ready" ? (
        <>
          <div className="preferences__saving">
            {prefs.savingPaused ? (
              <>
                <p>Bạn đã tắt lưu sở thích mới. Sở thích cũ đã tắt; bật lại từng mục nếu cần.</p>
                <button type="button" className="button" onClick={() => void prefs.setPaused(false)}>
                  Bật lại lưu sở thích
                </button>
              </>
            ) : (
              <button type="button" className="button" onClick={() => void prefs.setPaused(true)}>
                Tắt lưu sở thích mới
              </button>
            )}
          </div>
          <ul className="preferences__list">
            {prefs.items.map((item) => (
              <PreferenceRow
                key={item.key}
                item={item}
                paused={prefs.savingPaused}
                onSave={prefs.save}
                onToggle={prefs.setEnabled}
                onRemove={prefs.remove}
              />
            ))}
          </ul>
          <p role="status" className="preferences__message">{prefs.message ?? ""}</p>
        </>
      ) : null}
    </section>
  );
}

interface RowProps {
  item: PreferenceItem;
  paused: boolean;
  onSave: (key: string, value: number) => Promise<boolean>;
  onToggle: (key: string, enabled: boolean) => Promise<boolean>;
  onRemove: (key: string) => Promise<boolean>;
}

function PreferenceRow({ item, paused, onSave, onToggle, onRemove }: RowProps) {
  const [editing, setEditing] = useState(item.status === "unset");
  const [draft, setDraft] = useState(String(item.value ?? item.minimum));
  const [confirmed, setConfirmed] = useState(false);
  const number = Number(draft);
  const valid = draft.trim() !== "" && isSteppedValue(number, item);

  return (
    <li className="preferences__item">
      <div className="preferences__head">
        <span>{item.label}</span>
        <span className="preferences__status">
          {preferenceStatusLabel(item.status)}
          {item.value !== null && item.status !== "unset" ? ` · ${item.value} ${item.unit}` : ""}
        </span>
      </div>
      {editing ? (
        <form
          className="preferences__form"
          onSubmit={async (event) => {
            event.preventDefault();
            if (!valid || !confirmed) return;
            if (await onSave(item.key, number)) {
              setEditing(false);
              setConfirmed(false);
            }
          }}
        >
          <label>
            Giá trị ({item.unit})
            <input
              type="number"
              min={item.minimum}
              max={item.maximum}
              step={item.step}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
            />
          </label>
          <label className="preferences__confirm">
            <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
            Tôi xác nhận lưu giá trị này, chỉ cho tôi, để dùng khi yêu cầu thiếu nhiệt độ.
          </label>
          <button type="submit" className="button" disabled={!valid || !confirmed || paused}>
            Lưu
          </button>
        </form>
      ) : (
        <div className="preferences__actions">
          {item.status !== "expired" ? (
            <button type="button" className="button" disabled={paused && item.status !== "active"} onClick={() => setEditing(true)}>
              Sửa
            </button>
          ) : null}
          {item.status === "active" ? (
            <button type="button" className="button" onClick={() => void onToggle(item.key, false)}>
              Tắt
            </button>
          ) : null}
          {item.status === "disabled" ? (
            <button type="button" className="button" disabled={paused} onClick={() => void onToggle(item.key, true)}>
              Bật lại
            </button>
          ) : null}
          {item.status !== "unset" ? (
            <button type="button" className="button" onClick={() => void onRemove(item.key)}>
              Xóa
            </button>
          ) : null}
        </div>
      )}
    </li>
  );
}
