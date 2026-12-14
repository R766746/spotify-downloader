"""
Download module for the console.
"""

import logging
from typing import List

from mutagen import MutagenError

from spotdl.download.downloader import Downloader
from spotdl.types.options import DownloaderOptions
from spotdl.types.song import Song
from spotdl.utils.formatter import VARS, create_file_name
from spotdl.utils.metadata import get_file_metadata
from spotdl.utils.search import get_simple_songs

__all__ = ["download", "get_download_songs"]

logger = logging.getLogger(__name__)


def _matches_existing_output(song: Song, settings: DownloaderOptions) -> bool:
    if not (
        song.name
        and song.artist
        and song.artists
        and song.url
        and song.url.startswith("https://open.spotify.com/track/")
    ):
        return False
    if settings["skip_explicit"] and song.explicit is not False:
        return False

    # Only use template values available before fetching the full track metadata.
    available = {
        "{title}": song.name,
        "{artist}": song.artist,
        "{artists}": song.artists,
        "{track-id}": song.song_id,
        "{list-name}": song.list_name,
        "{list-position}": song.list_position if song.list_length is not None else None,
        "{list-length}": song.list_length,
        "{output-ext}": settings["format"],
    }
    template = settings["output"]
    if any(field in template and available.get(field) is None for field in VARS):
        return False

    output = create_file_name(
        song,
        template,
        settings["format"],
        restrict=settings["restrict"],
        file_name_length=settings["max_filename_length"],
    )
    try:
        if output.is_file():
            tags = get_file_metadata(output, settings["id3_separator"])
            return bool(tags and tags.get("url") == song.url)
    except (MutagenError, OSError, ValueError):
        logger.debug("Could not verify existing audio file %s", output, exc_info=True)
    return False


def download(
    query: List[str],
    downloader: Downloader,
) -> None:
    """
    Find songs with the provided audio provider and save them to the disk.

    ### Arguments
    - query: list of strings to search for.
    """

    settings = downloader.settings
    songs = get_download_songs(query, settings)
    if settings["overwrite"] == "skip" and not any(
        settings[option]
        for option in ("archive", "fetch_albums", "m3u", "respect_skip_file", "save_file")
    ):
        remaining = [song for song in songs if not _matches_existing_output(song, settings)]
        reused = len(songs) - len(remaining)
        if reused:
            logger.info("Skipping %d tracks already downloaded and verified", reused)
        songs = remaining

    # Download the songs
    downloader.download_multiple_songs(songs)


def get_download_songs(query: List[str], settings: DownloaderOptions) -> List[Song]:
    """Resolve the user's download query with the active playlist settings."""
    return get_simple_songs(
        query,
        use_ytm_data=settings["ytm_data"],
        playlist_numbering=settings["playlist_numbering"],
        albums_to_ignore=settings["ignore_albums"],
        album_type=settings["album_type"],
        playlist_retain_track_cover=settings["playlist_retain_track_cover"],
    )
