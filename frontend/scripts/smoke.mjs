// Browser smoke test against a running API + `vite preview` (or the nginx container).
// Logs in as several roles, opens every page, exercises chat -> approval -> manager review,
// and saves screenshots. Needs Chrome/Chromium; passwords come from the environment only.
//
//   $env:EM_DEMO_PASSWORD = "..."; $env:EM_UI_URL = "http://127.0.0.1:4173"
//   $env:CHROME_PATH = "C:\Program Files\Google\Chrome\Application\chrome.exe"
//   npm run smoke
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const BASE = process.env.EM_UI_URL ?? "http://127.0.0.1:4173";
const PW = process.env.EM_DEMO_PASSWORD;
const CHROME = process.env.CHROME_PATH ?? "/usr/bin/google-chrome";
const CHAT = process.env.EM_SMOKE_CHAT ?? "Apply casual leave on 21 December";
const OUT = process.env.EM_SMOKE_OUT ?? "screenshots";
// Set EM_SMOKE_SKIP_CHAT=1 when the API has no LLM configured (everything else still runs).
const SKIP_CHAT = process.env.EM_SMOKE_SKIP_CHAT === "1";
if (!PW) throw new Error("Set EM_DEMO_PASSWORD");
mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = "") => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` - ${detail}` : ""}`);
};

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ["--no-sandbox"] });
const consoleErrors = [];

async function session(user) {
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(`${user}: ${m.text()}`));
  await page.goto(BASE);
  await page.getByLabel(/work email/i).fill(user);
  await page.getByLabel(/password/i).fill(PW);
  await page.getByRole("button", { name: /sign in/i }).click();
  await page.getByTestId("user-name").waitFor({ timeout: 15000 });
  return { ctx, page };
}

async function open(page, label) {
  await page.getByRole("link", { name: label }).click();
  await page.waitForLoadState("networkidle");
}

const t0 = Date.now();
// 1. wrong password stays on the login page
{
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByLabel(/work email/i).fill("EMP-010");
  await page.getByLabel(/password/i).fill("not-the-password");
  await page.getByRole("button", { name: /sign in/i }).click();
  const alert = await page.getByRole("alert").textContent({ timeout: 10000 });
  check("wrong password rejected", /invalid credentials/i.test(alert ?? ""), alert ?? "");
  await page.screenshot({ path: `${OUT}/01-login-error.png` });
  await ctx.close();
}

// 2. employee: every page, then chat -> approval
{
  const { ctx, page } = await session("EMP-010");
  check("employee has no audit link", (await page.getByRole("link", { name: "Audit log" }).count()) === 0);
  await open(page, "My workspace");
  await page.getByTestId("leave-chart").waitFor({ timeout: 15000 });
  check("workspace chart rendered", true);
  await page.screenshot({ path: `${OUT}/02-workspace.png` });
  await open(page, "Knowledge base");
  await page.getByText("DOC-ENG-001").waitFor(); // list loaded (not just the table header)
  const docs = await page.getByRole("row").count();
  const restricted = await page.getByText("DOC-HR-008").count();
  check("employee does not see restricted HR document", restricted === 0, `${docs - 1} documents listed`);
  await page.getByText("DOC-IT-002").click();
  await page.getByRole("article").waitFor();
  await page.screenshot({ path: `${OUT}/03-knowledge-base.png` });
  await open(page, "Retrieval playground");
  await page.getByLabel("Query").fill("How many days of casual leave do I get?");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByTestId("results-hybrid_rerank").waitFor({ timeout: 120000 });
  check("playground shows 4 methods", (await page.locator("[data-testid^=results-]").count()) === 4);
  await page.screenshot({ path: `${OUT}/04-playground.png`, fullPage: true });
  await open(page, "Evaluation");
  await page.getByTestId("retrieval-chart").waitFor({ timeout: 15000 });
  check("evaluation dashboard rendered", (await page.getByText(/Missing reports/).count()) === 0);
  await page.screenshot({ path: `${OUT}/05-evaluation.png`, fullPage: true });

  if (!SKIP_CHAT) {
  await open(page, "Assistant");
  await page.getByLabel("Route").selectOption("hr_agent");
  await page.getByLabel("Message").fill(CHAT);
  const tc = Date.now();
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByTestId("assistant-message").waitFor({ timeout: 240000 });
  const secs = ((Date.now() - tc) / 1000).toFixed(1);
  const cards = await page.getByTestId("approval-card").count();
  check("chat answered", true, `${secs} s, ${cards} approval card(s)`);
  await page.screenshot({ path: `${OUT}/06-chat-proposal.png`, fullPage: true });
  if (cards > 0) {
    await page.getByTestId("approval-card").getByRole("button", { name: "Approve" }).click();
    const done = await page.getByText(/^Done\.|Not done/).textContent({ timeout: 30000 });
    check("approval executed from the chat card", /^Done\./.test(done ?? ""), done ?? "");
    await page.screenshot({ path: `${OUT}/07-chat-approved.png`, fullPage: true });
  } else {
    check("approval card shown", false, "the model did not propose a change; see screenshot 06");
  }
  }
  await open(page, "My approvals");
  await page.screenshot({ path: `${OUT}/08-approvals.png` });
  await ctx.close();
}

// 3. manager reviews the leave request
{
  const { ctx, page } = await session("EMP-002");
  await open(page, "Reviews");
  await page.getByText(/Leave requests waiting/).waitFor();
  if (!SKIP_CHAT) await page.getByText(/LR-\d+/).first().waitFor({ timeout: 15000 }); // the request made above
  const rows = await page.getByRole("row").count();
  check("manager review queue loads", true, `${Math.max(rows - 1, 0)} pending request(s)`);
  await page.screenshot({ path: `${OUT}/09-manager-review.png` });
  await ctx.close();
}

// 4. HR manager sees the restricted HR document
{
  const { ctx, page } = await session("EMP-003");
  await open(page, "Knowledge base");
  await page.getByText("DOC-ENG-001").waitFor();
  check("HR manager sees restricted HR document", (await page.getByText("DOC-HR-008").count()) === 1);
  await ctx.close();
}

// 5. IT admin access queue, system admin audit log
{
  const { ctx, page } = await session("EMP-004");
  await open(page, "Reviews");
  await page.getByText(/Access requests/).waitFor();
  check("IT admin access-request queue loads", true);
  await page.screenshot({ path: `${OUT}/10-it-admin-review.png` });
  await ctx.close();
}
{
  const { ctx, page } = await session("EMP-120");
  await open(page, "Operations");
  await page.getByTestId("ops-kpis").waitFor({ timeout: 15000 });
  const firstTrace = page.locator("table").last().getByRole("button").first();
  await firstTrace.click();
  await page.getByTestId("trace-view").waitFor();
  check("operations dashboard shows traced requests", true);
  await page.screenshot({ path: `${OUT}/12-operations.png`, fullPage: true });
  await open(page, "Audit log");
  await page.getByText(/^auth\.login/).first().waitFor();
  const n = (await page.getByRole("row").count()) - 1;
  check("system admin sees the audit log", n > 0, `${n} events`);
  await page.screenshot({ path: `${OUT}/11-audit.png` });
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("button", { name: /sign in/i }).waitFor();
  check("sign out returns to login", true);
  await ctx.close();
}

await browser.close();
check("no console errors", consoleErrors.length === 0, consoleErrors.slice(0, 3).join(" | "));
const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} checks passed in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
process.exit(failed ? 1 : 0);
