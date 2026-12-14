import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { AccessBadge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { DocumentOut, Section } from "../types";

/** The knowledge base as your role sees it: documents you may not read are not listed. */
export function DocumentsPage() {
  const [q, setQ] = useState("");
  const [dept, setDept] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const params = new URLSearchParams({ limit: "200" });
  if (q) params.set("q", q);
  if (dept) params.set("department", dept);
  const list = useQuery({
    queryKey: ["documents", q, dept],
    queryFn: () => api<{ items: DocumentOut[]; total: number }>(`/api/v1/documents?${params}`),
  });
  const depts = ["", "hr", "it", "finance", "security", "legal", "engineering", "operations", "general"];
  return (
    <div className="space-y-4">
      <PageHeader title="Knowledge base">Documents your role can read ({list.data?.total ?? "…"}).</PageHeader>
      <div className="flex gap-2">
        <input aria-label="Filter by title" className="input max-w-xs" placeholder="Filter by title" value={q}
          onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Department" className="input w-48" value={dept} onChange={(e) => setDept(e.target.value)}>
          {depts.map((d) => (
            <option key={d} value={d}>
              {d || "All departments"}
            </option>
          ))}
        </select>
      </div>
      <ErrorNote error={list.error} />
      {list.isLoading && <Loading />}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card overflow-x-auto p-0">
          <table className="w-full">
            <thead>
              <tr>
                {["Document", "Dept", "Access", "Version", "State"].map((h) => (
                  <th key={h} className="th">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {list.data?.items.map((d) => (
                <tr key={d.id} className={`cursor-pointer hover:bg-slate-50 ${selected === d.id ? "bg-indigo-50" : ""}`}
                  onClick={() => setSelected(d.id)}>
                  <td className="td">
                    <div className="font-medium">{d.title}</div>
                    <div className="text-xs text-slate-500">{d.external_id ?? d.source_filename}</div>
                  </td>
                  <td className="td">{d.department}</td>
                  <td className="td">
                    <AccessBadge level={d.access_level} />
                  </td>
                  <td className="td">{d.version}</td>
                  <td className="td text-xs">{d.lifecycle_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.data?.items.length === 0 && <Empty>No documents.</Empty>}
        </div>
        <div>{selected ? <DocumentDetail id={selected} /> : <Empty>Select a document to read its sections.</Empty>}</div>
      </div>
    </div>
  );
}

function DocumentDetail({ id }: { id: string }) {
  const doc = useQuery({
    queryKey: ["document", id],
    queryFn: () => api<DocumentOut & { sections: Section[] }>(`/api/v1/documents/${id}?include_sections=true`),
  });
  if (doc.isLoading) return <Loading />;
  if (doc.error) return <ErrorNote error={doc.error} />;
  const d = doc.data!;
  return (
    <article className="card max-h-[70vh] space-y-3 overflow-y-auto">
      <h2 className="font-semibold">
        {d.title} <AccessBadge level={d.access_level} />
      </h2>
      {d.sections.map((s) => (
        <section key={s.ordinal}>
          {s.heading_path && <h3 className="text-sm font-medium text-indigo-700">{s.heading_path}</h3>}
          <p className="whitespace-pre-wrap text-sm text-slate-700">{s.text}</p>
        </section>
      ))}
    </article>
  );
}
