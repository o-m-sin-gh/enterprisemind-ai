import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { AccessBadge, ErrorNote, PageHeader } from "../components/ui";
import type { SearchOut } from "../types";

const METHODS = [
  { key: "semantic", label: "Semantic", path: "/api/v1/search/semantic", extra: {} },
  { key: "bm25", label: "BM25", path: "/api/v1/search/keyword", extra: { method: "bm25" } },
  { key: "hybrid", label: "Hybrid (RRF)", path: "/api/v1/search/hybrid", extra: { rerank: false } },
  { key: "hybrid_rerank", label: "Hybrid + rerank", path: "/api/v1/search/hybrid", extra: { rerank: true } },
] as const;

/** Compare retrieval methods side by side on the same query (all filtered by your role). */
export function PlaygroundPage() {
  const [query, setQuery] = useState("What is the first response time for a P1 incident?");
  const [topK, setTopK] = useState(5);
  const [chosen, setChosen] = useState<string[]>(METHODS.map((m) => m.key));
  const run = useMutation({
    mutationFn: async () => {
      const out: Record<string, SearchOut & { wall_ms: number }> = {};
      for (const m of METHODS.filter((x) => chosen.includes(x.key))) {
        const t0 = performance.now();
        const r = await api<SearchOut>(m.path, { body: { query, top_k: topK, ...m.extra } });
        out[m.key] = { ...r, wall_ms: performance.now() - t0 };
      }
      return out;
    },
  });
  return (
    <div className="space-y-4">
      <PageHeader title="Retrieval playground">
        Same query, four retrieval methods. Scores are method-specific (cosine, BM25, RRF, cross-encoder logit) and
        not comparable across columns. Restricted documents only appear if your role may read them.
      </PageHeader>
      <form className="card flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}>
        <label className="flex-1 text-sm">
          Query
          <input aria-label="Query" className="input mt-1" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <label className="text-sm">
          top_k
          <input aria-label="top_k" type="number" min={1} max={20} className="input mt-1 w-20" value={topK}
            onChange={(e) => setTopK(Number(e.target.value))} />
        </label>
        <fieldset className="flex gap-3 text-sm">
          {METHODS.map((m) => (
            <label key={m.key} className="flex items-center gap-1">
              <input type="checkbox" checked={chosen.includes(m.key)}
                onChange={(e) => setChosen((c) => (e.target.checked ? [...c, m.key] : c.filter((x) => x !== m.key)))} />
              {m.label}
            </label>
          ))}
        </fieldset>
        <button className="btn-primary" type="submit" disabled={run.isPending || query.trim().length < 1}>
          {run.isPending ? "Searching…" : "Search"}
        </button>
      </form>
      <ErrorNote error={run.error} />
      {run.data && (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {METHODS.filter((m) => run.data[m.key]).map((m) => {
            const r = run.data[m.key];
            return (
              <section key={m.key} className="card space-y-2" data-testid={`results-${m.key}`}>
                <h2 className="font-medium">{m.label}</h2>
                <p className="text-xs text-slate-500">
                  {r.wall_ms.toFixed(0)} ms in the browser · server{" "}
                  {Object.entries(r.timings_ms).map(([k, v]) => `${k} ${v.toFixed(0)}`).join(", ")} ms
                </p>
                <ol className="space-y-2">
                  {r.hits.map((h) => (
                    <li key={`${h.rank}-${h.external_id}`} className="text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">
                          {h.rank}. {h.external_id ?? h.title}
                        </span>
                        <span className="text-xs text-slate-500">{h.score.toFixed(3)}</span>
                      </div>
                      <div className="text-xs text-slate-500">
                        {h.heading_path} <AccessBadge level={h.access_level} />
                      </div>
                      <p className="line-clamp-3 text-xs text-slate-700">{h.content}</p>
                    </li>
                  ))}
                </ol>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
