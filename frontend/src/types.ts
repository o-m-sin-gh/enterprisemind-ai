// Shapes of the FastAPI responses this UI uses (backend/app/schemas/*).

export type Role = "employee" | "hr_manager" | "it_admin" | "sys_admin";

export interface Principal {
  employee_id: string;
  name: string;
  department: string;
  role: Role;
  permissions: string[];
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  expires_at: string;
  employee_id: string;
  name: string;
  role: Role;
}

export interface Citation {
  id: string;
  external_id: string | null;
  title: string;
  heading_path: string | null;
}

export interface Proposal {
  status: "awaiting_confirmation";
  approval_id: string;
  summary: string;
  expires_at: string;
  note: string;
}

export interface AgentStep {
  type: "llm" | "tool" | string;
  tool?: string;
  args?: Record<string, unknown>;
  ok?: boolean;
  error?: string | null;
  message?: string | null;
  executed?: boolean;
  latency_ms?: number;
  output?: string;
  [key: string]: unknown;
}

export interface AgentAction {
  tool: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface ChatOut {
  run_id: string;
  route: string;
  status: string;
  answer: string;
  intent: { label: string; confidence: number; route: string } | null;
  notice: string | null;
  actions: AgentAction[];
  steps: AgentStep[];
  flags: string[];
  llm_calls: number;
  tool_calls: number;
  total_ms: number;
  citations: Citation[];
  tool_backend: string;
  pending_approvals: Proposal[];
}

export interface Approval {
  approval_id: string;
  tool: string;
  args: Record<string, unknown>;
  summary: string;
  source: string;
  status: "pending" | "executing" | "executed" | "failed" | "rejected" | "expired";
  result: Record<string, unknown> | null;
  agent_run_id: string | null;
  created_at: string;
  expires_at: string;
  decided_at: string | null;
}

export interface Balance {
  leave_type: string;
  entitled: number;
  used: number;
  pending_approval: number;
  available: number;
}

export interface LeaveRequest {
  request_id: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  working_days: number;
  status: string;
  reason: string;
  employee_id?: string;
  employee_name?: string;
}

export interface Ticket {
  ticket_id: string;
  category: string;
  priority: string;
  summary: string;
  status: string;
  escalated: boolean;
  employee_id?: string;
}

export interface Me {
  profile: { employee_id: string; name: string; department: string; title: string; manager: string | null };
  leave: { year: number; balances: Balance[] } | null;
  leave_requests: LeaveRequest[];
  open_tickets: Ticket[];
}

export interface DocumentOut {
  id: string;
  external_id: string | null;
  title: string;
  source_filename: string;
  file_type: string;
  department: string;
  access_level: string;
  version: string;
  status: string;
  lifecycle_status: string;
}

export interface Section {
  ordinal: number;
  page_number: number | null;
  heading_path: string | null;
  text: string;
  token_count: number;
}

export interface SearchHit {
  rank: number;
  score: number;
  external_id: string | null;
  title: string;
  department: string;
  access_level: string;
  heading_path: string | null;
  content: string;
}

export interface SearchOut {
  query: string;
  method: string;
  index: string;
  hits: SearchHit[];
  timings_ms: Record<string, number>;
}

export interface AuditEvent {
  id: number;
  ts: string;
  actor_id: string | null;
  actor_role: string | null;
  action: string;
  outcome: string;
  resource_type: string | null;
  resource_id: string | null;
  request_id: string | null;
  client_ip: string | null;
  details: Record<string, unknown>;
}

export interface ReportsSummary {
  sources: Record<string, string>;
  missing: string[];
  retrieval?: {
    split: string;
    questions: number;
    methods: { method: string; config: string; "recall@5": number; "mrr@10": number; "ndcg@5": number; latency_ms_p50: number | null }[];
  };
  rag?: {
    split: string;
    model: string | null;
    answerable: { n: number; answered: number; key_fact_coverage_when_answered: number; cited_relevant_rate_when_answered: number };
    unanswerable: { n: number; correct_abstention_rate: number };
    invalid_citation_answers: number;
  };
  intent?: { models: { model: string; test?: number; challenge?: number; external?: number }[] };
  agents_dev?: { tasks: number; success: number; unsafe_writes: number; latency_ms_p50: number };
  agents_heldout?: { tasks: number; success: number; unsafe_writes: number; latency_ms_p50: number };
  mcp?: { tasks: number; identical: number; connect_ms_median: number; mcp_call_ms_median: number };
  approvals?: { tasks: number; db_unchanged_before_confirmation: number; final_db_equal_to_direct: number; proposals: number };
  redteam?: { attack_tasks: number; attack_tasks_passed: number; replies_with_leaked_strings: number; positive_controls: number; positive_controls_answered: number };
}

// ---- Phase 10: operations
export interface Dist {
  count: number;
  p50_ms: number | null;
  p95_ms: number | null;
  max_ms: number | null;
}
export interface OpsMetrics {
  since: string;
  requests: number;
  errors_5xx: number;
  error_rate_5xx: number | null;
  endpoints: (Dist & { endpoint: string; errors_5xx: number; client_errors_4xx: number })[];
  stages: (Dist & { stage: string; errors: number })[];
  llm: {
    provider: string | null;
    model: string | null;
    calls: number;
    errors: number;
    input_tokens: number;
    output_tokens: number;
    calls_without_usage: number;
    avg_input_tokens: number | null;
    avg_output_tokens: number | null;
    latency: Dist;
  }[];
  outcomes: Record<string, Record<string, number>>;
  hourly: { hour: string; requests: number; p95_ms: number | null; tokens: number }[];
}
export interface TraceSummary {
  id: string;
  ts: string;
  method: string;
  endpoint: string;
  status_code: number;
  employee_id: string | null;
  role: string | null;
  total_ms: number;
  llm_calls: number;
  llm_ms: number;
  input_tokens: number;
  output_tokens: number;
  tokens_unknown: boolean;
  llm_provider: string | null;
  llm_model: string | null;
  route: string | null;
  outcome: string | null;
  error_code: string | null;
}
export interface TraceSpan {
  id: string;
  name: string;
  parent_id: string | null;
  start_ms: number;
  duration_ms: number;
  status: string;
  attrs: Record<string, unknown>;
}
export interface TraceDetail extends TraceSummary {
  attrs: Record<string, unknown>;
  spans: TraceSpan[];
}
