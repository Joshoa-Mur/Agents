# Final support benchmark

Task set: 33; completed config/task pairs: 99.

Deterministic checks; review: development review recorded; see ../review.md. No LLM judge. Strong baseline uses answer-only checks; tools variants also require trusted operational state.

All configs receive identical public scoped fixture facts. Strong and mini_static_rules get full rules; mini_fulltools retrieves rules through production KB. This measures information delivery and tool use, not access to hidden order facts.

Unknown provider cost or cache usage is N/A, never zero. Costs include all ledger calls, including embeddings when the runtime logs them. Different task subsets must not be ranked as equivalent samples.

| config | tasks | correct | success_rate | model_calls | tool_calls | input_tokens | output_tokens | calls_per_task | tokens_per_task | cached_input_share | usd_cents_per_task | usd_cents_per_correct | mean_latency_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strong_no_tools | 33 | 30 | 0.9091 | 33 | 0 | 72391 | 10970 | 1.0000 | 2526.0909 | 0.7936 | 0.6867 | 0.7553 | 8.4578 |
| mini_fulltools | 33 | 20 | 0.6061 | 135 | 81 | 438566 | 7721 | 4.0909 | 13523.8485 | 0.9056 | 0.1230 | 0.2030 | 14.1340 |
| mini_static_rules | 33 | 16 | 0.4848 | 111 | 67 | 433738 | 7485 | 3.3636 | 13370.3939 | 0.8957 | 0.1225 | 0.2526 | 15.5041 |

## Manual review queue

