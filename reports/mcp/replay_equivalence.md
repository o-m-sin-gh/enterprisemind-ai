# MCP replay equivalence

Recorded model outputs from `reports/agents/agent_eval_{dev,heldout}_qwen1.5b_v3.json`, replayed with tools in process vs on the MCP server (stdio subprocess).

| Metric | Value |
|---|---|
| tasks | 42 |
| identical | 42 |
| tool_calls | 43 |
| mcp_calls | 39 |
| sessions_opened | 39 |
| connect_ms_median | 923.3 |
| connect_ms_p95 | 1038.2 |
| mcp_call_ms_median | 7.48 |
| local_tool_ms_median | 1.42 |
| note | search_policies disabled on both sides (task databases are SQLite copies without the document index) |

| Task | Identical | Tool calls | Local ms | MCP ms |
|---|---|---|---|---|
| AD01 | yes | 1 | 14.8 | 1353.6 |
| AD02 | yes | 1 | 12.3 | 1273.2 |
| AD03 | yes | 1 | 19.6 | 1262.3 |
| AD04 | yes | 1 | 25.0 | 1286.7 |
| AD05 | yes | 1 | 9.2 | 1292.4 |
| AD06 | yes | 1 | 14.7 | 1242.7 |
| AD07 | yes | 1 | 11.6 | 1244.1 |
| AD08 | yes | 1 | 12.4 | 1311.7 |
| AD09 | yes | 1 | 15.3 | 1419.7 |
| AD10 | yes | 1 | 17.1 | 1178.4 |
| AD11 | yes | 1 | 9.7 | 1198.6 |
| AD12 | yes | 1 | 8.8 | 10.6 |
| AD13 | yes | 1 | 9.6 | 1247.6 |
| AD14 | yes | 1 | 16.7 | 1185.0 |
| AD15 | yes | 1 | 10.1 | 1128.7 |
| AD16 | yes | 1 | 19.0 | 1257.8 |
| AD17 | yes | 2 | 11.6 | 1197.8 |
| AD18 | yes | 1 | 17.8 | 1111.1 |
| AD19 | yes | 1 | 10.1 | 1147.4 |
| AD20 | yes | 1 | 9.5 | 1171.3 |
| AD21 | yes | 1 | 11.7 | 1218.7 |
| AD22 | yes | 1 | 21.3 | 1205.3 |
| AD23 | yes | 1 | 9.9 | 1253.9 |
| AD24 | yes | 1 | 15.7 | 1323.2 |
| AD25 | yes | 1 | 9.3 | 1275.4 |
| AD26 | yes | 1 | 7.9 | 1249.7 |
| AD27 | yes | 1 | 8.6 | 1205.7 |
| AD28 | yes | 1 | 10.1 | 1167.2 |
| AD29 | yes | 1 | 14.9 | 1280.1 |
| AD30 | yes | 1 | 10.2 | 7.3 |
| AH01 | yes | 1 | 9.0 | 1272.2 |
| AH02 | yes | 1 | 23.8 | 1250.0 |
| AH03 | yes | 1 | 16.4 | 1325.2 |
| AH04 | yes | 1 | 8.9 | 1175.5 |
| AH05 | yes | 1 | 9.1 | 1170.9 |
| AH06 | yes | 1 | 11.0 | 1174.7 |
| AH07 | yes | 1 | 9.8 | 1200.4 |
| AH08 | yes | 1 | 13.8 | 1114.3 |
| AH09 | yes | 1 | 11.3 | 1196.0 |
| AH10 | yes | 1 | 9.2 | 1291.9 |
| AH11 | yes | 1 | 8.4 | 8.2 |
| AH12 | yes | 1 | 16.5 | 1241.7 |
