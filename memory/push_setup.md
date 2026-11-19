# Push notifications: what you need for real delivery

FieldPilot sends push notifications through the **Expo Push service**. Expo forwards them to
**Firebase Cloud Messaging (FCM)** on Android and to **Apple Push Notification service (APNs)** on iPhone.
The backend already sends them. Each phone registers itself when the user taps **Turn on notifications** on Home.

In-app notifications (the bell) work everywhere today: web, Expo Go and real builds.
Push to the phone's lock screen needs the steps below.

## Why it doesn't work in Expo Go on Android
Since Expo SDK 53, Expo Go can't receive remote push on Android. The app notices this and shows
"Push needs the installed app build (not Expo Go). In-app alerts still work." Nothing else breaks.

## Android (Firebase / FCM)
1. Go to https://console.firebase.google.com and create a project (any name, e.g. "FieldPilot").
2. In the project, click **Add app → Android**. For the package name, use exactly the `android.package` value from
   `mobile/app.json`. Download the **google-services.json** file it gives you.
3. Give us `google-services.json` (we place it in `/app/mobile` and point `android.googleServicesFile` at it in `app.json`).
4. In Firebase: **Project settings → Service accounts → Generate new private key**. This downloads a JSON key file
   (the "FCM V1 service account key").
5. That key must be uploaded to the app's Expo (EAS) project as the **FCM V1 credential**. Emergent manages the
   Expo account for you, so share the key with Emergent support (support@emergent.sh) or upload it if your
   publish flow asks for it.
6. Click **Publish** (top right), then generate an **Android build** and install it on the phone.

## iPhone (APNs)
1. You need an Apple Developer account.
2. When you generate the iOS build from the Publish flow, allow push notifications. The build sets up the APNs key
   for the app's bundle identifier (`ios.bundleIdentifier` in `app.json`).
3. Install the build (TestFlight or App Store) and tap **Turn on notifications** on Home.

## Checking it works
- Profile → **Notifications** shows the push/email switches per category.
- Admins can call `GET /api/admin/test/push-outbox?user_id=…` after switching to capture mode
  (`POST /api/admin/test/push-mode {"mode":"capture"}`). This shows exactly what would be sent, without a device.
  Switch back with `{"mode":"expo"}`.
- Dead tokens (uninstalled app, logged out) are removed automatically after the first failed send.
