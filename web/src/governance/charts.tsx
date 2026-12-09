// Small, dependency-free charts. Every bar also has its value as text, so colour is never the only signal.
import { dayLabel, formatCount, NO_DATA } from "./format";

export interface BarRow {
  label: string;
  value: number;
  note?: string;
}

export function BarList({ rows, ariaLabel }: { rows: BarRow[]; ariaLabel: string }) {
  if (rows.length === 0) return <p className="muted small">{NO_DATA}</p>;
  const max = Math.max(...rows.map((row) => row.value), 1);
  return (
    <ul className="bar-list" aria-label={ariaLabel}>
      {rows.map((row) => (
        <li key={row.label} className="bar-row">
          <div className="bar-row__head">
            <span>{row.label}</span>
            <span className="bar-row__value">
              {formatCount(row.value)}
              {row.note ? <span className="muted small"> · {row.note}</span> : null}
            </span>
          </div>
          <div className="bar-track" aria-hidden="true">
            <div className="bar-fill" style={{ width: `${(row.value / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Every calendar day from the first to the last day with a request, so a quiet day shows as a gap. */
export function fillDays(points: { day: string; count: number }[]): { day: string; count: number }[] {
  const first = points[0];
  const last = points[points.length - 1];
  if (first === undefined || last === undefined) return [];
  const counts = new Map(points.map((point) => [point.day, point.count]));
  const filled: { day: string; count: number }[] = [];
  const cursor = new Date(`${first.day}T00:00:00Z`);
  const end = new Date(`${last.day}T00:00:00Z`);
  while (cursor <= end) {
    const day = cursor.toISOString().slice(0, 10);
    filled.push({ day, count: counts.get(day) ?? 0 });
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return filled;
}

export function DailyBars({ points }: { points: { day: string; count: number }[] }) {
  const days = fillDays(points);
  if (days.length === 0) return <p className="muted small">Chưa có yêu cầu AI trong khoảng này.</p>;
  const max = Math.max(...days.map((point) => point.count), 1);
  const first = days[0];
  const last = days[days.length - 1];
  return (
    <figure className="daily-chart">
      <ol className="daily-bars" aria-label="Số yêu cầu AI theo ngày">
        {days.map((point) => (
          <li
            key={point.day}
            className="daily-bars__bar"
            style={{ height: point.count === 0 ? "2px" : `${Math.max((point.count / max) * 100, 4)}%` }}
            title={`${dayLabel(point.day)}: ${point.count} yêu cầu`}
          >
            <span className="visually-hidden">
              {dayLabel(point.day)}: {point.count} yêu cầu
            </span>
          </li>
        ))}
      </ol>
      <figcaption className="daily-chart__axis small muted">
        <span>{first ? dayLabel(first.day) : ""}</span>
        <span>{last ? dayLabel(last.day) : ""}</span>
      </figcaption>
    </figure>
  );
}

/** Impact (rows, high at top) by residual level (columns): the same scale as the report's heatmap. */
export function ResidualGrid({
  risks,
}: {
  risks: { id: string; impact: string; residual: string }[];
}) {
  const impactRows = ["Cao", "TB", "Thấp"];
  const residualColumns = ["Thấp", "TB", "Cao"];
  return (
    <div className="risk-grid" role="table" aria-label="Rủi ro theo tác động và mức còn lại">
      <div className="risk-grid__row risk-grid__row--head" role="row">
        <span role="columnheader" className="risk-grid__corner">Tác động \ còn lại</span>
        {residualColumns.map((column) => (
          <span role="columnheader" key={column} className="risk-grid__head">{column}</span>
        ))}
      </div>
      {impactRows.map((impact) => (
        <div className="risk-grid__row" role="row" key={impact}>
          <span role="rowheader" className="risk-grid__head">{impact}</span>
          {residualColumns.map((residual) => {
            const ids = risks
              .filter((risk) => risk.impact === impact && risk.residual === residual)
              .map((risk) => risk.id);
            return (
              <span
                role="cell"
                key={residual}
                className={`risk-grid__cell risk-grid__cell--${levelClass(impact, residual)}`}
              >
                {ids.length > 0 ? ids.join(", ") : "—"}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}

function levelClass(impact: string, residual: string): "high" | "medium" | "low" {
  const score = scoreOf(impact) * scoreOf(residual);
  if (score >= 6) return "high";
  if (score >= 2) return "medium";
  return "low";
}

function scoreOf(level: string): number {
  if (level === "Cao") return 3;
  if (level === "TB") return 2;
  return 1;
}
