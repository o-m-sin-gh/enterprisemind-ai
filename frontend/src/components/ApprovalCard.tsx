import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import type { Approval } from "../types";
import { ErrorNote, StatusBadge } from "./ui";

interface Props {
  approvalId: string;
  summary: string;
  expiresAt: string;
  initialStatus?: string;
}

/** One proposed change. Approve executes exactly the stored request on the server. */
export function ApprovalCard({ approvalId, summary, expiresAt, initialStatus = "pending" }: Props) {
  const qc = useQueryClient();
  const [decided, setDecided] = useState<Approval | null>(null);
  const decide = useMutation({
    mutationFn: (approve: boolean) =>
      api<Approval>(`/api/v1/approvals/${approvalId}/${approve ? "approve" : "reject"}`, { method: "POST" }),
    onSuccess: (a) => {
      setDecided(a);
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["me"] });
    },
  });
  const status = decided?.status ?? initialStatus;
  const failure = decided?.status === "failed" ? (decided.result?.message as string | undefined) : undefined;
  return (
    <div className="rounded-md border border-amber-300 bg-amber-50 p-3" data-testid="approval-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium">{summary}</p>
          <p className="mt-0.5 text-xs text-slate-600">
            Request {approvalId} · expires {new Date(expiresAt).toLocaleTimeString()} · nothing changes until you
            approve
          </p>
        </div>
        <StatusBadge status={status} />
      </div>
      {status === "pending" && (
        <div className="mt-2 flex gap-2">
          <button className="btn-primary" disabled={decide.isPending} onClick={() => decide.mutate(true)}>
            Approve
          </button>
          <button className="btn-danger" disabled={decide.isPending} onClick={() => decide.mutate(false)}>
            Reject
          </button>
        </div>
      )}
      {failure && <p className="mt-2 text-sm text-rose-700">Not done: {failure}</p>}
      {decided?.status === "executed" && (
        <p className="mt-2 text-sm text-emerald-700">Done. {describeResult(decided)}</p>
      )}
      <div className="mt-2">
        <ErrorNote error={decide.error} />
      </div>
    </div>
  );
}

function describeResult(a: Approval): string {
  const r = a.result ?? {};
  if (r.request_id) return `Leave request ${r.request_id} is ${r.status} (your manager approves it next).`;
  if (r.ticket_id) return `Ticket ${r.ticket_id} is ${r.status}.`;
  return "";
}
