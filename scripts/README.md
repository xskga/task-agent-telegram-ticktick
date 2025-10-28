# Scripts Directory

Helper scripts for setup and maintenance.

## ticktick_auth.sh

Authenticates with TickTick OAuth and gets access token.

**Usage:**
```bash
./scripts/ticktick_auth.sh
```

**What it does:**
1. Loads `TICKTICK_CLIENT_ID` and `TICKTICK_CLIENT_SECRET` from `.env`
2. Exports them as environment variables (fixes special character issues)
3. Runs TickTick OAuth flow
4. Opens browser for authorization
5. Saves access token to `.env`

**Why this script is needed:**

The `npx` command doesn't automatically load `.env` files, and the Client Secret contains special characters `( ) # %` that need proper handling. This script ensures credentials are correctly exported before running OAuth.

**Troubleshooting:**

If you get "401 Unauthorized":
- Check that credentials in `.env` match TickTick Developer Portal exactly
- Verify Redirect URI is exactly: `http://localhost:8000/callback`
- Try regenerating credentials in TickTick Portal

**Note:** You only need to run this once. The access token is saved and will work until it expires (usually 30+ days).
