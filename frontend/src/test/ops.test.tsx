import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loginRoutes, mockFetch, renderApp, user } from "./helpers";

const METRICS = {
  since: "2026-12-14T00:00:00Z", requests: 3, errors_5xx: 1, error_rate_5xx: 0.3333,
  endpoints: [{ endpoint: "POST /api/v1/ask", count: 3, p50_ms: 1200, p95_ms: 4100, max_ms: 4100, errors_5xx: 1, client_errors_4xx: 0 }],
  stages: [{ stage: "llm.generate", count: 2, p50_ms: 1000, p95_ms: 3900, max_ms: 3900, errors: 0 }],
  llm: [{ provider: "groq", model: "m-1", calls: 2, errors: 0, input_tokens: 900, output_tokens: 120, calls_without_usage: 0,
          avg_input_tokens: 450, avg_output_tokens: 60, latency: { count: 2, p50_ms: 1000, p95_ms: 3900, max_ms: 3900 } }],
  outcomes: { rag: { answered: 2, abstained: 1 } },
  hourly: [],
};
const TRACE = {
  id: "abcdef1234", ts: "2026-12-14T10:00:00Z", method: "POST", endpoint: "/api/v1/ask", status_code: 200,
  employee_id: "EMP-010", role: "employee", total_ms: 1300, llm_calls: 1, llm_ms: 1000, input_tokens: 450,
  output_tokens: 60, tokens_unknown: false, llm_provider: "groq", llm_model: "m-1", route: "rag", outcome: "answered", error_code: null,
};
const DETAIL = {
  ...TRACE, attrs: {},
  spans: [
    { id: "s1", name: "retrieval", parent_id: null, start_ms: 5, duration_ms: 200, status: "ok", attrs: { hits: 5 } },
    { id: "s2", name: "rerank", parent_id: "s1", start_ms: 20, duration_ms: 150, status: "ok", attrs: {} },
    { id: "s3", name: "llm.generate", parent_id: null, start_ms: 210, duration_ms: 1000, status: "ok", attrs: { "gen_ai.usage.input_tokens": 450 } },
  ],
};

beforeEach(() => {
  // Recharts' ResponsiveContainer needs ResizeObserver, which jsdom lacks.
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("operations page", () => {
  it("is hidden from employees", async () => {
    mockFetch(...loginRoutes(user("employee", ["assistant:use"])));
    renderApp();
    const u = userEvent.setup();
    await u.type(screen.getByLabelText(/work email/i), "EMP-010");
    await u.type(screen.getByLabelText(/password/i), "pw");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    await screen.findByTestId("user-name");
    expect(screen.queryByRole("link", { name: "Operations" })).toBeNull();
  });

  it("shows metrics from the API and a trace waterfall", async () => {
    mockFetch(
      ...loginRoutes(user("sys_admin", ["assistant:use", "audit:read", "ops:read"])),
      (url) => (url.includes("/api/v1/ops/metrics?hours=24") ? { body: METRICS } : undefined),
      (url) => (url.includes("/api/v1/ops/traces?") ? { body: [TRACE] } : undefined),
      (url) => (url.endsWith("/api/v1/ops/traces/abcdef1234") ? { body: DETAIL } : undefined),
    );
    renderApp();
    const u = userEvent.setup();
    await u.type(screen.getByLabelText(/work email/i), "EMP-120");
    await u.type(screen.getByLabelText(/password/i), "pw");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    await u.click(await screen.findByRole("link", { name: "Operations" }));
    const kpis = await screen.findByTestId("ops-kpis");
    expect(within(kpis).getByText("1 (33.3%)")).toBeInTheDocument();
    expect(within(kpis).getByText("1,020")).toBeInTheDocument(); // tokens in + out
    expect(screen.getByTestId("ops-outcomes")).toHaveTextContent("rag: answered 2, abstained 1");
    expect(screen.getByText("450 / 60")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: new Date(TRACE.ts).toLocaleTimeString() }));
    const view = await screen.findByTestId("trace-view");
    expect(await within(view).findByText("rerank")).toBeInTheDocument();
    expect(within(view).getByText("1.0 s")).toBeInTheDocument();
  });
});
