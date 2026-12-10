# Twitch connection setup

VODRIFT uses Twitch's official Helix API and the PKCE-enhanced Authorization Code flow for a desktop/public client.

## Register a Twitch application
1. Open the Twitch Developer Console: https://dev.twitch.tv/console/apps
2. Register a new application.
3. Set OAuth Redirect URL to exactly: http://localhost:17563
4. Choose the application category appropriate for your use and set Client Type to **Public**.
5. Copy the Client ID into VODRIFT's Twitch page. A client secret is not needed for this PKCE public-client flow and must never be embedded in the desktop app.

## Connect
1. Launch VODRIFT and open Twitch.
2. Paste the Client ID and choose Connect Twitch.
3. Approve the requested Twitch permission in the browser.
4. Return to VODRIFT and select Refresh VODs.
5. Select one or more archived VODs and add their references to your library.

Tokens are stored using the operating system credential store through Python keyring. On Windows this uses the Windows credential backend. Disconnect removes the saved VODRIFT Twitch credentials.

## Important VOD download limitation
The Twitch Helix Get Videos endpoint returns VOD metadata and the Twitch watch URL; it is not a general-purpose VOD file download API. VODRIFT therefore imports Twitch VOD references, not video bytes. To edit a Twitch archive, obtain a local recording through Twitch's supported creator download/export options, then import that file into VODRIFT. The clipping engine only processes local files.

## Troubleshooting
- Ensure the redirect URL matches exactly, including port 17563.
- If the callback port is already in use, close the other app using it and retry.
- If the browser authorization succeeds but the app cannot connect, check local firewall/security software.
- If the token expires, VODRIFT attempts to refresh it; if refresh fails, disconnect and reconnect.
