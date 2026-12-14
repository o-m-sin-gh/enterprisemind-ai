import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { ApprovalCard } from "../components/ApprovalCard";
import { Empty, ErrorNote, Loading, PageHeader, StatusBadge } from "../components/ui";
import type { Approval } from "../types";

const FILTERS = ["pending", "executed", "failed", "rejected", "expired", ""];

/** Changes the assistant (or an MCP host) proposed for you. */
export function ApprovalsPage() {
  const [status, setStatus] = useState("pending");
  const q = useQuery({
    queryKey: ["approvals", status],
    queryFn: () => api<Approval[]>(`/api/v1/approvals${status ? `?status=${status}` : ""}`),
  });
  return (
    <div className="space-y-4">
      <PageHeader title="My approvals">
        Each request holds the exact change and runs once, only when you approve it, within 15 minutes.
      </PageHeader>
      <div className="flex gap-2">
        {FILTERS.map((f) => (
          <button key={f || "all"} className={f === status ? "btn-primary" : "btn-secondary"} onClick={() => setStatus(f)}>
            {f || "all"}
          </button>
        ))}
      </div>
      {q.isLoading && <Loading />}
      <ErrorNote error={q.error} />
      {q.data?.length === 0 && <Empty>Nothing here.</Empty>}
      <div className="space-y-3">
        {q.data?.map((a) =>
          a.status === "pending" ? (
            <ApprovalCard key={a.approval_id} approvalId={a.approval_id} summary={a.summary} expiresAt={a.expires_at} />
          ) : (
            <div key={a.approval_id} className="card flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-medium">{a.summary}</p>
                <p className="text-xs text-slate-500">
                  {a.approval_id} · {a.source} · {new Date(a.created_at).toLocaleString()}
                  {a.result && "message" in a.result ? ` · ${String(a.result.message)}` : ""}
                </p>
              </div>
              <StatusBadge status={a.status} />
            </div>
          ),
        )}
      </div>
    </div>
  );
}
