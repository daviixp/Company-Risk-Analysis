import { useEffect, useRef, type ReactNode } from "react";
import type { ApiError } from "./api";

export function Pill({ kind = "neutral", children }: { kind?: "neutral" | "live" | "synthetic" | "review" | "adverse" | "ok"; children: ReactNode }) {
  return <span className={`pill pill-${kind}`}>{children}</span>;
}

/** Accessible segmented control: a radio group with roving focus and arrow-key support. */
export function Segmented<T extends string | number>({ label, options, value, onChange, size = "md" }: {
  label: string; options: { value: T; label: ReactNode }[]; value: T; onChange: (v: T) => void; size?: "sm" | "md";
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const idx = options.findIndex((o) => o.value === value);
  const move = (d: number) => {
    const n = (idx + d + options.length) % options.length;
    onChange(options[n].value);
    refs.current[n]?.focus();
  };
  return (
    <div className={`segmented segmented-${size}`} role="radiogroup" aria-label={label}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); move(1); }
        if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      }}>
      {options.map((o, i) => (
        <button key={String(o.value)} ref={(el) => { refs.current[i] = el; }} type="button" role="radio"
          aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1}
          className={o.value === value ? "seg active" : "seg"} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Modal side sheet: focus moves in, Tab is trapped, Esc and the backdrop close it, focus returns on close. */
export function Sheet({ open, onClose, title, children, wide = false }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(null);
  useEffect(() => {
    if (!open) return;
    opener.current = document.activeElement;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    requestAnimationFrame(() => panel.current?.querySelector<HTMLElement>("[data-autofocus], button, a, [tabindex]")?.focus());
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); }
      if (e.key !== "Tab" || !panel.current) return;
      const f = [...panel.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled]), input, select, [tabindex]:not([tabindex='-1'])")];
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
      (opener.current as HTMLElement | null)?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="sheet-root">
      <div className="sheet-backdrop" onClick={onClose} aria-hidden="true" />
      <div ref={panel} className={`sheet${wide ? " sheet-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="sheet-head">
          <span className="sheet-title">{title}</span>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close" data-autofocus>
            <Icon name="close" />
          </button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </div>
  );
}

export function Skeleton({ lines = 3, height = 14 }: { lines?: number; height?: number }) {
  return (
    <div className="skeleton" aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton-line" style={{ height, width: `${92 - i * 14}%` }} />)}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div className="loading" role="status" aria-live="polite">
      <div className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry, action }: { error: ApiError; onRetry?: () => void; action?: ReactNode }) {
  const title = {
    sec_not_configured: "Live SEC data needs your contact details",
    sec_access_denied: "The SEC refused the request",
    sec_rate_limited: "The SEC is rate-limiting requests",
    network: "The local API isn't reachable",
    unsupported: "Company not supported",
  }[error.kind] ?? "Something went wrong";
  return (
    <div className="error-state" role="alert">
      <div className="error-title">{title}</div>
      <p>{error.message}</p>
      {error.kind === "sec_not_configured" && (
        <p className="muted">Add <code>SEC_USER_AGENT=Your Name your.email@example.com</code> to <code>.env</code> and restart the API.</p>
      )}
      <div className="row-gap">
        {onRetry && <button type="button" className="btn" onClick={onRetry}>Try again</button>}
        {action}
      </div>
    </div>
  );
}

export function EvidenceId({ id, onOpen }: { id: string; onOpen?: (id: string) => void }) {
  if (!onOpen) return <code className="eid">{id}</code>;
  return <button type="button" className="eid eid-btn" onClick={() => onOpen(id)} title="Show the evidence">{id}</button>;
}

const PATHS: Record<string, string> = {
  close: "M6 6l12 12M18 6L6 18",
  chevron: "M9 6l6 6-6 6",
  down: "M6 9l6 6 6-6",
  search: "M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zm5-2l4 4",
  external: "M14 5h5v5M19 5l-8 8M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4",
  download: "M12 4v11m0 0l-4-4m4 4l4-4M5 19h14",
  sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M14 4v6M8 14v6",
  flag: "M6 21V4m0 0h11l-2 4 2 4H6",
  up: "M12 19V5m0 0l-5.5 5.5M12 5l5.5 5.5",
  downArrow: "M12 5v14m0 0l-5.5-5.5M12 19l5.5-5.5",
  flat: "M5 12h14m0 0l-5.5-5.5M19 12l-5.5 5.5",
  sparkle: "M12 3l1.6 4.6L18 9l-4.4 1.4L12 15l-1.6-4.6L6 9l4.4-1.4zM18 15l.8 2.2L21 18l-2.2.8L18 21l-.8-2.2L15 18l2.2-.8z",
};

export function Icon({ name, size = 18 }: { name: keyof typeof PATHS | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="icon">
      <path d={PATHS[name] ?? ""} />
    </svg>
  );
}
