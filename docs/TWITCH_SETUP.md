# Twitch connection setup

Everyday streamers do **not** need to register a Twitch developer app. Packaged VODRIFT releases are designed to include the app owner's shared public Client ID; the streamer only connects their own Twitch account in the browser. The developer-console steps below are for the VODRIFT maintainer setting up a release, not for each streamer.

VODRIFT is designed to ship with one shared Twitch **Public** application. Testers should not have to register their own developer app or paste a Client ID.

## One-time owner setup

1. Sign in to the Twitch account that will own VODRIFT's developer application and enable two-factor authentication.
2. Open the [Twitch Developer Console](https://dev.twitch.tv/console/apps) and register an application named **VODRIFT**.
3. Set OAuth Redirect URL to exactly `http://localhost:17563`.
4. Select the application category that accurately describes VODRIFT and choose **Public** as the client type.
5. Copy the generated **Client ID**. Do not create or distribute a client secret; desktop PKCE does not use one.
6. In the GitHub repository, open **Settings → Secrets and variables → Actions → New repository secret**. Name it `VODRIFT_TWITCH_CLIENT_ID` and paste the Client ID as its value.
7. Build a new VODRIFT release. The Windows build workflows inject this public identifier into the packaged app. Existing releases are not retroactively changed.

The Client ID is public by design. Never put a Twitch client secret in the desktop app, repository, or release workflow.

## For testers

1. Install the current VODRIFT release.
2. Open **Twitch** and choose **Connect Twitch**. The shared Client ID is preconfigured; no developer-console setup is required.
3. Approve the requested permission in the browser and return to VODRIFT.
4. Choose **Refresh VODs** to discover your archived broadcasts.

Tokens are stored using the operating system credential store through Python keyring. Disconnect removes the saved VODRIFT Twitch credentials.

## Development builds

A developer running VODRIFT from source can set `VODRIFT_TWITCH_CLIENT_ID` in the environment. If it is not set, the Twitch page retains the manual Client ID field for local testing.

## Important VOD access limitation

The Twitch Helix Get Videos endpoint returns VOD metadata and the Twitch watch URL; it is not a general-purpose VOD file download API. VODRIFT imports Twitch VOD references, not video bytes. To edit an archive, select its entry in VOD Library and choose **Get Twitch VOD**. Open Twitch Video Producer, download your own broadcast using its three-dot menu, then select **Attach downloaded file** for the same entry. VODRIFT checks the local file with FFprobe and preserves its Twitch title and identity on future refreshes. The clipping engine processes local files. This is a guided creator download, not an automatic full-VOD downloader; no undocumented Twitch endpoints are used.

## Experimental automatic acquisition and clip preparation

1. Connect Twitch using the shared VODRIFT Client ID.
2. On the Twitch page, select **Install FFmpeg / FFprobe** if the media tools are missing. Windows Package Manager installs the Gyan FFmpeg package after your consent; no manual PATH editing is intended.
3. Enable **Automatically download the newest completed public archive and prepare two clips (beta)** if you want unattended acquisition while VODRIFT is open. The app checks approximately every five minutes.
4. Alternatively, select an archive in VOD Library, choose **Get Twitch VOD**, then **Download and prepare clips (beta)**.
5. The experimental engine verifies the connected broadcaster owns the public archive and rejects a currently live broadcast. It downloads at up to 720p, protects free disk space and links the verified local file to the original Twitch entry.
6. The existing daily clip pipeline analyzes and renders two vertical videos if sufficient candidates are available. It assigns the next unoccupied posting day and queues clips pending explicit approval.

The direct acquisition option uses an unofficial third-party downloader and is not an official Twitch full-VOD API. Only use it when permitted by Twitch and applicable rights. Private, subscriber-restricted, deleted, expired and unsupported archives are not bypassed. If direct download fails, use Video Producer and attach the completed recording. No automatic backfill of all historical archives is attempted. Leave VODRIFT open for automatic checks and processing.

## Publishing requirements

TikTok Direct Post is an optional integration requiring a registered and approved application, user authorization for video.publish and platform-compliant per-post consent. Unaudited applications face private-posting restrictions. Do not embed a shared TikTok app secret in the Windows package. Until a secure shared-app authorization service is configured and audited, ordinary creators should export approved clips and upload manually. A successful local render or mocked API test does not establish that a public TikTok post will succeed.

## Troubleshooting

- Ensure the registered redirect URL matches exactly, including port 17563.
- If the callback port is already in use, close the other app using it and retry.
- If browser authorization succeeds but the app cannot connect, check local firewall/security software.
- If the token expires, VODRIFT attempts to refresh it; if refresh fails, disconnect and reconnect.
- If the Twitch page still asks for a Client ID, the installed build predates the shared-client configuration or the GitHub Actions secret was not configured when it was built.
