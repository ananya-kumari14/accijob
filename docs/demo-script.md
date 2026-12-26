# Demo Video Script (~2 min 45 sec)

- **0:00–0:20 — Live Match First:** Open `/` without logging in. Point out the simulated `IND vs AUS` match, Barlow Condensed scoreboard, `Live` badge, and live delivery cadence (~2.5s).
- **0:20–0:45 — Live Updates & Current Over:** Show the Current Over strip handling wides/no-balls without consuming legal slots, Match Pulse momentum bars, and Ball-by-Ball feed.
- **0:45–1:10 — Smart Reconnect:** Stop the backend briefly (or throttle offline in DevTools). Highlight that the last valid score persists with `Reconnecting…` / `Offline`. Restore connectivity and show `"Back live · N deliveries recovered"`.
- **1:10–1:30 — Prediction Arena & Leaderboard:** Sign in, pick a bucket (`0-5`, `6-10`, `11+`), show it locking on the first delivery (even wide/no-ball), reveal real community sentiment post-lock, and check the derived leaderboard.
- **1:30–1:50 — MatchLens AI:** Ask `"Who is the top scorer?"`, expand **View match evidence** showing `asOfSeq`, then ask `"What is the bowling speed?"` to demonstrate honest refusal.
- **1:50–2:05 — Fan Stand Moderation & Rate Limit:** Send a cricket message with a delivery tag, show respectful `422` moderation blocking (or `429` after 5 attempts in 10s).
- **2:05–2:25 — Bonus Highlight:** Show offline **Pocket Scorecard** reload or admin-only **Match Control** (`/admin/control`) displaying real process-local telemetry.
- **2:25–2:45 — Architecture & Evidence:** Flash the 109/109 pytest output and 50/100-client WebSocket benchmark summary (`max 7.58ms` at 50 clients, `0` missing/dup/OOO).
