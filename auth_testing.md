# Auth testing (FieldPilot AI)
- JWT Bearer auth, server-side sessions in `sessions` collection (sid in JWT). Logout/deactivate/reset delete sessions -> old token 401.
- Login: POST /api/auth/login {email,password}; demo: POST /api/auth/demo-login {role}. Credentials in /app/memory/test_credentials.md.
- Passwords bcrypt ($2b$) in users.password_hash; never returned by API.
- Web preview stores token in AsyncStorage(localStorage) key `auth_token` (JSON-encoded string). To seed: localStorage.setItem('auth_token', JSON.stringify(TOKEN)).
- Google (Emergent-managed): POST /api/auth/google {session_id}; unknown email -> 404 "No account found for this Google email. Ask your admin to invite you."; cannot be completed by automation without a real Google login.
- Users with must_change_password get 403 "Set a new password to continue" on all APIs except /auth/me, /auth/change-password, /auth/logout.
