import type { ReactNode } from "react";
import { ApiError } from "../api";

const LEVEL_COLORS: Record<string, string> = {
  public: "bg-emerald-100 text-emerald-800",
  internal: "bg-sky-100 text-sky-800",
  confidential: "bg-amber-100 text-amber-800",
  restricted: "bg-rose-100 text-rose-800",
};

export function AccessBadge({ level }: { level: string }) {
  return <span className={`badge ${LEVEL_COLORS[level] ?? "bg-slate-100 text-slate-700"}`}>{level}</span>;
}

const STATUS_COLORS: Record<string, string> = {
  pending: "bg-amber-100 text-amber-800",
  executed: "bg-emerald-100 text-emerald-800",
  approved: "bg-emerald-100 text-emerald-800",
  assigned: "bg-emerald-100 text-emerald-800",
  failed: "bg-rose-100 text-rose-800",
  rejected: "bg-slate-200 text-slate-700",
  expired: "bg-slate-200 text-slate-700",
  success: "bg-emerald-100 text-emerald-800",
  failure: "bg-rose-100 text-rose-800",
  denied: "bg-rose-100 text-rose-800",
};

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${STATUS_COLORS[status] ?? "bg-slate-100 text-slate-700"}`}>{status}</span>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-4">
      <h1 className="text-xl font-semibold">{title}</h1>
      {children && <p className="mt-1 text-sm text-slate-600">{children}</p>}
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError ? `${error.message} (${error.code})` : String(error);
  return (
    <div role="alert" className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
      {msg}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-500">{children}</p>;
}

export function Loading() {
  return <p className="py-6 text-center text-sm text-slate-500">Loading…</p>;
}
