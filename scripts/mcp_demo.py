"""Talk to the EnterpriseMind MCP server directly, with no LLM: discover its tools, resources
and prompts, then call tools as one employee. Useful to show MCP working without an API key.

Usage (PowerShell; Postgres running, migrations applied, scripts/seed_synthetic.py done):
    python scripts/mcp_demo.py --employee EMP-010
    python scripts/mcp_demo.py --employee EMP-010 --call get_leave_balance --args '{"leave_type": "annual"}'
"""

from __future__ import annotations

import argparse
import json

from enterprisemind.agents.mcp_client import MCPToolSession, stdio_params
from enterprisemind.config import get_settings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--employee", default="EMP-010")
    ap.add_argument("--call", default=None, help="tool name")
    ap.add_argument("--args", default="{}", help="JSON object of arguments")
    ap.add_argument("--resource", default="policy://catalog")
    a = ap.parse_args()
    params = stdio_params(a.employee, database_url=get_settings().database_url)
    with MCPToolSession(params) as s:
        print(f"Connected in {s.stats['connect_ms']} ms. Tools:")
        for t in s.tools.values():
            kind = "read" if t.annotations and t.annotations.read_only_hint else "write"
            print(f"  [{kind}] {t.name}: {t.description}")
        resources = s.portal.call(s.client.list_resources).resources
        prompts = s.portal.call(s.client.list_prompts).prompts
        print("Resources:", ", ".join(str(r.uri) for r in resources))
        print("Prompts:", ", ".join(p.name for p in prompts))
        text = s.portal.call(s.client.read_resource, a.resource).contents[0].text
        print(f"\n{a.resource}:\n{text[:800]}")
        calls = [(a.call, json.loads(a.args))] if a.call else [
            ("get_my_profile", {}), ("get_leave_balance", {}), ("list_my_tickets", {})]  # fmt: skip
        for name, args in calls:
            o = s.call(name, args)
            body = o.result if o.ok else {"error": o.error, "message": o.message}
            print(f"\n{name}({json.dumps(args)}) -> {'ok' if o.ok else 'error'} "
                  f"in {o.latency_ms} ms\n{json.dumps(body, indent=2)[:1200]}")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
