import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { Empty, ErrorNote, Loading, PageHeader, StatusBadge } from "../components/ui";
import type { AuditEvent } from "../types";

/** Append-only audit log (system administrators). */
export function AuditPage() {
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState("");
  const params = new URLSearchParams({ limit: "200" });
  if (action) params.set("action", action);
  if (outcome) params.set("outcome", outcome);
  const q = useQuery({
    queryKey: ["audit", action, outcome],
    queryFn: () => api<AuditEvent[]>(`/api/v1/audit?${params}`),
  });
  return (
    <div className="space-y-4">
      <PageHeader title="Audit log">Security events, newest first. Records cannot be edited or deleted.</PageHeader>
      <div className="flex gap-2">
        <select aria-label="Action" className="input w-56" value={action} onChange={(e) => setAction(e.target.value)}>
          {["", "auth.", "access.", "approval.", "leave.", "ticket.", "document.", "agent."].map((a) => (
            <option key={a} value={a}>
              {a || "All actions"}
            </option>
          ))}
        </select>
        <select aria-label="Outcome" className="input w-40" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
          {["", "success", "failure", "denied"].map((o) => (
            <option key={o} value={o}>
              {o || "All outcomes"}
            </option>
          ))}
        </select>
      </div>
      {q.isLoading && <Loading />}
      <ErrorNote error={q.error} />
      {q.data?.length === 0 && <Empty>No events.</Empty>}
      {!!q.data?.length && (
        <div className="card overflow-x-auto p-0">
          <table className="w-full">
            <thead>
              <tr>
                {["Time", "Actor", "Action", "Outcome", "Resource", "Details"].map((h) => (
                  <th key={h} className="th">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {q.data.map((e) => (
                <tr key={e.id}>
                  <td className="td whitespace-nowrap text-xs">{new Date(e.ts).toLocaleString()}</td>
                  <td className="td text-xs">
                    {e.actor_id ?? "–"} <span className="text-slate-400">{e.actor_role}</span>
                  </td>
                  <td className="td text-xs font-medium">{e.action}</td>
                  <td className="td">
                    <StatusBadge status={e.outcome} />
                  </td>
                  <td className="td text-xs">
                    {e.resource_type ? `${e.resource_type} ${e.resource_id ?? ""}` : "–"}
                  </td>
                  <td className="td max-w-md truncate font-mono text-xs text-slate-500">{JSON.stringify(e.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
