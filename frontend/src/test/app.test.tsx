import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loginRoutes, mockFetch, renderApp, user } from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
  localStorage.clear();
  sessionStorage.clear();
});

async function signIn(name = "EMP-010") {
  const u = userEvent.setup();
  await u.type(screen.getByLabelText(/work email/i), name);
  await u.type(screen.getByLabelText(/password/i), "a password");
  await u.click(screen.getByRole("button", { name: /sign in/i }));
  return u;
}

const CHAT = {
  run_id: "run-1", route: "hr_agent", status: "completed",
  answer: "I have prepared the leave request.\n\nWaiting for your confirmation (nothing has changed yet):\n- Apply ...",
  intent: null, notice: null, flags: [], llm_calls: 2, tool_calls: 1, total_ms: 3200, tool_backend: "local",
  actions: [], citations: [{ id: "S1", external_id: "DOC-HR-002", title: "Leave Policy", heading_path: "Applying" }],
  steps: [{ type: "tool", tool: "apply_leave", args: { leave_type: "annual" }, ok: true, executed: true, latency_ms: 3 }],
  pending_approvals: [{ status: "awaiting_confirmation", approval_id: "APR-ABC", summary: "Apply for annual leave 2026-06-29 to 2026-07-01 (3 working days).", expires_at: new Date(Date.now() + 9e5).toISOString(), note: "" }],
};

describe("login", () => {
  it("shows the server's generic error and keeps the user on the login page", async () => {
    mockFetch((u) => (u.endsWith("/auth/login") ? { status: 401, body: { code: "invalid_credentials", message: "Invalid credentials." } } : undefined));
    renderApp();
    await signIn();
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials.");
    expect(screen.getByLabelText(/password/i)).toHaveValue("");
  });

  it("keeps the token in memory only and sends it as a bearer header", async () => {
    const calls = mockFetch(...loginRoutes(user("employee")), (u) => (u.endsWith("/api/v1/approvals?status=pending") ? { body: [] } : undefined));
    renderApp();
    const u = await signIn();
    expect(await screen.findByTestId("user-name")).toHaveTextContent("Arjun Nair");
    await u.click(screen.getByRole("link", { name: "My approvals" }));
    await screen.findByText("Nothing here.");
    const last = calls[calls.length - 1];
    expect((last.init.headers as Record<string, string>).Authorization).toBe("Bearer tok-123");
    expect(JSON.stringify({ ...localStorage })).not.toContain("tok-123");
    expect(JSON.stringify({ ...sessionStorage })).not.toContain("tok-123");
    expect(document.cookie).not.toContain("tok-123");
  });

  it("returns to the login page when the API says the token is no longer valid", async () => {
    mockFetch(...loginRoutes(user("employee")), (u) => (u.endsWith("/api/v1/approvals?status=pending") ? { status: 401, body: { code: "unauthorized", message: "Invalid or expired token." } } : undefined));
    renderApp();
    const u = await signIn();
    await screen.findByTestId("user-name");
    await u.click(screen.getByRole("link", { name: "My approvals" }));
    expect(await screen.findByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });
});

describe("navigation", () => {
  it("hides the audit log from employees and shows it to system admins", async () => {
    mockFetch(...loginRoutes(user("employee")));
    renderApp();
    await signIn();
    await screen.findByTestId("user-name");
    expect(screen.queryByRole("link", { name: "Audit log" })).not.toBeInTheDocument();
  });

  it("shows the audit log to a system admin", async () => {
    mockFetch(...loginRoutes(user("sys_admin", ["audit:read", "documents:manage"])));
    renderApp();
    await signIn("EMP-120");
    expect(await screen.findByRole("link", { name: "Audit log" })).toBeInTheDocument();
  });
});

describe("chat", () => {
  // Recent Chrome returns a Promise from scrollIntoView; an effect returning it crashed the chat
  // page in the browser smoke run (React: "destroy is not a function"). jsdom has no
  // scrollIntoView, so stub the browser behaviour to keep that regression covered.
  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn(() => Promise.resolve()) as unknown as typeof Element.prototype.scrollIntoView;
  });
  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView;
  });
  it("renders the answer, sources and an approval card, and approves the exact request", async () => {
    const calls = mockFetch(
      ...loginRoutes(user("employee")),
      (u) => (u.endsWith("/api/v1/agent/chat") ? { body: CHAT } : undefined),
      (u, i) => (u.endsWith("/api/v1/approvals/APR-ABC/approve") && i.method === "POST"
        ? { body: { approval_id: "APR-ABC", tool: "apply_leave", args: {}, summary: "", source: "agent", status: "executed", result: { request_id: "LR-1093", status: "pending" }, agent_run_id: "run-1", created_at: "", expires_at: "", decided_at: "" } }
        : undefined),
    );
    renderApp();
    const u = await signIn();
    await u.type(await screen.findByLabelText("Message"), "Apply annual leave from 29 June to 1 July");
    await u.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("I have prepared the leave request.")).toBeInTheDocument();
    expect(screen.getByText(/Leave Policy › Applying/)).toBeInTheDocument();
    const card = screen.getByTestId("approval-card");
    expect(card).toHaveTextContent("Apply for annual leave 2026-06-29 to 2026-07-01");
    expect(card).toHaveTextContent("nothing changes until you approve");
    const sent = JSON.parse(String(calls.find((c) => c.url.endsWith("/agent/chat"))!.init.body));
    expect(sent).toMatchObject({ message: "Apply annual leave from 29 June to 1 July", route: null });
    await u.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText(/Leave request LR-1093 is pending/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: /show agent trace/i }));
    expect(screen.getByTestId("agent-trace")).toHaveTextContent("apply_leave");
  });

  it("warns when the reply claims an action that did not happen", async () => {
    mockFetch(...loginRoutes(user("employee")), (u) => (u.endsWith("/api/v1/agent/chat") ? { body: { ...CHAT, pending_approvals: [], flags: ["unverified_claim"], answer: "I have submitted it." } } : undefined));
    renderApp();
    const u = await signIn();
    await u.type(await screen.findByLabelText("Message"), "book leave");
    await u.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(screen.getByText(/has not been carried out/)).toBeInTheDocument());
  });
});
