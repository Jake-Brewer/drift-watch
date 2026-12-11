---
name: rebalance-review
description: Use when the advisor asks who to call, which households have drifted, or for a rebalance review.
---
1. Call list_households.
2. Call check_drift once for each household.
3. Answer with one line per household: name, the decision exactly as returned (CALL, NO CALL, NO DATA, DATA ERROR or UNKNOWN HOUSEHOLD), and the drift numbers exactly as returned. For DATA ERROR, report the reason as given; make no guess. UNKNOWN HOUSEHOLD means the id is not one of this firm's households: report it as returned and do not retry with another id.

Never calculate or change a number. Never put one household's information in another's line.
Never recommend a trade.