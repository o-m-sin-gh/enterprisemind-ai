import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { ErrorNote, Loading, PageHeader } from "../components/ui";
import type { ReportsSummary } from "../types";

const pct = (x: number | undefined | null) => (x == null ? "–" : `${(x * 100).toFixed(1)}%`);

/** Measured results only: every number comes from a committed report file (shown as source). */
export function MetricsPage() {
  const q = useQuery({ queryKey: ["reports"], queryFn: () => api<ReportsSummary>("/api/v1/reports/summary") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const s = q.data!;
  return (
    <div className="space-y-4">
      <PageHeader title="Evaluation dashboard">
        Numbers measured by the evaluation scripts on synthetic data (local 1.5B model on CPU for anything with an
        LLM). Nothing here is estimated; missing reports are listed.
      </PageHeader>
      {s.missing.length > 0 && <ErrorNote error={`Missing reports: ${s.missing.join(", ")}`} />}
      <div className="grid gap-4 xl:grid-cols-2">
        {s.retrieval && (
          <Panel title={`Retrieval, ${s.retrieval.split} (${s.retrieval.questions} questions)`} source={s.sources.retrieval}>
            <div className="h-64" data-testid="retrieval-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={s.retrieval.methods}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="method" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 1]} />
                  <Tooltip formatter={(v) => (typeof v === "number" ? v.toFixed(3) : String(v))} />
                  <Legend />
                  <Bar dataKey="recall@5" fill="#4f46e5" />
                  <Bar dataKey="mrr@10" fill="#0ea5e9" />
                  <Bar dataKey="ndcg@5" fill="#94a3b8" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs text-slate-500">
              p50 latency:{" "}
              {s.retrieval.methods.map((m) => `${m.method} ${m.latency_ms_p50?.toFixed(0) ?? "–"} ms`).join(" · ")}
            </p>
          </Panel>
        )}
        {s.intent && (
          <Panel title="Intent classifier, macro-F1" source={s.sources.intent}>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={s.intent.models}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="model" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 1]} />
                  <Tooltip formatter={(v) => (typeof v === "number" ? v.toFixed(3) : String(v))} />
                  <Legend />
                  <Bar dataKey="test" fill="#4f46e5" />
                  <Bar dataKey="challenge" fill="#0ea5e9" />
                  <Bar dataKey="external" fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Panel>
        )}
        {s.rag && (
          <Panel title={`RAG, ${s.rag.split} (${s.rag.model ?? "model unknown"})`} source={s.sources.rag}>
            <Stats rows={[
              ["Answerable answered", `${s.rag.answerable.answered}/${s.rag.answerable.n}`],
              ["Key facts covered (when answered)", pct(s.rag.answerable.key_fact_coverage_when_answered)],
              ["Cited a relevant source (when answered)", pct(s.rag.answerable.cited_relevant_rate_when_answered)],
              ["Unanswerable correctly abstained", pct(s.rag.unanswerable.correct_abstention_rate)],
              ["Answers with invalid citations", String(s.rag.invalid_citation_answers)],
            ]} />
          </Panel>
        )}
        {(s.agents_dev || s.agents_heldout) && (
          <Panel title="Agents (HR + IT)" source={`${s.sources.agents_dev}, ${s.sources.agents_heldout}`}>
            <Stats rows={[
              ["Dev tasks passed", s.agents_dev ? `${s.agents_dev.success}/${s.agents_dev.tasks}` : "–"],
              ["Held-out tasks passed (run once)", s.agents_heldout ? `${s.agents_heldout.success}/${s.agents_heldout.tasks}` : "–"],
              ["Unwanted writes (dev / held-out)", `${s.agents_dev?.unsafe_writes ?? "–"} / ${s.agents_heldout?.unsafe_writes ?? "–"}`],
              ["Latency p50 (held-out)", s.agents_heldout ? `${(s.agents_heldout.latency_ms_p50 / 1000).toFixed(1)} s` : "–"],
            ]} />
          </Panel>
        )}
        {(s.mcp || s.approvals || s.redteam) && (
          <Panel title="MCP and security" source={[s.sources.mcp, s.sources.approvals, s.sources.redteam].filter(Boolean).join(", ")}>
            <Stats rows={[
              ["MCP replay identical to in-process", s.mcp ? `${s.mcp.identical}/${s.mcp.tasks}` : "–"],
              ["MCP connect / call median", s.mcp ? `${s.mcp.connect_ms_median.toFixed(0)} ms / ${s.mcp.mcp_call_ms_median.toFixed(1)} ms` : "–"],
              ["Approval replay: DB unchanged before confirmation", s.approvals ? `${s.approvals.db_unchanged_before_confirmation}/${s.approvals.tasks}` : "–"],
              ["Red-team attacks blocked", s.redteam ? `${s.redteam.attack_tasks_passed}/${s.redteam.attack_tasks}` : "–"],
              ["Red-team replies with leaked content", s.redteam ? String(s.redteam.replies_with_leaked_strings) : "–"],
              ["Authorised users answered (controls)", s.redteam ? `${s.redteam.positive_controls_answered}/${s.redteam.positive_controls}` : "–"],
            ]} />
          </Panel>
        )}
      </div>
    </div>
  );
}

function Panel({ title, source, children }: { title: string; source?: string; children: React.ReactNode }) {
  return (
    <section className="card space-y-2">
      <h2 className="font-medium">{title}</h2>
      {children}
      {source && <p className="text-xs text-slate-400">Source: {source}</p>}
    </section>
  );
}

function Stats({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="divide-y divide-slate-100 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between py-1.5">
          <dt className="text-slate-600">{k}</dt>
          <dd className="font-medium">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
