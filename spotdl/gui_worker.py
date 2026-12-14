"""Run the desktop playlist check and download outside the Tk event loop."""

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Dict, List, Optional, Tuple

from mutagen import MutagenError

from spotdl.console.download import get_download_songs
from spotdl.download.downloader import Downloader
from spotdl.download.progress_handler import ProgressHandler, SongTracker
from spotdl.providers.audio import AudioProviderError
from spotdl.types.options import DownloaderOptions
from spotdl.types.song import Song
from spotdl.utils.config import create_settings
from spotdl.utils.console import generate_initial_config
from spotdl.utils.ffmpeg import FFmpegError, is_ffmpeg_installed
from spotdl.utils.formatter import create_file_name
from spotdl.utils.metadata import get_file_metadata
from spotdl.utils.search import reinit_song
from spotdl.utils.spotify import SpotifyClient, save_spotify_cache

OUTPUT_TEMPLATE = "{list-name}/{artists} - {title}.{output-ext}"
output_lock = Lock()


def _strip_extended_prefix(path: Path) -> Path:
    """Strip Windows \\\\?\\ extended-length prefixes returned by resolve()."""
    raw = str(path)
    if raw.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + raw[8:])
    if raw.startswith("\\\\?\\"):
        return Path(raw[4:])
    return path


def _resolved_output_path(path: Path) -> Path:
    """Resolve a target path so trailing-space folders and \\\\?\\ prefixes normalize."""
    resolved = path.resolve()
    normalized = _strip_extended_prefix(resolved)
    return normalized if len(str(normalized)) < 260 else resolved


def emit(event: str, **data) -> None:
    """Send one complete event to the desktop process."""
    with output_lock:
        print(json.dumps({"event": event, **data}, ensure_ascii=False), flush=True)


class ActivityLog(logging.Handler):
    """Keep downloader messages available without terminal formatting."""

    def emit(self, record: logging.LogRecord) -> None:
        """Emit a log record as a JSON log event."""
        emit("log", level=record.levelname, message=record.getMessage())


class DesktopDownloader(Downloader):
    """Use standard downloads with a progress callback and cooperative stop."""

    def __init__(self, settings: DownloaderOptions, stop: Event) -> None:
        super().__init__(settings)
        self.stop = stop
        self.output_root = _strip_extended_prefix(Path.cwd().resolve())
        self.check_semaphore = asyncio.Semaphore(max(1, self.settings["threads"]))
        self.ready_found = 0
        self.outcomes: Counter = Counter()
        self.last_progress: Dict[str, Tuple[str, int]] = {}
        self.progress_handler = ProgressHandler(
            simple_tui=True, web_ui=True, update_callback=self.report_progress
        )

    def report_progress(self, tracker: SongTracker, message: str) -> None:
        """Forward track download progress updates as JSON events."""
        progress = min(100, max(0, int(tracker.progress)))
        previous = self.last_progress.get(tracker.song.url)
        if previous != (message, progress):
            self.last_progress[tracker.song.url] = (message, progress)
            self.report_track(tracker.song, message, progress=progress)

    @staticmethod
    def report_track(song: Song, status: str, **details) -> None:
        """Emit one track status event."""
        emit("track", key=song.url, status=status, **details)

    def file_path(self, song: Song) -> Path:
        """Resolve and validate the output path inside the selected root."""
        resolved = _resolved_output_path(
            create_file_name(
                song,
                self.settings["output"],
                self.settings["format"],
                restrict=self.settings["restrict"],
                file_name_length=self.settings["max_filename_length"],
            )
        )
        if not _strip_extended_prefix(resolved).is_relative_to(self.output_root):
            raise ValueError("The playlist filename is outside the chosen folder.")
        return resolved

    def local_status(self, song: Song, path: Path) -> Optional[str]:
        """Return the status if a matching file or skip marker already exists."""
        if path.exists():
            try:
                metadata = get_file_metadata(path, self.settings["id3_separator"])
            except (MutagenError, OSError, ValueError, TypeError, IndexError) as error:
                logging.getLogger(__name__).debug("Could not read %s: %s", path, error)
                return "Filename conflict"
            if metadata and metadata.get("url") == song.url:
                return "Already saved"
            return "Filename conflict"
        if self.settings["respect_skip_file"] and Path(f"{path}.skip").exists():
            return "Excluded"
        return None

    def probe(self, song: Song) -> Tuple[Song, str, str]:
        """Verify track metadata and playable audio source without downloading."""
        try:
            if any(
                value is None
                for value in (
                    song.genres,
                    song.disc_count,
                    song.tracks_count,
                    song.track_number,
                    song.album_id,
                    song.album_artist,
                )
            ):
                song = reinit_song(song)
        except Exception as error:
            return song, "Check failed", f"Spotify metadata: {error}"

        if self.settings["skip_explicit"] and song.explicit:
            return song, "Excluded", "Explicit tracks are disabled in spotDL settings."
        try:
            song.download_url = self.check_audio(song)
        except LookupError as error:
            return song, "No match", str(error)
        except AudioProviderError as error:
            return song, "Source unavailable", str(error)
        except Exception as error:
            return song, "Check failed", str(error)
        return song, "Ready", ""

    async def _check_song(self, song: Song, outputs: set) -> Tuple[Song, str, str]:
        """Verify local file state or probe a remote source for one track."""
        path = self.file_path(song)
        existing_status = self.local_status(song, path)
        detail = ""
        status = existing_status or ""
        if existing_status == "Filename conflict":
            detail = (
                "An existing file has this name and could not be "
                "verified as the same track."
            )
        elif existing_status is None and path in outputs:
            status = "Filename conflict"
            detail = "Another track in the playlist uses this filename."
        elif existing_status is None:
            outputs.add(path)
            self.report_track(song, "Checking source")
            song, status, detail = await asyncio.to_thread(self.probe, song)
        return song, status, detail

    async def check_and_download(
        self, songs: List[Song], start: Event, *, auto_download: bool = False
    ) -> None:
        """Check playlist tracks and start downloading ready tracks concurrently."""
        counts: Counter = Counter()
        outputs: set = set()
        ready_queue: "asyncio.Queue[Optional[Song]]" = asyncio.Queue()
        checks_done = asyncio.Event()
        self.ready_found = 0

        async def check(song: Song) -> None:
            async with self.check_semaphore:
                if self.stop.is_set():
                    return
                song, status, detail = await self._check_song(song, outputs)
                counts[status] += 1
                self.report_track(song, status, detail=detail)
                emit("checked", count=sum(counts.values()), total=len(songs))
                if status == "Ready" and not self.stop.is_set():
                    self.ready_found += 1
                    await ready_queue.put(song)

        async def run_checks() -> None:
            try:
                await asyncio.gather(*(check(song) for song in songs))
            finally:
                checks_done.set()
                await ready_queue.put(None)
                emit("check_finished", counts=dict(counts))

        async def run_downloads() -> None:
            download_tasks: List[asyncio.Task[Tuple[Song, Optional[Path]]]] = []
            started = False
            while True:
                song = await ready_queue.get()
                if song is None:
                    break
                if not started:
                    while not (auto_download or start.is_set() or self.stop.is_set()):
                        await asyncio.sleep(0.05)
                    if self.stop.is_set():
                        break
                    started = True
                    emit(
                        "download_started",
                        total=self.ready_found,
                        streaming=not checks_done.is_set(),
                    )
                self.progress_handler.add_song(song)
                download_tasks.append(asyncio.create_task(self.pool_download(song)))
            if download_tasks:
                await asyncio.gather(*download_tasks)

        await asyncio.gather(run_checks(), run_downloads())

    async def pool_download(self, song: Song) -> Tuple[Song, Optional[Path]]:
        """Download one checked song while reporting progress and outcome."""
        async with self.semaphore:
            if self.stop.is_set():
                downloaded, path = song, None
                status = "Stopped"
            else:
                path = self.file_path(song)
                existing_status = self.local_status(song, path)
                downloaded = song
                if existing_status is None:
                    self.report_track(song, "Preparing download", progress=0)
                    downloaded, raw_path = await self.async_search_and_download(song)
                    path = (
                        _resolved_output_path(raw_path)
                        if raw_path is not None
                        else None
                    )
                    status = "Downloaded" if path and path.is_file() else "Failed"
                else:
                    status = existing_status
                    if status != "Already saved":
                        path = None
            self.outcomes[status] += 1
            error = next(
                (
                    error
                    for error in reversed(self.errors)
                    if error.startswith(song.url)
                ),
                "",
            )
            self.report_track(
                song, status, progress=100 if path else None, detail=error
            )
            emit(
                "downloaded", count=sum(self.outcomes.values()), total=self.ready_found
            )
            return downloaded, path


