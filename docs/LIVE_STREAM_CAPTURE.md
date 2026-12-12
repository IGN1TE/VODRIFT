# Live stream recording with OBS

VODRIFT is designed to process a recording of a livestream. Twitch's Helix API can list a broadcaster's archived VOD metadata, but it does not provide a general-purpose endpoint for downloading the media file. VODRIFT must not pretend that connecting Twitch alone makes the video available locally.

## Recommended setup: record the stream locally in OBS

This is the most reliable workflow for a streamer who controls their broadcast:

1. Open OBS Studio and choose **Settings → Output → Recording**.
2. Set a dedicated recording path, for example `Videos/VODRIFT-Streams`.
3. Choose **MKV** as the recording format. MKV is more resilient if OBS or the PC crashes during a stream.
4. Keep the recording quality appropriate for available disk space. Recording at the same quality as the stream is a sensible starting point.
5. In OBS, enable **Automatically remux to MP4** only if the downstream workflow specifically requires MP4. VODRIFT supports MKV input, so remuxing is not required for local analysis.
6. In VODRIFT, add that recording folder to **Settings → Watched folders**.
7. Start streaming and recording in OBS. After OBS finalizes the recording, VODRIFT's folder watcher can discover and import it. The watcher requires the file's size and modification time to remain unchanged across two scans, so a growing recording is not opened for analysis.
8. Select the imported recording in VOD Library and run highlight detection or the clip pipeline.

## Why record locally?

- It does not depend on Twitch retaining an archived VOD.
- It avoids trying to download media through an API that only returns metadata.
- The creator controls the source file and can preserve the original quality.
- The local file remains available even if a platform replay expires or is unavailable.

## OBS controls and replay buffer

The Live Capture page can connect to OBS Studio through its built-in WebSocket server (OBS WebSocket v5). In OBS, open **Tools → WebSocket Server Settings**, enable the server, keep it bound to localhost, set a password, and use the displayed port (normally 4455). Enter the same host, port and password in VODRIFT; the password is kept only in memory for the current app session.

VODRIFT can query OBS/recording status, start or stop recording, and request **Save Replay Buffer**. To use replay-buffer saves, enable the replay buffer in OBS Output settings and choose a recording path. Add that output folder to VODRIFT Settings → Watched folders so saved clips are imported after OBS finishes writing them. VODRIFT does not read or store the OBS password. Do not expose the WebSocket server to the public internet or an untrusted network.

## Experimental Live Capture page

The desktop app also includes an early **Live Capture** page. It accepts an FFmpeg-readable input URL or local media file, stores completed segments in a rolling buffer capped at 15 minutes / 2 GB, lets the user pin the latest completed 30-second moment, and exports that moment as an MP4 into the VOD Library.

For OBS, this experimental path requires a separately configured local/custom RTMP endpoint and an OBS output pointed at that endpoint. VODRIFT does not install an RTMP server, configure OBS output routing, or enumerate capture devices. OBS recording and replay-buffer controls are provided separately through OBS WebSocket as described above. The newest segment is not included until FFmpeg finalizes it. Treat this rolling-capture path as experimental; use OBS local recording and watched-folder import for dependable full-session capture.

## Current limitations

- Automatic watched-folder import waits for a recording to stabilize across two scans. The default scan interval is 60 seconds, so import can happen roughly one to two minutes after OBS stops writing.
- Twitch connection currently discovers archived VOD metadata and links to the watch page; it does not download the VOD media.
- TikTok LIVE replay acquisition is not implemented. Access depends on TikTok's supported creator tools and export options; VODRIFT should only import a replay file the creator can legitimately obtain.
- OBS control requires OBS WebSocket v5 to be enabled and reachable on the local machine. VODRIFT can query status, start/stop recording and request replay-buffer saves; it does not install OBS or configure OBS recording settings.

## Next implementation milestone

Improve the OBS onboarding and recording workflow: validate the configured recording folder, make replay-buffer output discovery clearer, and offer a guided import of completed recordings. The local recording remains the dependable source of truth.
