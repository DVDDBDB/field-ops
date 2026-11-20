# Google Calendar setup — FieldPilot Phase 8

One-way sync of each user's FieldPilot meetings into their own Google Calendar (create / update / delete).
Uses the **company's own Google Cloud OAuth client** — not the Emergent login. Off until the env vars are set.

## 1. Google Cloud Console
1. https://console.cloud.google.com → create/select a project → **APIs & Services → Library → Google Calendar API → Enable**.
2. **OAuth consent screen**: External (or Internal for Workspace), add the scope
   `https://www.googleapis.com/auth/calendar.events`, add test users while in Testing mode (publish for everyone).
3. **Credentials → Create credentials → OAuth client ID → Web application**.
   - Authorised redirect URI: `<PUBLIC BACKEND URL>/api/integrations/google-calendar/callback`
     (the same host as `EXPO_PUBLIC_BACKEND_URL`; for production use the deployed backend URL).
4. Copy the **Client ID** and **Client secret**.

## 2. Backend env (Deployment → Secrets)
```
GOOGLE_OAUTH_CLIENT_ID=...apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=...
GOOGLE_OAUTH_REDIRECT_URI=https://<backend-host>/api/integrations/google-calendar/callback   # optional; defaults to PUBLIC_APP_URL + path
```

## 3. How it works
- Profile → Connections → **Connect Google Calendar** → `POST /api/me/google-calendar/connect` returns `auth_url`; the app opens it in the browser.
- Google redirects to the callback; the refresh token is stored **encrypted** (`calendar_links`).
- A background job runs every minute: new meetings → event created; changed meetings → event updated; cancelled / reassigned / deleted → event deleted. Event ↔ meeting mapping lives in `calendar_events`.
- **Disconnect** (`POST /api/me/google-calendar/disconnect`) revokes the token at Google and removes the mapping.
- If Google rejects the refresh token (revoked, expired, password change) the link becomes `expired` and the app shows **"Reconnect Google Calendar"**.
- Status: `GET /api/me/google-calendar` → `{configured, connected, status, message, last_sync}`.

## Human-only
Creating the OAuth client, the consent-screen verification and a real sign-in with a Google account must be done by the
company; the sync engine is covered by backend tests with an injected Calendar sender.
