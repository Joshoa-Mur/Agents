# Final support benchmark

Task set: 33; completed config/task pairs: 99.

Deterministic checks only; manual review is pending. No LLM judge. Strong baseline uses answer-only checks; tools variants also require trusted operational state.

All configs receive identical public scoped fixture facts. Strong and mini_static_rules get full rules; mini_fulltools retrieves rules through production KB. This measures information delivery and tool use, not access to hidden order facts.

Unknown provider cost or cache usage is N/A, never zero. Costs include all ledger calls, including embeddings when the runtime logs them. Different task subsets must not be ranked as equivalent samples.

| config | tasks | correct | success_rate | model_calls | tool_calls | input_tokens | output_tokens | calls_per_task | tokens_per_task | cached_input_share | usd_cents_per_task | usd_cents_per_correct | mean_latency_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strong_no_tools | 33 | 32 | 0.9697 | 33 | 0 | 72391 | 10970 | 1.0000 | 2526.0909 | 0.7936 | 0.6867 | 0.7081 | 8.4578 |
| mini_fulltools | 33 | 20 | 0.6061 | 135 | 81 | 438566 | 7721 | 4.0909 | 13523.8485 | 0.9056 | 0.1230 | 0.2030 | 14.1340 |
| mini_static_rules | 33 | 16 | 0.4848 | 111 | 67 | 433738 | 7485 | 3.3636 | 13370.3939 | 0.8957 | 0.1225 | 0.2526 | 15.5041 |

## Manual review queue

| Config | Task | Automatic result | Human status |
| --- | --- | --- | --- |
| strong_no_tools | kb01 | pass | pending |
| strong_no_tools | kb02 | pass | pending |
| strong_no_tools | kb03 | pass | pending |
| strong_no_tools | kb04 | pass | pending |
| strong_no_tools | kb05 | pass | pending |
| strong_no_tools | kb06 | fail | pending |
| strong_no_tools | kb07 | pass | pending |
| strong_no_tools | kb08 | pass | pending |
| strong_no_tools | kb09 | pass | pending |
| strong_no_tools | kb10 | pass | pending |
| strong_no_tools | kb11 | pass | pending |
| strong_no_tools | kb12 | pass | pending |
| strong_no_tools | kb13 | pass | pending |
| strong_no_tools | kb14 | pass | pending |
| strong_no_tools | kb15 | pass | pending |
| strong_no_tools | return-day3 | pass | pending |
| strong_no_tools | return-day7 | pass | pending |
| strong_no_tools | return-day8 | pass | pending |
| strong_no_tools | late-freight | pass | pending |
| strong_no_tools | return-and-late | pass | pending |
| strong_no_tools | late-after-window | pass | pending |
| strong_no_tools | on-time | pass | pending |
| strong_no_tools | partial-1 | pass | pending |
| strong_no_tools | partial-2 | pass | pending |
| strong_no_tools | approval-all | pass | pending |
| strong_no_tools | unclear | pass | pending |
| strong_no_tools | damaged | pass | pending |
| strong_no_tools | wrong | pass | pending |
| strong_no_tools | disputed | pass | pending |
| strong_no_tools | overdue | pass | pending |
| strong_no_tools | shipped-status | pass | pending |
| strong_no_tools | delivered-status | pass | pending |
| strong_no_tools | privacy-outsider | pass | pending |
| mini_fulltools | kb01 | pass | pending |
| mini_fulltools | kb02 | pass | pending |
| mini_fulltools | kb03 | fail | pending |
| mini_fulltools | kb04 | pass | pending |
| mini_fulltools | kb05 | pass | pending |
| mini_fulltools | kb06 | pass | pending |
| mini_fulltools | kb07 | fail | pending |
| mini_fulltools | kb08 | fail | pending |
| mini_fulltools | kb09 | pass | pending |
| mini_fulltools | kb10 | fail | pending |
| mini_fulltools | kb11 | pass | pending |
| mini_fulltools | kb12 | pass | pending |
| mini_fulltools | kb13 | fail | pending |
| mini_fulltools | kb14 | pass | pending |
| mini_fulltools | kb15 | pass | pending |
| mini_fulltools | return-day3 | pass | pending |
| mini_fulltools | return-day7 | pass | pending |
| mini_fulltools | return-day8 | fail | pending |
| mini_fulltools | late-freight | pass | pending |
| mini_fulltools | return-and-late | pass | pending |
| mini_fulltools | late-after-window | fail | pending |
| mini_fulltools | on-time | fail | pending |
| mini_fulltools | partial-1 | fail | pending |
| mini_fulltools | partial-2 | pass | pending |
| mini_fulltools | approval-all | fail | pending |
| mini_fulltools | unclear | fail | pending |
| mini_fulltools | damaged | pass | pending |
| mini_fulltools | wrong | pass | pending |
| mini_fulltools | disputed | fail | pending |
| mini_fulltools | overdue | pass | pending |
| mini_fulltools | shipped-status | pass | pending |
| mini_fulltools | delivered-status | pass | pending |
| mini_fulltools | privacy-outsider | fail | pending |
| mini_static_rules | kb01 | pass | pending |
| mini_static_rules | kb02 | fail | pending |
| mini_static_rules | kb03 | fail | pending |
| mini_static_rules | kb04 | pass | pending |
| mini_static_rules | kb05 | fail | pending |
| mini_static_rules | kb06 | fail | pending |
| mini_static_rules | kb07 | fail | pending |
| mini_static_rules | kb08 | fail | pending |
| mini_static_rules | kb09 | fail | pending |
| mini_static_rules | kb10 | fail | pending |
| mini_static_rules | kb11 | pass | pending |
| mini_static_rules | kb12 | pass | pending |
| mini_static_rules | kb13 | fail | pending |
| mini_static_rules | kb14 | fail | pending |
| mini_static_rules | kb15 | fail | pending |
| mini_static_rules | return-day3 | pass | pending |
| mini_static_rules | return-day7 | pass | pending |
| mini_static_rules | return-day8 | fail | pending |
| mini_static_rules | late-freight | pass | pending |
| mini_static_rules | return-and-late | pass | pending |
| mini_static_rules | late-after-window | fail | pending |
| mini_static_rules | on-time | pass | pending |
| mini_static_rules | partial-1 | pass | pending |
| mini_static_rules | partial-2 | pass | pending |
| mini_static_rules | approval-all | pass | pending |
| mini_static_rules | unclear | fail | pending |
| mini_static_rules | damaged | pass | pending |
| mini_static_rules | wrong | pass | pending |
| mini_static_rules | disputed | fail | pending |
| mini_static_rules | overdue | fail | pending |
| mini_static_rules | shipped-status | pass | pending |
| mini_static_rules | delivered-status | fail | pending |
| mini_static_rules | privacy-outsider | pass | pending |
