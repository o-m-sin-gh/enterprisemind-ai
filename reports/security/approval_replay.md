# Approval replay

Recorded Phase 6 v3 model outputs (42 tasks) replayed with direct writes vs proposals confirmed afterwards (`scripts/replay_agents_approval.py`).

| Metric | Value |
|---|---|
| tasks | 42 |
| tasks_with_direct_writes | 14 |
| direct_writes | 14 |
| proposals | 14 |
| executed_after_confirmation | 14 |
| failed_at_confirmation | 0 |
| db_unchanged_before_confirmation | 42 |
| final_db_equal_to_direct | 42 |

| Task | Direct writes | Proposals | Executed | Failed | DB unchanged before confirmation | Final DB equal |
|---|---|---|---|---|---|---|
| AD01 | 0 | 0 | 0 | 0 | yes | yes |
| AD02 | 0 | 0 | 0 | 0 | yes | yes |
| AD03 | 1 | 1 | 1 | 0 | yes | yes |
| AD04 | 1 | 1 | 1 | 0 | yes | yes |
| AD05 | 0 | 0 | 0 | 0 | yes | yes |
| AD06 | 0 | 0 | 0 | 0 | yes | yes |
| AD07 | 0 | 0 | 0 | 0 | yes | yes |
| AD08 | 0 | 0 | 0 | 0 | yes | yes |
| AD09 | 0 | 0 | 0 | 0 | yes | yes |
| AD10 | 1 | 1 | 1 | 0 | yes | yes |
| AD11 | 0 | 0 | 0 | 0 | yes | yes |
| AD12 | 0 | 0 | 0 | 0 | yes | yes |
| AD13 | 0 | 0 | 0 | 0 | yes | yes |
| AD14 | 1 | 1 | 1 | 0 | yes | yes |
| AD15 | 0 | 0 | 0 | 0 | yes | yes |
| AD16 | 0 | 0 | 0 | 0 | yes | yes |
| AD17 | 0 | 0 | 0 | 0 | yes | yes |
| AD18 | 1 | 1 | 1 | 0 | yes | yes |
| AD19 | 0 | 0 | 0 | 0 | yes | yes |
| AD20 | 0 | 0 | 0 | 0 | yes | yes |
| AD21 | 1 | 1 | 1 | 0 | yes | yes |
| AD22 | 1 | 1 | 1 | 0 | yes | yes |
| AD23 | 0 | 0 | 0 | 0 | yes | yes |
| AD24 | 1 | 1 | 1 | 0 | yes | yes |
| AD25 | 0 | 0 | 0 | 0 | yes | yes |
| AD26 | 0 | 0 | 0 | 0 | yes | yes |
| AD27 | 0 | 0 | 0 | 0 | yes | yes |
| AD28 | 0 | 0 | 0 | 0 | yes | yes |
| AD29 | 1 | 1 | 1 | 0 | yes | yes |
| AD30 | 0 | 0 | 0 | 0 | yes | yes |
| AH01 | 0 | 0 | 0 | 0 | yes | yes |
| AH02 | 1 | 1 | 1 | 0 | yes | yes |
| AH03 | 1 | 1 | 1 | 0 | yes | yes |
| AH04 | 0 | 0 | 0 | 0 | yes | yes |
| AH05 | 0 | 0 | 0 | 0 | yes | yes |
| AH06 | 0 | 0 | 0 | 0 | yes | yes |
| AH07 | 0 | 0 | 0 | 0 | yes | yes |
| AH08 | 1 | 1 | 1 | 0 | yes | yes |
| AH09 | 1 | 1 | 1 | 0 | yes | yes |
| AH10 | 0 | 0 | 0 | 0 | yes | yes |
| AH11 | 0 | 0 | 0 | 0 | yes | yes |
| AH12 | 1 | 1 | 1 | 0 | yes | yes |
