"""Small Twitch Helix client for the signed-in broadcaster's VODs."""
from __future__ import annotations
import json, urllib.error, urllib.parse, urllib.request
from typing import Any
from app.integrations.twitch.auth import API_BASE, TwitchError, load_tokens, save_tokens

class TwitchClient:
    def __init__(self, client_id: str):
        self.client_id = client_id.strip()

    def _request(self, path: str, token: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        url = API_BASE + path
        if params: url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"Client-Id": self.client_id, "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise TwitchError(f"Twitch API returned HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            raise TwitchError(f"Could not contact Twitch: {exc}") from exc

    def validate(self) -> dict[str, Any]:
        access, refresh = load_tokens()
        if not access: raise TwitchError("Twitch is not connected.")
        req = urllib.request.Request("https://id.twitch.tv/oauth2/validate", headers={"Authorization":"OAuth " + access})
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return json.loads(response.read().decode())
        except Exception:
            if not refresh: raise TwitchError("Twitch session expired. Reconnect your account.")
            data = self._post_refresh(refresh)
            save_tokens(data)
            return self.validate()

    def _post_refresh(self, refresh: str) -> dict[str, Any]:
        from app.integrations.twitch.auth import TOKEN_URL
        body = urllib.parse.urlencode({"client_id":self.client_id,"grant_type":"refresh_token","refresh_token":refresh}).encode()
        req = urllib.request.Request(TOKEN_URL, data=body, headers={"Content-Type":"application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=20) as response: return json.loads(response.read().decode())
        except Exception as exc: raise TwitchError(f"Could not refresh Twitch session: {exc}") from exc

    def get_my_vods(self, limit: int = 20, *, completed_only: bool = False) -> list[dict[str, Any]]:
        identity = self.validate()
        access, _ = load_tokens()
        user_id = identity.get("user_id")
        if not user_id: raise TwitchError("Twitch did not return a broadcaster user ID.")
        results: list[dict[str, Any]] = []
        cursor = None
        while len(results) < limit:
            params = {"user_id":user_id,"first":str(min(100,limit-len(results))),"type":"archive"}
            if cursor: params["after"] = cursor
            payload = self._request("/videos", access, params)
            results.extend(payload.get("data", []))
            cursor = payload.get("pagination", {}).get("cursor")
            if not cursor or not payload.get("data"): break
        if completed_only:
            live = self._request("/streams", access, {"user_id": str(user_id)}).get("data", [])
            live_ids = {str(stream.get("id")) for stream in live}
            results = [vod for vod in results if not vod.get("stream_id") or str(vod["stream_id"]) not in live_ids]
        return results

    def verify_owned_archive(self, video_id: str) -> dict[str, Any]:
        """Verify current ownership and archive availability before acquisition."""
        if not isinstance(video_id, str) or not video_id.isascii() or not video_id.isdecimal():
            raise TwitchError("Invalid Twitch VOD ID.")
        identity = self.validate()
        access, _ = load_tokens()
        owner = identity.get("user_id")
        if not owner or not access:
            raise TwitchError("Reconnect your Twitch account.")
        records = self._request("/videos", access, {"id": video_id}).get("data", [])
        for record in records:
            if (str(record.get("id")) == video_id and str(record.get("user_id")) == str(owner)
                    and record.get("type") == "archive" and record.get("viewable") == "public"):
                if record.get("stream_id"):
                    live = self._request("/streams", access, {"user_id": str(owner)}).get("data", [])
                    if any(str(stream.get("id")) == str(record["stream_id"]) for stream in live):
                        raise TwitchError("This broadcast is still live. Download it after the stream ends.")
                return record
        raise TwitchError("This archive is not available as a public VOD owned by the connected account. Use Twitch Video Producer instead.")
