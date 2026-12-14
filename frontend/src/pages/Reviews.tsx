import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { LeaveRequest, Ticket } from "../types";

/** Managers decide their direct reports' leave, HR managers anyone's, IT admins access requests. */
export function ReviewsPage() {
  const { can } = useAuth();
  return (
    <div className="space-y-6">
      <PageHeader title="Reviews">
        {can("leave:review_all")
          ? "As HR manager you can decide any employee's leave (never your own)."
          : "Leave requests from your direct reports appear here."}
      </PageHeader>
      <LeaveQueue />
      {can("tickets:approve_access") && <AccessQueue />}
    </div>
  );
}

function LeaveQueue() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["leave-review"],
    queryFn: () => api<{ requests: LeaveRequest[] }>("/api/v1/leave-requests/review"),
  });
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      api(`/api/v1/leave-requests/${id}/decision`, { body: { approve } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["leave-review"] }),
  });
  return (
    <section className="card">
      <h2 className="mb-2 font-medium">Leave requests waiting for a decision</h2>
      {q.isLoading && <Loading />}
      <ErrorNote error={q.error ?? decide.error} />
      {q.data?.requests.length === 0 && <Empty>No pending leave requests to review.</Empty>}
      {!!q.data?.requests.length && (
        <table className="w-full">
          <thead>
            <tr>
              {["Employee", "Request", "Type", "Dates", "Days", ""].map((h) => (
                <th key={h} className="th">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {q.data.requests.map((r) => (
              <tr key={r.request_id}>
                <td className="td">{r.employee_name}</td>
                <td className="td">{r.request_id}</td>
                <td className="td">{r.leave_type}</td>
                <td className="td">
                  {r.start_date} → {r.end_date}
                </td>
                <td className="td">{r.working_days}</td>
                <td className="td space-x-2 text-right">
                  <button className="btn-primary" disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: r.request_id, approve: true })}>
                    Approve
                  </button>
                  <button className="btn-danger" disabled={decide.isPending}
                    onClick={() => decide.mutate({ id: r.request_id, approve: false })}>
                    Reject
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function AccessQueue() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["access-review"],
    queryFn: () => api<{ tickets: Ticket[] }>("/api/v1/it/access-requests"),
  });
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      api(`/api/v1/it/access-requests/${id}/decision`, { body: { approve } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["access-review"] }),
  });
  return (
    <section className="card">
      <h2 className="mb-2 font-medium">Access requests (IT admin)</h2>
      {q.isLoading && <Loading />}
      <ErrorNote error={q.error ?? decide.error} />
      {q.data?.tickets.length === 0 && <Empty>No access requests waiting.</Empty>}
      <ul className="divide-y divide-slate-100">
        {q.data?.tickets.map((t) => (
          <li key={t.ticket_id} className="flex items-center justify-between gap-3 py-2 text-sm">
            <span>
              <b>{t.ticket_id}</b> {t.summary} <span className="text-slate-500">({t.employee_id})</span>
            </span>
            <span className="space-x-2">
              <button className="btn-primary" disabled={decide.isPending}
                onClick={() => decide.mutate({ id: t.ticket_id, approve: true })}>
                Approve
              </button>
              <button className="btn-danger" disabled={decide.isPending}
                onClick={() => decide.mutate({ id: t.ticket_id, approve: false })}>
                Reject
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
