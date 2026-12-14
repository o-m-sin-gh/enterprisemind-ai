import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ApprovalCard } from "../components/ApprovalCard";
import { ErrorNote, PageHeader } from "../components/ui";
import type { ChatOut } from "../types";

type Turn = { role: "user"; content: string } | { role: "assistant"; content: string; out: ChatOut };

const ROUTES = [
  { value: "", label: "Automatic (intent router)" },
  { value: "knowledge", label: "Policy question (RAG)" },
  { value: "hr_agent", label: "HR agent" },
  { value: "it_agent", label: "IT agent" },
];

const EXAMPLES = [
  "How many annual leave days do I have left?",
  "What should I do if the VPN shows error 809?",
  "Apply annual leave from 29 June to 1 July",
  "My laptop battery drains in two hours, please raise a ticket",
];

export function ChatPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [route, setRoute] = useState("");
  const end = useRef<HTMLDivElement>(null);

  const send = useMutation({
    mutationFn: (message: string) => {
      const history = turns.slice(-6).map((t) => ({ role: t.role, content: t.content.slice(0, 2000) }));
      return api<ChatOut>("/api/v1/agent/chat", { body: { message, history, route: route || null } });
    },
    onSuccess: (out) => setTurns((t) => [...t, { role: "assistant", content: out.answer, out }]),
  });

  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView, and an effect
    // must return nothing or a clean-up function.
    void end.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [turns, send.isPending]);

  function submit(message: string) {
    const m = message.trim();
    if (!m || send.isPending) return;
    setTurns((t) => [...t, { role: "user", content: m }]);
    setText("");
    send.mutate(m);
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Assistant">
        Answers come from documents your role may read, with sources. Changes to your records are proposed first and
        only happen when you approve them.
      </PageHeader>
      <div className="flex-1 space-y-4 overflow-y-auto pb-4" aria-live="polite">
        {turns.length === 0 && (
          <div className="card">
            <p className="mb-2 text-sm text-slate-600">Try one of these:</p>
            <div className="flex flex-wrap gap-2">
              {EXAMPLES.map((e) => (
                <button key={e} className="btn-secondary" onClick={() => submit(e)}>
                  {e}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((t, i) =>
          t.role === "user" ? (
            <div key={i} className="flex justify-end">
              <div className="max-w-[80%] rounded-lg bg-indigo-600 px-3 py-2 text-sm text-white">{t.content}</div>
            </div>
          ) : (
            <AssistantMessage key={i} out={t.out} />
          ),
        )}
        {send.isPending && <p className="text-sm text-slate-500">Thinking… (a local CPU model can take 20–60 s)</p>}
        <ErrorNote error={send.error} />
        <div ref={end} />
      </div>
      <form
        className="flex gap-2 border-t border-slate-200 pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit(text);
        }}
      >
        <select aria-label="Route" className="input w-56" value={route} onChange={(e) => setRoute(e.target.value)}>
          {ROUTES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
        <input
          aria-label="Message"
          className="input"
          maxLength={1000}
          placeholder="Ask about a policy, your leave or an IT problem"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="btn-primary" type="submit" disabled={send.isPending || !text.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}

function AssistantMessage({ out }: { out: ChatOut }) {
  const [open, setOpen] = useState(false);
  // The proposals are shown as cards below; keep the text above the server's summary block.
  const text = out.answer.split("\n\nWaiting for your confirmation")[0];
  return (
    <div className="card max-w-[90%] space-y-3" data-testid="assistant-message">
      <p className="whitespace-pre-wrap text-sm">{text}</p>
      {out.notice && <p className="rounded bg-sky-50 px-2 py-1 text-xs text-sky-800">{out.notice}</p>}
      {out.flags.includes("unverified_claim") && (
        <p className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-800">
          The reply mentions an action that has not been carried out. Check the cards below or your records.
        </p>
      )}
      {out.pending_approvals.map((p) => (
        <ApprovalCard key={p.approval_id} approvalId={p.approval_id} summary={p.summary} expiresAt={p.expires_at} />
      ))}
      {out.citations.length > 0 && (
        <div>
          <p className="text-xs font-semibold text-slate-500 uppercase">Sources</p>
          <ul className="mt-1 space-y-0.5 text-xs text-slate-700">
            {out.citations.map((c) => (
              <li key={c.id}>
                [{c.id}] {c.title}
                {c.heading_path ? ` › ${c.heading_path}` : ""} {c.external_id && <span className="text-slate-400">({c.external_id})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <span className="badge bg-slate-100">route: {out.route}</span>
        <span className="badge bg-slate-100">status: {out.status}</span>
        {out.intent && (
          <span className="badge bg-slate-100">
            intent: {out.intent.label} ({out.intent.confidence.toFixed(2)})
          </span>
        )}
        <span className="badge bg-slate-100">
          {out.llm_calls} LLM · {out.tool_calls} tool calls · {(out.total_ms / 1000).toFixed(1)} s · tools {out.tool_backend}
        </span>
        <button className="underline" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide" : "Show"} agent trace
        </button>
      </div>
      {open && <Trace out={out} />}
    </div>
  );
}

function Trace({ out }: { out: ChatOut }) {
  const steps = out.steps.filter((s) => s.type === "tool" || s.type === "llm");
  if (steps.length === 0) return <p className="text-xs text-slate-500">No agent steps (answered directly).</p>;
  return (
    <ol className="space-y-1 border-l-2 border-slate-200 pl-3 text-xs" data-testid="agent-trace">
      {steps.map((s, i) => (
        <li key={i}>
          {s.type === "tool" ? (
            <span>
              <b>tool</b> {s.tool}({JSON.stringify(s.args)}) →{" "}
              {s.ok ? <span className="text-emerald-700">ok</span> : <span className="text-rose-700">{s.error}</span>}
              {s.executed === false && " (not executed)"}
              {typeof s.latency_ms === "number" && ` · ${s.latency_ms} ms`}
            </span>
          ) : (
            <span>
              <b>llm</b> {String(s.output ?? "").slice(0, 160)}
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}
