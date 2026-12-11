# Publishing queue and TikTok integration

## Everyday streamer workflow (no developer accounts)
You do **not** need a Twitch or TikTok developer account to use VODRIFT's local clipping and export workflow. Import a recording you already have access to, find and render highlights, review/approve them in VODRIFT, then upload the finished MP4s to TikTok yourself. VODRIFT prepares the videos; the creator controls the final upload and publishing inside TikTok. This is the default path and does not require platform API credentials.

The direct TikTok API integration below is an optional advanced feature. The current desktop implementation requires a TikTok developer app and approved `video.publish` access. Until VODRIFT provides a centrally managed, approved publishing integration, ordinary streamers should leave the TikTok developer credential fields and automatic publishing disabled. Do not ask streamers to create developer apps just to use clipping.

## Approval-first workflow
New queue entries are always created with `pending_approval`. A user must explicitly approve an entry before it can enter the publishing state. Rejected clips cannot be published. The desktop Publishing page supports choosing two rendered MP4s and assigning them to two daily local-time slots. Its **Export approved clips for TikTok** action copies approved queue items to a user-selected folder, opens that folder, and leaves source files and approval states unchanged. This is the recommended no-developer-account workflow.

The default slot values are 12:00 and 18:00 UTC. Set an IANA timezone such as `America/St_Johns` and adjust the times to the creator's preferred schedule. Windows timezone data is supplied by the `tzdata` dependency.

## Optional: TikTok Content Posting API (advanced app-owner setup)
The client implements the direct-post video initialization, file upload and publish-status lookup endpoints. It queries creator information first and checks that the requested privacy level is one of the creator's returned options. It will refuse to submit a clip unless the queue item is approved.

Prerequisites for the VODRIFT integration maintainer (not an ordinary streamer):
1. Register an app in TikTok for Developers.
2. Add the Content Posting API product and enable Direct Post.
3. Obtain approval for the `video.publish` scope.
4. Add the Login Kit product and register a desktop redirect URI such as `http://127.0.0.1:*/callback/` (TikTok supports a wildcard loopback port for desktop apps).
5. In VODRIFT → Publishing, enter the app's Client Key and Client Secret and choose **Connect TikTok**. VODRIFT opens TikTok in the browser and receives the authorization response through a temporary loopback-only callback server.
6. VODRIFT uses desktop PKCE (hex-encoded SHA-256 challenge), validates the callback state, exchanges the authorization code, and stores the access token, rotating refresh token, and app secret in the operating-system credential store.

Security note: VODRIFT stores the user-entered Client Secret and token bundle in the local OS credential store (Windows Credential Manager on Windows). This protects them from plain-text settings files, but a desktop machine is not a trusted server boundary: a user or malware running as that user may still access credentials. TikTok's production guidance recommends keeping the app secret and refresh token server-side. A distributed multi-user production service should use a backend token broker rather than ship a shared app secret in the desktop client.

TikTok documentation:
- [Direct Post API reference](https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post)
- [Direct Post getting started](https://developers.tiktok.com/docs/en/content-posting-api-get-started)

TikTok states that unaudited clients are restricted to private visibility. The app must use the privacy options returned by the creator-info endpoint and honor the creator's choice.

## Current gaps
- OAuth and refresh-token rotation are implemented but still need a real authorized-account smoke test on Windows.
- The client refreshes access tokens when needed and persists TikTok's newly rotated refresh token before using it again.
- The desktop Publishing page now has an opt-in automatic submission switch. When enabled, VODRIFT checks every 60 seconds while the app is open, uses the creator's currently selected privacy level, submits only approved clips whose scheduled time has arrived, and reconciles TikTok publish IDs. The switch defaults off. VODRIFT must remain open and connected for scheduled submissions; this is not a Windows service or cloud scheduler.
- The background check reconciles outstanding TikTok publish IDs; entries remain in `publishing` until TikTok reports completion or failure.
- An approved item is atomically moved to `publishing` before network requests, preventing concurrent scheduler passes or multiple app instances from claiming it twice.
- No live TikTok account has been connected or used for an end-to-end post test.
- Developer-app approval and scope availability are external prerequisites and cannot be assumed. Do not make this a prerequisite for local clipping, rendering, queueing, or manual TikTok uploads.

VODRIFT does not ask users to paste account passwords, and it must not publish without an explicit approval action.
