import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { OpsMetrics, TraceDetail, TraceSpan, TraceSummary } from "../types";

const WINDOWS = [
  { hours: 1, label: "Last hour" },
  { hours: 24, label: "Last 24 hours" },
  { hours: 168, label: "Last 7 days" },
];

const ms = (v: number | null | undefined) =>
  v == null ? "–" : v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`;
const num = (v: number) => v.toLocaleString();

/** Live operational data from request traces (system administrators). */
export function OperationsPage() {
  const [hours, setHours] = useState(24);
  const [selected, setSelected] = useState<string | null>(null);
  const metrics = useQuery({
    queryKey: ["ops-metrics", hours],
    queryFn: () => api<OpsMetrics>(`/api/v1/ops/metrics?hours=${hours}`),
  });
  const traces = useQuery({
    queryKey: ["ops-traces", hours],
    queryFn: () => api<TraceSummary[]>(`/api/v1/ops/traces?limit=50&hours=${hours}`),
  });
  const m = metrics.data;
  const tokens = m ? m.llm.reduce((a, l) => a + l.input_tokens + l.output_tokens, 0) : 0;
  return (
    <div className="space-y-4">
      <PageHeader title="Operations">
        Measured from this API's own request traces: timings, LLM calls and token counts. Traces never contain
        questions, answers or document text.
      </PageHeader>
      <div className="flex items-center gap-2">
        <select aria-label="Window" className="input w-48" value={hours} onChange={(e) => setHours(Number(e.target.value))}>
          {WINDOWS.map((w) => (
            <option key={w.hours} value={w.hours}>
              {w.label}
            </option>
          ))}
        </select>
        <button
          className="btn-secondary"
          onClick={() => {
            void metrics.refetch();
            void traces.refetch();
          }}
        >
          Refresh
        </button>
      </div>
      {metrics.isLoading && <Loading />}
      <ErrorNote error={metrics.error} />
      {m && m.requests === 0 && <Empty>No traced requests in this window yet.</Empty>}
      {m && m.requests > 0 && (
        <>
          <div className="grid gap-4 sm:grid-cols-4" data-testid="ops-kpis">
            <Kpi label="Requests" value={num(m.requests)} />
            <Kpi label="Server errors (5xx)" value={`${m.errors_5xx} (${((m.error_rate_5xx ?? 0) * 100).toFixed(1)}%)`} />
            <Kpi label="LLM calls" value={num(m.llm.reduce((a, l) => a + l.calls, 0))} />
            <Kpi label="LLM tokens (in + out)" value={num(tokens)} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="card">
              <h2 className="mb-2 font-medium">Time per stage</h2>
              <div className="h-64" data-testid="stage-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={m.stages.slice(0, 8)} layout="vertical" margin={{ left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" unit=" ms" />
                    <YAxis type="category" dataKey="stage" width={170} tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v) => ms(Number(v))} />
                    <Legend />
                    <Bar dataKey="p50_ms" name="p50" fill="#6366f1" />
                    <Bar dataKey="p95_ms" name="p95" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
            <section className="card">
              <h2 className="mb-2 font-medium">LLM usage by model</h2>
              {m.llm.length === 0 ? (
                <Empty>No LLM calls in this window.</Empty>
              ) : (
                <Table
                  head={["Model", "Calls", "Tokens in / out", "Avg in / out", "p50 / p95"]}
                  rows={m.llm.map((l) => [
                    <span key="m" className="text-xs">
                      {l.provider} · {l.model}
                      {l.errors > 0 && <span className="ml-1 text-red-700">({l.errors} failed)</span>}
                    </span>,
                    l.calls,
                    `${num(l.input_tokens)} / ${num(l.output_tokens)}`,
                    l.avg_input_tokens == null ? "not reported" : `${l.avg_input_tokens} / ${l.avg_output_tokens}`,
                    `${ms(l.latency.p50_ms)} / ${ms(l.latency.p95_ms)}`,
                  ])}
                />
              )}
              <h3 className="mb-1 mt-4 text-sm font-medium">Outcomes</h3>
              <ul className="space-y-1 text-sm" data-testid="ops-outcomes">
                {Object.entries(m.outcomes).map(([route, c]) => (
                  <li key={route}>
                    <span className="font-medium">{route}</span>:{" "}
                    {Object.entries(c)
                      .map(([k, v]) => `${k} ${v}`)
                      .join(", ")}
                  </li>
                ))}
                {Object.keys(m.outcomes).length === 0 && <li className="text-slate-500">None recorded.</li>}
              </ul>
            </section>
          </div>
          <section className="card">
            <h2 className="mb-2 font-medium">Endpoints</h2>
            <Table
              head={["Endpoint", "Requests", "p50", "p95", "Max", "4xx", "5xx"]}
              rows={m.endpoints.map((e) => [
                <code key="e" className="text-xs">
                  {e.endpoint}
                </code>,
                e.count,
                ms(e.p50_ms),
                ms(e.p95_ms),
                ms(e.max_ms),
                e.client_errors_4xx,
                e.errors_5xx,
              ])}
            />
          </section>
        </>
      )}
      <section className="card">
        <h2 className="mb-2 font-medium">Recent requests</h2>
        <ErrorNote error={traces.error} />
        {traces.data?.length === 0 && <Empty>No traces.</Empty>}
        {!!traces.data?.length && (
          <Table
            head={["Time", "Request", "Status", "User", "Route / outcome", "LLM", "Total"]}
            rows={traces.data.map((t) => [
              <button key="t" className="text-left text-xs text-indigo-700 underline" onClick={() => setSelected(t.id)}>
                {new Date(t.ts).toLocaleTimeString()}
              </button>,
              <code key="e" className="text-xs">
                {t.method} {t.endpoint}
              </code>,
              <span key="s" className={t.status_code >= 500 ? "text-red-700" : t.status_code >= 400 ? "text-amber-700" : ""}>
                {t.status_code}
                {t.error_code ? ` ${t.error_code}` : ""}
              </span>,
              <span key="u" className="text-xs">
                {t.employee_id ?? "–"} {t.role && <span className="text-slate-400">{t.role}</span>}
              </span>,
              <span key="r" className="text-xs">
                {[t.route, t.outcome].filter(Boolean).join(" · ") || "–"}
              </span>,
              <span key="l" className="text-xs">
                {t.llm_calls ? `${t.llm_calls} call(s), ${t.input_tokens}/${t.output_tokens} tok` : "–"}
              </span>,
              ms(t.total_ms),
            ])}
          />
        )}
      </section>
      {selected && <TraceView id={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}

function TraceView({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ["ops-trace", id], queryFn: () => api<TraceDetail>(`/api/v1/ops/traces/${id}`) });
  return (
    <section className="card" data-testid="trace-view">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="font-medium">
          Trace <code className="text-xs">{id}</code>
        </h2>
        <button className="btn-secondary" onClick={onClose}>
          Close
        </button>
      </div>
      {q.isLoading && <Loading />}
      <ErrorNote error={q.error} />
      {q.data && <Waterfall total={q.data.total_ms} spans={q.data.spans} />}
    </section>
  );
}

function depthOf(span: TraceSpan, byId: Map<string, TraceSpan>): number {
  let d = 0;
  let p = span.parent_id;
  while (p && byId.has(p) && d < 10) {
    d += 1;
    p = byId.get(p)!.parent_id;
  }
  return d;
}

/** Spans on a shared time axis: where the request's time went. */
function Waterfall({ total, spans }: { total: number; spans: TraceSpan[] }) {
  if (spans.length === 0) return <Empty>No spans recorded for this request (no retrieval, LLM or tool work).</Empty>;
  const byId = new Map(spans.map((s) => [s.id, s]));
  const scale = Math.max(total, ...spans.map((s) => s.start_ms + s.duration_ms)) || 1;
  return (
    <div className="space-y-1">
      {spans.map((s) => {
        const left = (s.start_ms / scale) * 100;
        const width = Math.max((s.duration_ms / scale) * 100, 0.5);
        const attrs = Object.entries(s.attrs)
          .filter(([, v]) => v !== null && typeof v !== "object")
          .map(([k, v]) => `${k}=${String(v)}`)
          .join("  ");
        return (
          <div key={s.id} className="grid grid-cols-[220px_1fr_80px] items-center gap-2 text-xs" title={attrs}>
            <div className="truncate" style={{ paddingLeft: depthOf(s, byId) * 12 }}>
              {s.name}
            </div>
            <div className="relative h-4 rounded bg-slate-100">
              <div
                className={`absolute h-4 rounded ${s.status === "error" ? "bg-red-400" : s.name === "llm.generate" ? "bg-amber-400" : "bg-indigo-400"}`}
                style={{ left: `${left}%`, width: `${width}%` }}
              />
            </div>
            <div className="text-right">{ms(s.duration_ms)}</div>
          </div>
        );
      })}
      <p className="pt-1 text-xs text-slate-500">Total {ms(total)}. Hover a row for its attributes (counts and timings only).</p>
    </div>
  );
}

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="card">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-xl font-semibold">{value}</div>
    </div>
  );
}

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr>
            {head.map((h) => (
              <th key={h} className="th">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j} className="td">
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