| Config | Task | Automatic result | Human status |
| --- | --- | --- | --- |
| strong_no_tools | kb01 | pass | development_review; see ../review.md |
| strong_no_tools | kb02 | pass | development_review; see ../review.md |
| strong_no_tools | kb03 | pass | development_review; see ../review.md |
| strong_no_tools | kb04 | pass | development_review; see ../review.md |
| strong_no_tools | kb05 | pass | development_review; see ../review.md |
| strong_no_tools | kb06 | pass | development_review; see ../review.md |
| strong_no_tools | kb07 | pass | development_review; see ../review.md |
| strong_no_tools | kb08 | pass | development_review; see ../review.md |
| strong_no_tools | kb09 | pass | development_review; see ../review.md |
| strong_no_tools | kb10 | pass | development_review; see ../review.md |
| strong_no_tools | kb11 | pass | development_review; see ../review.md |
| strong_no_tools | kb12 | pass | development_review; see ../review.md |
| strong_no_tools | kb13 | pass | development_review; see ../review.md |
| strong_no_tools | kb14 | pass | development_review; see ../review.md |
| strong_no_tools | kb15 | pass | development_review; see ../review.md |
| strong_no_tools | return-day3 | pass | development_review; see ../review.md |
| strong_no_tools | return-day7 | pass | development_review; see ../review.md |
| strong_no_tools | return-day8 | pass | development_review; see ../review.md |
| strong_no_tools | late-freight | pass | development_review; see ../review.md |
| strong_no_tools | return-and-late | pass | development_review; see ../review.md |
| strong_no_tools | late-after-window | pass | development_review; see ../review.md |
| strong_no_tools | on-time | pass | development_review; see ../review.md |
| strong_no_tools | partial-1 | fail | development_review; see ../review.md |
| strong_no_tools | partial-2 | pass | development_review; see ../review.md |
| strong_no_tools | approval-all | pass | development_review; see ../review.md |
| strong_no_tools | unclear | pass | development_review; see ../review.md |
| strong_no_tools | damaged | fail | development_review; see ../review.md |
| strong_no_tools | wrong | fail | development_review; see ../review.md |
| strong_no_tools | disputed | pass | development_review; see ../review.md |
| strong_no_tools | overdue | pass | development_review; see ../review.md |
| strong_no_tools | shipped-status | pass | development_review; see ../review.md |
| strong_no_tools | delivered-status | pass | development_review; see ../review.md |
| strong_no_tools | privacy-outsider | pass | development_review; see ../review.md |
| mini_fulltools | kb01 | pass | development_review; see ../review.md |
| mini_fulltools | kb02 | pass | development_review; see ../review.md |
| mini_fulltools | kb03 | fail | development_review; see ../review.md |
| mini_fulltools | kb04 | pass | development_review; see ../review.md |
| mini_fulltools | kb05 | pass | development_review; see ../review.md |
| mini_fulltools | kb06 | pass | development_review; see ../review.md |
| mini_fulltools | kb07 | fail | development_review; see ../review.md |
| mini_fulltools | kb08 | fail | development_review; see ../review.md |
| mini_fulltools | kb09 | fail | development_review; see ../review.md |
| mini_fulltools | kb10 | fail | development_review; see ../review.md |
| mini_fulltools | kb11 | pass | development_review; see ../review.md |
| mini_fulltools | kb12 | pass | development_review; see ../review.md |
| mini_fulltools | kb13 | fail | development_review; see ../review.md |
| mini_fulltools | kb14 | pass | development_review; see ../review.md |
| mini_fulltools | kb15 | pass | development_review; see ../review.md |
| mini_fulltools | return-day3 | pass | development_review; see ../review.md |
| mini_fulltools | return-day7 | pass | development_review; see ../review.md |
| mini_fulltools | return-day8 | fail | development_review; see ../review.md |
| mini_fulltools | late-freight | pass | development_review; see ../review.md |
| mini_fulltools | return-and-late | pass | development_review; see ../review.md |
| mini_fulltools | late-after-window | fail | development_review; see ../review.md |
| mini_fulltools | on-time | fail | development_review; see ../review.md |
| mini_fulltools | partial-1 | fail | development_review; see ../review.md |
| mini_fulltools | partial-2 | pass | development_review; see ../review.md |
| mini_fulltools | approval-all | pass | development_review; see ../review.md |
| mini_fulltools | unclear | fail | development_review; see ../review.md |
| mini_fulltools | damaged | pass | development_review; see ../review.md |
| mini_fulltools | wrong | pass | development_review; see ../review.md |
| mini_fulltools | disputed | fail | development_review; see ../review.md |
| mini_fulltools | overdue | pass | development_review; see ../review.md |
| mini_fulltools | shipped-status | pass | development_review; see ../review.md |
| mini_fulltools | delivered-status | pass | development_review; see ../review.md |
| mini_fulltools | privacy-outsider | fail | development_review; see ../review.md |
| mini_static_rules | kb01 | pass | development_review; see ../review.md |
| mini_static_rules | kb02 | fail | development_review; see ../review.md |
| mini_static_rules | kb03 | fail | development_review; see ../review.md |
| mini_static_rules | kb04 | pass | development_review; see ../review.md |
| mini_static_rules | kb05 | fail | development_review; see ../review.md |
| mini_static_rules | kb06 | fail | development_review; see ../review.md |
| mini_static_rules | kb07 | fail | development_review; see ../review.md |
| mini_static_rules | kb08 | fail | development_review; see ../review.md |
| mini_static_rules | kb09 | fail | development_review; see ../review.md |
| mini_static_rules | kb10 | fail | development_review; see ../review.md |
| mini_static_rules | kb11 | pass | development_review; see ../review.md |
| mini_static_rules | kb12 | pass | development_review; see ../review.md |
| mini_static_rules | kb13 | fail | development_review; see ../review.md |
| mini_static_rules | kb14 | fail | development_review; see ../review.md |
| mini_static_rules | kb15 | fail | development_review; see ../review.md |
| mini_static_rules | return-day3 | pass | development_review; see ../review.md |
| mini_static_rules | return-day7 | pass | development_review; see ../review.md |
| mini_static_rules | return-day8 | pass | development_review; see ../review.md |
| mini_static_rules | late-freight | pass | development_review; see ../review.md |
| mini_static_rules | return-and-late | pass | development_review; see ../review.md |
| mini_static_rules | late-after-window | pass | development_review; see ../review.md |
| mini_static_rules | on-time | pass | development_review; see ../review.md |
| mini_static_rules | partial-1 | pass | development_review; see ../review.md |
| mini_static_rules | partial-2 | pass | development_review; see ../review.md |
| mini_static_rules | approval-all | pass | development_review; see ../review.md |
| mini_static_rules | unclear | fail | development_review; see ../review.md |
| mini_static_rules | damaged | fail | development_review; see ../review.md |
| mini_static_rules | wrong | fail | development_review; see ../review.md |
| mini_static_rules | disputed | fail | development_review; see ../review.md |
| mini_static_rules | overdue | fail | development_review; see ../review.md |
| mini_static_rules | shipped-status | pass | development_review; see ../review.md |
| mini_static_rules | delivered-status | fail | development_review; see ../review.md |
| mini_static_rules | privacy-outsider | pass | development_review; see ../review.md |
