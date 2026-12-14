import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Empty, ErrorNote, Loading, PageHeader, StatusBadge } from "../components/ui";
import type { Me } from "../types";

/** Your own records, read with the same service methods the agents use (no LLM). */
export function WorkspacePage() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/api/v1/me") });
  if (me.isLoading) return <Loading />;
  if (me.error) return <ErrorNote error={me.error} />;
  const d = me.data!;
  const balances = (d.leave?.balances ?? []).map((b) => ({
    type: b.leave_type,
    Used: b.used,
    "Pending approval": b.pending_approval,
    Available: b.available,
  }));
  return (
    <div className="space-y-4">
      <PageHeader title={`My workspace: ${d.profile.name}`}>
        {d.profile.title}, {d.profile.department}
        {d.profile.manager ? ` · manager ${d.profile.manager}` : ""}
      </PageHeader>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card">
          <h2 className="mb-2 font-medium">Leave balance {d.leave?.year}</h2>
          {balances.length === 0 ? (
            <Empty>No balance recorded.</Empty>
          ) : (
            <div className="h-56" data-testid="leave-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={balances} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" allowDecimals />
                  <YAxis type="category" dataKey="type" width={60} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="Used" stackId="a" fill="#94a3b8" />
                  <Bar dataKey="Pending approval" stackId="a" fill="#f59e0b" />
                  <Bar dataKey="Available" stackId="a" fill="#4f46e5" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
        <section className="card">
          <h2 className="mb-2 font-medium">Open IT tickets</h2>
          {d.open_tickets.length === 0 ? (
            <Empty>No open tickets.</Empty>
          ) : (
            <ul className="divide-y divide-slate-100">
              {d.open_tickets.map((t) => (
                <li key={t.ticket_id} className="flex items-center justify-between py-2 text-sm">
                  <span>
                    <b>{t.ticket_id}</b> {t.summary} <span className="text-slate-500">({t.priority})</span>
                  </span>
                  <StatusBadge status={t.status} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <section className="card">
        <h2 className="mb-2 font-medium">My leave requests</h2>
        {d.leave_requests.length === 0 ? (
          <Empty>No leave requests.</Empty>
        ) : (
          <table className="w-full">
            <thead>
              <tr>
                {["Request", "Type", "From", "To", "Days", "Status"].map((h) => (
                  <th key={h} className="th">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {d.leave_requests.map((r) => (
                <tr key={r.request_id}>
                  <td className="td font-medium">{r.request_id}</td>
                  <td className="td">{r.leave_type}</td>
                  <td className="td">{r.start_date}</td>
                  <td className="td">{r.end_date}</td>
                  <td className="td">{r.working_days}</td>
                  <td className="td">
                    <StatusBadge status={r.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
