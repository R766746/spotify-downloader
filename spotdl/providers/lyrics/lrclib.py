"""Fetch lyrics for matching recordings from the public LRCLIB API."""

import logging
import re
from threading import Lock
from time import monotonic, sleep
from typing import List, Optional

import requests

from spotdl.providers.lyrics.base import LyricsProvider
from spotdl.utils.formatter import slugify

logger = logging.getLogger(__name__)

_SOUNDTRACK_SUFFIX = re.compile(r"\s+(?:-\s+|\()from\s+[\"'].*$", re.IGNORECASE)
_ARTIST_SEPARATOR = re.compile(
    r"\s*(?:[,/&;]|\b(?:feat\.?|ft\.?|featuring)\s+)\s*", re.IGNORECASE
)


class LrcLib(LyricsProvider):
    """Match LRCLIB results by title, artist credits, and playing time."""

    def __init__(self) -> None:
        self._request_lock = Lock()
        self._next_request = 0.0

    def get_lyrics(self, name: str, artists: List[str], **kwargs) -> Optional[str]:
        duration = kwargs.get("duration")
        if not name or not artists or not duration:
            return None

        title = _SOUNDTRACK_SUFFIX.sub("", name)
        track_slug = slugify(title)
        album_slug = slugify(kwargs.get("album_name") or "")
        artist_slugs = {slugify(artist).replace("-", "") for artist in artists if artist}

        try:
            with self._request_lock:
                wait = self._next_request - monotonic()
                if wait > 60:
                    return None
                sleep(max(0, wait))
                self._next_request = monotonic() + 0.75
                response = requests.get(
                    "https://lrclib.net/api/search",
                    params={"track_name": title},
                    headers={
                        "User-Agent": "spotDL (https://github.com/spotDL/spotify-downloader)"
                    },
                    timeout=10,
                )
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After", "")
                    delay = int(retry_after) if retry_after.isdecimal() else 5
                    self._next_request = monotonic() + delay
                    return None
                response.raise_for_status()
            results = response.json()
        except (requests.RequestException, ValueError) as error:
            logger.debug("LRCLIB lookup failed for %s: %s", title, error)
            return None

        if not isinstance(results, list):
            return None

        matches = []
        for result in results:
            if not isinstance(result, dict):
                continue
            result_title = _SOUNDTRACK_SUFFIX.sub("", result.get("trackName") or "")
            if slugify(result_title) != track_slug or result.get("instrumental"):
                continue

            result_artists = {
                slugify(artist).replace("-", "")
                for artist in _ARTIST_SEPARATOR.split(result.get("artistName") or "")
                if artist
            }
            artist_matches = len(artist_slugs & result_artists)
            if not artist_matches:
                continue

            result_duration = result.get("duration")
            if not isinstance(result_duration, (int, float)):
                continue

            duration_diff = abs(result_duration - duration)
            album_matches = bool(
                album_slug and slugify(result.get("albumName") or "") == album_slug
            )
            synced = result.get("syncedLyrics") if duration_diff <= 3 else None
            plain = (
                result.get("plainLyrics")
                if duration_diff <= (8 if album_matches else 3)
                else None
            )
            if synced or (plain and kwargs.get("allow_plain_format", True)):
                score = album_matches, bool(synced), artist_matches, -duration_diff
                matches.append((score, synced or plain))

        return max(matches, key=lambda match: match[0])[1] if matches else None
