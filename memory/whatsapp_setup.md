# WhatsApp setup (Meta WhatsApp Cloud API) — FieldPilot Phase 8

WhatsApp is fully built but **off** until an Admin connects it. Nothing is sent until (1) the company is connected,
(2) a user opts in with a +91 number on Profile → Connections, and (3) the user turns WhatsApp on for a category in
Profile → Notifications (Urgent, Follow-ups, Alerts, Summaries only).

## 1. In Meta (business owner)
1. Create a Meta Business account and an app at https://developers.facebook.com → **Create app → Business → WhatsApp**.
2. In **WhatsApp → API Setup**, add a business phone number and verify it.
3. Note the **Phone Number ID** and the **WhatsApp Business Account (WABA) ID**.
4. Create a **System User** (Business Settings → Users → System users) with the `whatsapp_business_messaging`
   and `whatsapp_business_management` permissions and generate a **permanent access token**.
5. Create and get approved these **message templates** (category *Utility*, language *English*), each with exactly
   two body variables — `{{1}}` = title, `{{2}}` = details:

| Category in FieldPilot | Suggested template name | Body text |
|---|---|---|
| Urgent | `fp_urgent` | `Urgent visit: {{1}}. {{2}} Open FieldPilot to accept.` |
| Follow-ups | `fp_follow_up` | `Follow-up reminder: {{1}}. {{2}}` |
| Alerts | `fp_alert` | `Alert: {{1}}. {{2}} Open FieldPilot to acknowledge.` |
| Summaries | `fp_summary` | `Your FieldPilot summary: {{1}}. {{2}}` |

## 2. In FieldPilot (Admin) — Settings → Integrations → WhatsApp
`PUT /api/integrations/whatsapp`
```json
{"phone_number_id": "1234567890", "waba_id": "9876543210", "access_token": "EAAG...",
 "templates": {"urgent": "fp_urgent", "follow_ups": "fp_follow_up", "alerts": "fp_alert", "summaries": "fp_summary"},
 "language": "en"}
```
- The token is stored **encrypted** server-side and is only ever returned masked (`••••••abcd`). Omit `access_token` on later saves to keep the stored one.
- **Test connection**: `POST /api/integrations/whatsapp/test` → `{ok, message}` (reads the phone number from Meta).
- Disconnect: `DELETE /api/integrations/whatsapp`.

## 3. Per user
- `PUT /api/me/whatsapp {"phone": "+919876543210", "opt_in": true}` — must be `+91` + 10 digits starting 6–9.
- `PUT /api/me/notification-prefs {"categories": {"urgent": {"whatsapp": true}}}`.

## Delivery records
Each send is a `deliveries` row with `channel: "whatsapp"` and `status` one of `sent`, `failed`, `not_connected`,
`not_opted_in`, `no_template`; failures also store Meta's error text in `provider_info`. In-app notifications are
always kept, so a WhatsApp failure never loses a message.

## Human-only
Meta business verification, number registration, template approval and the real end-to-end send can only be done by
the business owner with their Meta account — they cannot be tested in the preview.
