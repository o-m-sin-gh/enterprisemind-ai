import { lazy, Suspense, useEffect, useState } from "react";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { useAuth } from "./auth";
import { ApprovalsPage } from "./pages/Approvals";
import { AuditPage } from "./pages/Audit";
import { ChatPage } from "./pages/Chat";
import { DocumentsPage } from "./pages/Documents";
import { LoginPage } from "./pages/Login";
import { PlaygroundPage } from "./pages/Playground";
import { ReviewsPage } from "./pages/Reviews";

// Pages with charts load Recharts on demand, keeping the first download small.
const MetricsPage = lazy(() => import("./pages/Metrics").then((m) => ({ default: m.MetricsPage })));
const OperationsPage = lazy(() => import("./pages/Operations").then((m) => ({ default: m.OperationsPage })));
const WorkspacePage = lazy(() => import("./pages/Workspace").then((m) => ({ default: m.WorkspacePage })));

interface Page {
  id: string;
  label: string;
  element: () => React.ReactElement;
  permission?: string;
}

// Hiding a link is convenience only; the API enforces every permission itself.
export const PAGES: Page[] = [
  { id: "chat", label: "Assistant", element: () => <ChatPage /> },
  { id: "workspace", label: "My workspace", element: () => <WorkspacePage /> },
  { id: "approvals", label: "My approvals", element: () => <ApprovalsPage /> },
  { id: "reviews", label: "Reviews", element: () => <ReviewsPage /> },
  { id: "documents", label: "Knowledge base", element: () => <DocumentsPage /> },
  { id: "playground", label: "Retrieval playground", element: () => <PlaygroundPage /> },
  { id: "metrics", label: "Evaluation", element: () => <MetricsPage /> },
  { id: "ops", label: "Operations", element: () => <OperationsPage />, permission: "ops:read" },
  { id: "audit", label: "Audit log", element: () => <AuditPage />, permission: "audit:read" },
];

function useHashPage(): [string, (id: string) => void] {
  const read = () => window.location.hash.replace(/^#\/?/, "") || "chat";
  const [page, setPage] = useState(read);
  useEffect(() => {
    const on = () => setPage(read());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return [page, (id) => (window.location.hash = `/${id}`)];
}

const ROLE_LABEL: Record<string, string> = {
  employee: "Employee",
  hr_manager: "HR manager",
  it_admin: "IT admin",
  sys_admin: "System admin",
};

export function App() {
  const { user, logout, can } = useAuth();
  const [pageId, go] = useHashPage();
  if (!user) return <LoginPage />;
  const pages = PAGES.filter((p) => !p.permission || can(p.permission));
  const page = pages.find((p) => p.id === pageId) ?? pages[0];
  return (
    <div className="flex h-screen">
      <nav className="flex w-56 shrink-0 flex-col border-r border-slate-200 bg-white" aria-label="Main">
        <div className="border-b border-slate-200 p-4">
          <p className="font-semibold">EnterpriseMind AI</p>
          <p className="text-xs text-slate-500">Orbitra Solutions (demo)</p>
        </div>
        <ul className="flex-1 space-y-0.5 p-2">
          {pages.map((p) => (
            <li key={p.id}>
              <a href={`#/${p.id}`} onClick={(e) => { e.preventDefault(); go(p.id); }}
                aria-current={p.id === page.id ? "page" : undefined}
                className={`block rounded-md px-3 py-2 text-sm ${p.id === page.id ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-700 hover:bg-slate-50"}`}>
                {p.label}
              </a>
            </li>
          ))}
        </ul>
        <div className="border-t border-slate-200 p-4 text-sm">
          <p className="font-medium" data-testid="user-name">{user.name}</p>
          <p className="text-xs text-slate-500">
            {user.employee_id} · {ROLE_LABEL[user.role] ?? user.role}
          </p>
          <button className="mt-2 text-xs text-indigo-700 underline" onClick={() => logout()}>
            Sign out
          </button>
        </div>
      </nav>
      <main className="flex-1 overflow-y-auto p-6">
        <ErrorBoundary key={page.id}>
          <Suspense fallback={<p className="text-sm text-slate-500">Loading…</p>}>{page.element()}</Suspense>
        </ErrorBoundary>
      </main>
    </div>
  );
}
