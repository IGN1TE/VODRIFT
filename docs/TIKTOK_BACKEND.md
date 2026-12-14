# VODRIFT hosted TikTok authorization

Status: development foundation only; not a deployed or approved OAuth service.

## Goal
Creators connect their own TikTok account without supplying a developer key or secret.
Keep app credentials and creator OAuth tokens on the server. Keep media processing on the Windows PC.

## Architecture decision
Use TikTok's documented desktop PKCE flow with an IPv4 loopback callback. The
Railway backend issues a short-lived grant bound to a desktop pairing session.
The desktop validates the callback and hands the code and state to the server.
Only the server exchanges codes, stores tokens, refreshes them and invokes the
creator info, posting initialization and status APIs. A later desktop integration
can send the actual approved video directly to the provider's signed upload URL.

A public app secret embedded in the executable is not acceptable. A web-login
redirect is an alternative, but would require new callback routing and a
separate browser-to-desktop handoff. Reusing desktop PKCE minimizes changes.

## Implemented in this branch
- OAuth URL generation, random state and verifier, hex SHA-256 challenge.
- Strict registered IPv4 loopback URI format and five-minute grant expiration.
- Single-use authorization code exchange with state checks.
- Required video.publish scope, token lifetime and account identity validation.
- Sanitized provider error messages and refresh-token rotation handling.
- Offline regression tests using synthetic token responses.
- Fernet-encrypted SQLite token vault with hashed opaque session handles, 30-day absolute session limit, account-bound refresh, transactional refresh rotation and local session deletion.
- Independent backend-only CI; no cryptography dependency added to Windows packaging.

- Restricted staging HTTP API, encrypted persistent pairing grants, atomic one-time consumption, bounded requests and global issuance rate limit. Only approved pilot users with a separately provisioned random key may initiate login. Access key must never be embedded in desktop packages.
- Single-worker, non-root backend Dockerfile, using the backend directory as its build context.

- Desktop-side HTTPS transport and one-shot loopback client, rejecting non-TikTok authorization URLs and storing only origin-scoped opaque hosted session handles in the OS credential store. Not wired into the existing desktop UI or publisher.

## Required before any public endpoint
- Replace the staging pilot key with per-device authenticated onboarding and abuse controls suitable for public users. Add edge request limits, security review and load tests.
- Provision the staging persistent volume and encryption key; implement remote revoke/disconnect, expired-row cleanup, key rotation, retention/deletion policy and secure backup. The SQLite vault is deliberately single-replica; migrate to a scalable transactional store before multi-replica production use.
- Provider API proxy with strict route/parameter allowlist and creator-scoped access.
- Per-post review and consent, creator identity, visibility, captions, interaction
  settings, commercial-content disclosures and platform usage policies.
- HTTPS, security review, non-sensitive request logging, readiness and health checks,
  controlled staging deployment, resource limits and verified tests.
- Integrate desktop without copying any app secret or refresh token to the client.

## Railway
A private VODRIFT project with staging environment was created. No service, public
domain, compute or credential-bearing resources have been deployed in this milestone.
Use Railway variables/secret management, not source or chat, for real credentials.
Use a separate backend build context so desktop packaging stays independent.

## External release gates
Register the desktop app in TikTok Developer Portal, configure
http://127.0.0.1:*/callback/ and obtain the relevant scopes. Public Direct Post
requires review/audit; unaudited clients are restricted to private visibility.
TikTok also requires a genuine public-facing creator sharing product, not a
private/team-only posting utility. Approval is not guaranteed. Manual export
remains available independently. No real credentials or creator videos were
used for these tests.

Official references:
- https://developers.tiktok.com/docs/en/login-kit-desktop
- https://developers.tiktok.com/docs/en/login-kit-manage-user-access-tokens
- https://developers.tiktok.com/docs/en/content-sharing-guidelines
