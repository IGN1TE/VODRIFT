# Publishing queue and TikTok integration

## Approval-first workflow
New queue entries are always created with `pending_approval`. A user must explicitly approve an entry before it can enter the publishing state. Rejected clips cannot be published. The desktop Publishing page supports choosing two rendered MP4s and assigning them to two daily local-time slots.

The default slot values are 12:00 and 18:00 UTC. Set an IANA timezone such as `America/St_Johns` and adjust the times to the creator's preferred schedule. Windows timezone data is supplied by the `tzdata` dependency.

## TikTok Content Posting API
The client implements the direct-post video initialization, file upload and publish-status lookup endpoints. It queries creator information first and checks that the requested privacy level is one of the creator's returned options. It will refuse to submit a clip unless the queue item is approved.

Prerequisites:
1. Register an app in TikTok for Developers.
2. Add the Content Posting API product and enable Direct Post.
3. Obtain approval for the `video.publish` scope.
4. Have the creator authorize the app.
5. Store the resulting user access token in the OS credential store (the helper functions are provided in `app/integrations/tiktok/client.py`).

TikTok documentation:
- [Direct Post API reference](https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post)
- [Direct Post getting started](https://developers.tiktok.com/docs/en/content-posting-api-get-started)

TikTok states that unaudited clients are restricted to private visibility. The app must use the privacy options returned by the creator-info endpoint and honor the creator's choice.

## Current gaps
- The TikTok API client and credential-store helpers exist, but an in-app TikTok OAuth authorization/token refresh flow is not implemented.
- The desktop queue can schedule and approve two clips, but it does not yet run an unattended background scheduler.
- Publishing status must be reconciled by calling the status endpoint; queue entries remain in `publishing` until that status is checked.
- No live TikTok account has been connected or used for an end-to-end post test.
- Developer-app approval and scope availability are external prerequisites and cannot be assumed.

VODRIFT does not ask users to paste account passwords, and it must not publish without an explicit approval action.