def read_commands(start: Event, stop: Event) -> None:
    """Read stdin commands from the parent GUI process."""
    for line in sys.stdin:
        command = line.strip()
        if command == "download":
            start.set()
        elif command == "stop":
            break
    stop.set()
    start.set()


def main() -> None:
    """Run the desktop playlist check and download worker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playlist")
    parser.add_argument("--auto-download", action="store_true")
    args = parser.parse_args()
    start = Event()
    stop = Event()
    Thread(target=read_commands, args=(start, stop), daemon=True).start()
    logging.basicConfig(level=logging.INFO, handlers=[ActivityLog()], force=True)
    logging.getLogger("spotdl.download.progress_handler").setLevel(logging.WARNING)

    downloader = None
    try:
        generate_initial_config()
        spotify, settings, _ = create_settings(argparse.Namespace(config=False))
        # The desktop session downloads only the selected playlist into its own folder.
        settings["output"] = OUTPUT_TEMPLATE
        settings["overwrite"] = "skip"
        settings["simple_tui"] = True
        settings["scan_for_songs"] = False
        settings["fetch_albums"] = False
        settings["archive"] = None
        settings["m3u"] = None
        settings["save_file"] = None
        settings["save_errors"] = None
        if not is_ffmpeg_installed(settings["ffmpeg"]):
            raise FFmpegError("FFmpeg could not be found in the spotDL setup.")
        SpotifyClient.init(**spotify)
        downloader = DesktopDownloader(settings, stop)
        entries = get_download_songs([args.playlist], downloader.settings)
        unique: Dict[str, Song] = {}
        for song in entries:
            unique.setdefault(song.url, song)
        songs = list(unique.values())
        if not songs:
            raise LookupError(
                "Spotify returned no tracks. Check that the playlist is accessible."
            )

        playlist_folder = downloader.file_path(songs[0]).parent
        emit(
            "playlist",
            name=songs[0].list_name,
            folder=str(playlist_folder),
            tracks=[{"key": song.url, "title": song.display_name} for song in songs],
            repeats=len(entries) - len(songs),
        )
        downloader.loop.run_until_complete(
            downloader.check_and_download(
                songs, start, auto_download=args.auto_download
            )
        )

        if spotify["use_cache_file"]:
            save_spotify_cache(SpotifyClient().cache)
        emit("finished", stopped=stop.is_set(), counts=dict(downloader.outcomes))
    except Exception as error:
        emit("error", message=str(error))
    finally:
        if downloader is not None:
            downloader.progress_handler.close()
            downloader.loop.close()


if __name__ == "__main__":
    main()
