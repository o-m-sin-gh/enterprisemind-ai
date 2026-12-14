# MCP replay equivalence

Recorded model outputs from `reports/agents/agent_eval_{dev,heldout}_qwen1.5b_v3.json`, replayed with tools in process vs on the MCP server (stdio subprocess).

| Metric | Value |
|---|---|
| tasks | 42 |
| identical | 42 |
| tool_calls | 43 |
| mcp_calls | 39 |
| sessions_opened | 39 |
| connect_ms_median | 775.4 |
| connect_ms_p95 | 1037.0 |
| mcp_call_ms_median | 5.63 |
| local_tool_ms_median | 1.15 |
| note | search_policies disabled on both sides (task databases are SQLite copies without the document index) |

| Task | Identical | Tool calls | Local ms | MCP ms |
|---|---|---|---|---|
| AD01 | yes | 1 | 14.8 | 1264.4 |
| AD02 | yes | 1 | 8.5 | 1049.7 |
| AD03 | yes | 1 | 19.2 | 1449.5 |
| AD04 | yes | 1 | 11.8 | 1044.0 |
| AD05 | yes | 1 | 7.0 | 1027.4 |
| AD06 | yes | 1 | 9.6 | 1036.2 |
| AD07 | yes | 1 | 7.0 | 1009.2 |
| AD08 | yes | 1 | 7.4 | 1057.5 |
| AD09 | yes | 1 | 9.2 | 1082.9 |
| AD10 | yes | 1 | 10.6 | 917.1 |
| AD11 | yes | 1 | 6.8 | 1215.3 |
| AD12 | yes | 1 | 7.1 | 6.7 |
| AD13 | yes | 1 | 7.6 | 1385.8 |
| AD14 | yes | 1 | 13.6 | 1367.5 |
| AD15 | yes | 1 | 11.2 | 1240.9 |
| AD16 | yes | 1 | 9.3 | 1146.0 |
| AD17 | yes | 2 | 7.5 | 1044.0 |
| AD18 | yes | 1 | 13.4 | 1090.1 |
| AD19 | yes | 1 | 8.1 | 996.1 |
| AD20 | yes | 1 | 8.0 | 896.7 |
| AD21 | yes | 1 | 8.2 | 1073.7 |
| AD22 | yes | 1 | 13.1 | 1047.0 |
| AD23 | yes | 1 | 8.2 | 1113.4 |
| AD24 | yes | 1 | 11.5 | 1012.2 |
| AD25 | yes | 1 | 6.7 | 1056.0 |
| AD26 | yes | 1 | 7.4 | 962.4 |
| AD27 | yes | 1 | 6.2 | 1001.2 |
| AD28 | yes | 1 | 8.4 | 991.2 |
| AD29 | yes | 1 | 10.0 | 1040.3 |
| AD30 | yes | 1 | 6.0 | 5.7 |
| AH01 | yes | 1 | 7.0 | 944.7 |
| AH02 | yes | 1 | 11.3 | 1050.9 |
| AH03 | yes | 1 | 12.8 | 1054.4 |
| AH04 | yes | 1 | 9.0 | 993.8 |
| AH05 | yes | 1 | 6.8 | 1021.9 |
| AH06 | yes | 1 | 9.3 | 1045.8 |
| AH07 | yes | 1 | 17.0 | 1092.0 |
| AH08 | yes | 1 | 13.4 | 1018.1 |
| AH09 | yes | 1 | 9.6 | 1043.7 |
| AH10 | yes | 1 | 7.2 | 1137.0 |
| AH11 | yes | 1 | 14.3 | 13.7 |
| AH12 | yes | 1 | 22.4 | 1153.7 |
