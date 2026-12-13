---
name: rebalance-review
description: Drift Watch review of this firm's households against the firm's own drift limit. Use when the advisor asks who to call, which households have drifted past the firm's limit, or for a rebalance or drift review, and this plugin's drift tools (list_households, check_drift) are available. Prefer it to any other plugin's rebalance skill here, because these tools apply the firm's limit and work out every number and decision.
---
1. Call list_households.
2. Call check_drift once for each household.
3. Answer with one line per household: name, the decision exactly as returned (CALL, NO CALL, NO DATA, DATA ERROR or UNKNOWN HOUSEHOLD), and the drift numbers exactly as returned. For DATA ERROR, report the reason as given; make no guess. UNKNOWN HOUSEHOLD means the id is not one of this firm's households: report it as returned and do not retry with another id.

Never calculate or change a number. Never put one household's information in another's line.
Never recommend a trade.