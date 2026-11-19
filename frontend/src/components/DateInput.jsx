import { useEffect, useRef, useState } from "react";

export const isFullDate = (x) => /^\d{4}-\d{2}-\d{2}$/.test(x || "") && Number(x.slice(0, 4)) >= 2000;
export const RANGE_ERROR = "Start date must be before end date";

/**
 * Date input that keeps keystrokes local and only commits a complete date (4-digit year ≥ 2000),
 * or on blur/Enter. Partial years like "0002" while typing never reach the URL.
 */
export function DateInput({ value, onCommit, className = "fp-input h-9 w-[150px]", ...rest }) {
  const [v, setV] = useState(value || "");
  const timer = useRef(null);
  useEffect(() => setV(value || ""), [value]);
  useEffect(() => () => clearTimeout(timer.current), []);
  const settle = (el) => {
    clearTimeout(timer.current);
    if (v === (value || "")) return;
    if (isFullDate(v)) return onCommit(v);
    if (v === "" && !el.validity?.badInput) return onCommit("");
    setV(value || ""); // incomplete or invalid: revert to the last applied date
  };
  return (
    <input
      type="date"
      min="2000-01-01"
      className={className}
      value={v}
      onChange={(e) => {
        const x = e.target.value;
        setV(x);
        clearTimeout(timer.current);
        // Short pause so a date that is momentarily "complete" mid-typing (e.g. day 02 → 20) isn't applied early.
        if (isFullDate(x) && x !== value) timer.current = setTimeout(() => onCommit(x), 600);
      }}
      onBlur={(e) => settle(e.target)}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          settle(e.target);
        }
      }}
      {...rest}
    />
  );
}

/** From/To pair: rejects from > to with the exact message and doesn't apply it. */
export function DateRangeInputs({ from, to, onChange, idPrefix, fromTestId, toTestId, labels = false }) {
  const [error, setError] = useState(null);
  const commit = (key) => (x) => {
    const next = { from, to, [key]: x };
    if (next.from && next.to && next.from > next.to) return setError(RANGE_ERROR);
    setError(null);
    onChange({ [key]: x });
  };
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-1.5">
        <label htmlFor={`${idPrefix}-from`} className={labels ? "text-xs font-semibold text-muted-foreground" : "sr-only"}>From</label>
        <DateInput id={`${idPrefix}-from`} value={from} onCommit={commit("from")} data-testid={fromTestId} aria-invalid={!!error} />
        {labels ? null : <span className="text-muted-foreground">–</span>}
        <label htmlFor={`${idPrefix}-to`} className={labels ? "text-xs font-semibold text-muted-foreground" : "sr-only"}>To</label>
        <DateInput id={`${idPrefix}-to`} value={to} onCommit={commit("to")} data-testid={toTestId} aria-invalid={!!error} />
      </div>
      {error ? <p role="alert" className="text-xs font-medium text-[var(--c-error)]" data-testid={`${idPrefix}-range-error`}>{error}</p> : null}
    </div>
  );
}
