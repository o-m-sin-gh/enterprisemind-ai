import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { App } from "../App";
import { AuthProvider } from "../auth";
import type { Principal } from "../types";

export type Route = (url: string, init: RequestInit) => { status?: number; body?: unknown } | undefined;

/** fetch mock: the first route returning a value answers; unknown calls fail the test. */
export function mockFetch(...routes: Route[]) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    for (const r of routes) {
      const out = r(url, init);
      if (out) {
        const status = out.status ?? 200;
        return new Response(status === 204 ? null : JSON.stringify(out.body ?? {}), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      }
    }
    throw new Error(`unexpected fetch ${init.method ?? "GET"} ${url}`);
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

export const user = (role: Principal["role"], permissions: string[] = []): Principal => ({
  employee_id: role === "sys_admin" ? "EMP-120" : "EMP-010",
  name: role === "sys_admin" ? "Admin User" : "Arjun Nair",
  department: "engineering",
  role,
  permissions: ["assistant:use", "documents:read", ...permissions],
});

export const loginRoutes = (p: Principal): Route[] => [
  (u) =>
    u.endsWith("/api/v1/auth/login")
      ? { body: { access_token: "tok-123", token_type: "bearer", expires_at: "", employee_id: p.employee_id, name: p.name, role: p.role } }
      : undefined,
  (u) => (u.endsWith("/api/v1/auth/me") ? { body: p } : undefined),
];

export function renderApp() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </QueryClientProvider>,
  );
}
