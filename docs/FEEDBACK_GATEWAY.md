# VODRIFT feedback gateway setup

This is a small Cloudflare Worker that accepts feedback from the desktop app and writes each submission directly to `feedback/YYYY-MM-DD/<uuid>.md` in the VODRIFT repository. The GitHub credential stays in Cloudflare; it is never shipped with VODRIFT.

## One-time maintainer setup

You need a Cloudflare account and a GitHub fine-grained personal access token.

1. Create a fine-grained token for **IGN1TE/VODRIFT** with **Contents: Read and write** permission. Do not grant access to other repositories or permissions.
2. Install Node.js, then install Wrangler: `npm install --global wrangler`.
3. From this directory, sign in: `npx wrangler login`.
4. Create the rate-limit KV namespace: `npx wrangler kv namespace create FEEDBACK_LIMITS`.
5. Copy the returned namespace ID into `wrangler.toml`, replacing `REPLACE_WITH_KV_NAMESPACE_ID`.
6. Add the GitHub token as a Cloudflare secret: `npx wrangler secret put GITHUB_TOKEN`. Paste the token when prompted; never put it in source code.
7. Deploy: `npx wrangler deploy`.
8. Copy the deployed `https://vodrift-feedback.<your-subdomain>.workers.dev` URL.
9. In VODRIFT, open **Settings**, paste the Worker URL into **Feedback service URL**, and save settings. For a public release, the maintainer should set this URL as the shipped default in `app/config.py` so friends do not have to configure it themselves.

## Protections and behavior

- The Worker validates the request type and field lengths, limits request size, and applies a per-IP limit of five successful submissions per hour using Cloudflare KV.
- The token is stored as a Cloudflare secret and only has write access to the VODRIFT repository contents.
- The desktop app sends the request on a background thread, so the UI stays responsive.
- A successful response appears inside VODRIFT; no GitHub account, browser or confirmation step is required.
- Feedback files are public in the repository. The form warns users not to submit passwords, access tokens, private links or personal information.
- Cloudflare KV rate limiting is approximate under simultaneous requests. Add a Cloudflare WAF rate-limiting rule for the Worker route if stronger abuse protection is needed.

## Test

After deploying, send a test message from VODRIFT. Confirm that a new Markdown file appears under `feedback/`. If the app reports that the service is unavailable, verify the Worker URL in Settings, the `GITHUB_TOKEN` secret, the KV namespace ID, and the token's repository Contents permission.
