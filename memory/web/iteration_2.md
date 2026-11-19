# Web iteration 2 — Phase 7
- Routes added: /summaries (?kind=&id=), /analytics (range + scope filters). Nav items "Summaries", "Analytics" (all managers).
- Custom-range fix: hooks.js `useFilters.set` reads window.location.search inside the setter (RR v7 functional setSearchParams receives render-time params, which are stale on rapid consecutive calls).
- Components: NeedsAttention (exports linkTo), AlertDialog (ALERT_STATUS_TONE), NotificationPrefsDialog, CustomerInsights, PredictionPanel.
- AI-gated UI hides itself when company.ai_features.<key> === false or API returns 403: assistant, customer_insights, analytics_insights. Prediction shows backend message.
- recharts (already in package.json) used with hex series colours; axis ticks use currentColor so they follow light/dark.
- Analytics route efficiency: backend returns {planned_route_km, actual_gps_km} or null + route_note; card shows the note when null.
- No backend changes.
