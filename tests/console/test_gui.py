import pytest

from spotdl.download.downloader import Downloader
from spotdl.providers.audio import AudioProviderError
from spotdl.types.song import Song


def test_preflight_checks_formats_without_downloading(mocker):
    first = mocker.Mock()
    second = mocker.Mock()
    first.search.return_value = "https://www.youtube.com/watch?v=no-audio"
    second.search.return_value = "https://www.youtube.com/watch?v=playable"
    extractor = mocker.Mock()
    extractor.get_download_metadata.side_effect = [
        {"format_id": "video-only", "acodec": "none"},
        {"format_id": "251", "acodec": "opus"},
    ]
    downloader = Downloader.__new__(Downloader)
    downloader.settings = {"only_verified_results": False}
    downloader.audio_providers = [first, second]
    mocker.patch.object(downloader, "_create_audio_downloader", return_value=extractor)
    song = Song.from_missing_data(name="Track", artist="Artist")

    assert downloader.check_audio(song) == second.search.return_value
    assert extractor.get_download_metadata.call_args_list == [
        mocker.call(first.search.return_value, download=False),
        mocker.call(second.search.return_value, download=False),
    ]


def test_gui_normalizes_spotify_playlist_links():
    pytest.importorskip("tkinter")
    from spotdl.gui import playlist_url

    identifier = "1rjOEGT74yPhpdno5jnD5Q"
    canonical = f"https://open.spotify.com/playlist/{identifier}"
    assert playlist_url(f" {canonical}?si=abc ") == canonical
    assert playlist_url(f"spotify:playlist:{identifier}") == canonical
    assert (
        playlist_url(f"https://open.spotify.com/intl-in/playlist/{identifier}")
        == canonical
    )
    with pytest.raises(ValueError):
        playlist_url(f"https://open.spotify.com/track/{identifier}")


def test_preflight_tries_another_qualified_match_after_source_failure(mocker):
    provider = mocker.Mock()
    first = "https://www.youtube.com/watch?v=unavailable"
    second = "https://www.youtube.com/watch?v=alternate"
    provider.search.side_effect = [first, second]
    extractor = mocker.Mock()
    extractor.get_download_metadata.side_effect = [
        AudioProviderError("This source is unavailable"),
        {"format_id": "251", "acodec": "opus"},
    ]
    downloader = Downloader.__new__(Downloader)
    downloader.settings = {"only_verified_results": False}
    downloader.audio_providers = [provider]
    mocker.patch.object(downloader, "_create_audio_downloader", return_value=extractor)
    song = Song.from_missing_data(name="Track", artist="Artist")

    assert downloader.check_audio(song) == second
    provider.search.assert_called_with(song, False, excluded_urls={first, second})
    extractor.get_download_metadata.assert_called_with(second, download=False)


def test_preflight_skips_duplicate_youtube_video_id_across_hosts(mocker):
    ytm = mocker.Mock()
    yt = mocker.Mock()
    ytm_url = "https://music.youtube.com/watch?v=same_vid"
    yt_same_url = "https://www.youtube.com/watch?v=same_vid"
    yt_alt_url = "https://www.youtube.com/watch?v=good_vid"
    ytm.search.side_effect = [ytm_url, None]
    yt.search.side_effect = [yt_same_url, yt_alt_url]
    extractor = mocker.Mock()
    extractor.get_download_metadata.side_effect = [
        AudioProviderError("Sign in to confirm your age"),
        {"format_id": "251", "acodec": "opus"},
    ]
    downloader = Downloader.__new__(Downloader)
    downloader.settings = {"only_verified_results": False}
    downloader.audio_providers = [ytm, yt]
    mocker.patch.object(downloader, "_create_audio_downloader", return_value=extractor)
    song = Song.from_missing_data(name="Track", artist="Artist")

    assert downloader.check_audio(song) == yt_alt_url
    assert extractor.get_download_metadata.call_args_list == [
        mocker.call(ytm_url, download=False),
        mocker.call(yt_alt_url, download=False),
    ]


def test_gui_review_filter_and_summary():
    tk = pytest.importorskip("tkinter")
    from spotdl.gui import PlaylistWindow

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    root.withdraw()
    try:
        window = PlaylistWindow(root)
        window.handle_event(
            {
                "event": "playlist",
                "name": "Test Playlist",
                "folder": ".",
                "repeats": 0,
                "tracks": [
                    {"key": "t1", "title": "Track 1"},
                    {"key": "t2", "title": "Track 2"},
                    {"key": "t3", "title": "Track 3"},
                ],
            }
        )
        window.handle_event({"event": "track", "key": "t1", "status": "Already saved"})
        window.handle_event(
            {"event": "track", "key": "t2", "status": "No match", "detail": "missing"}
        )
        window.handle_event(
            {
                "event": "track",
                "key": "t3",
                "status": "Source unavailable",
                "detail": "age gate",
            }
        )
        window.handle_event(
            {
                "event": "check_finished",
                "counts": {"Already saved": 1, "No match": 1, "Source unavailable": 1},
            }
        )
        assert "1 no match" in window.review_summary.get()
        assert "1 source unavailable" in window.review_summary.get()
        assert window.phase == "ready"
        window.review_only.set(True)
        window.filter_tracks()
        visible = [
            window.tracks.set(row, "title") for row in window.tracks.get_children("")
        ]
        assert visible == ["Track 2", "Track 3"]
        window.review_only.set(False)
        window.filter_tracks()
        visible_all = [
            window.tracks.set(row, "title") for row in window.tracks.get_children("")
        ]
        assert visible_all == ["Track 1", "Track 2", "Track 3"]
    finally:
        root.destroy()


def test_desktop_downloader_file_path_strips_windows_extended_prefix(
    tmp_path, monkeypatch, mocker
):
    from pathlib import Path
    from threading import Event

    from spotdl.gui_worker import (
        OUTPUT_TEMPLATE,
        DesktopDownloader,
        _strip_extended_prefix,
    )

    monkeypatch.chdir(tmp_path)
    downloader = DesktopDownloader.__new__(DesktopDownloader)
    downloader.stop = Event()
    downloader.output_root = tmp_path.resolve()
    downloader.settings = {
        "output": OUTPUT_TEMPLATE,
        "format": "mp3",
        "restrict": None,
        "max_filename_length": 255,
    }
    song = Song.from_missing_data(
        name="One Sun One Moon",
        artist="Anirudh Ravichander",
        artists=["Anirudh Ravichander"],
        list_name="Top Tamil Hits 2026 Latest Trending New Tamil Songs",
    )
    resolved_with_prefix = Path(
        f"\\\\?\\{tmp_path / 'Top Tamil Hits 2026 Latest Trending New Tamil Songs' / 'Anirudh Ravichander - One Sun One Moon.mp3'}"
    )
    fake_path = mocker.Mock()
    fake_path.resolve.return_value = resolved_with_prefix
    mocker.patch("spotdl.gui_worker.create_file_name", return_value=fake_path)

    assert _strip_extended_prefix(Path(r"\\?\UNC\server\share\song.mp3")) == Path(
        r"\\server\share\song.mp3"
    )
    resolved = downloader.file_path(song)
    assert resolved.is_relative_to(downloader.output_root)
    assert not str(resolved).startswith("\\\\?\\")

    outside = mocker.Mock()
    outside.resolve.return_value = Path(r"\\?\C:\outside\song.mp3")
    mocker.patch("spotdl.gui_worker.create_file_name", return_value=outside)
    with pytest.raises(ValueError, match="outside the chosen folder"):
        downloader.file_path(song)


def test_desktop_downloader_streams_downloads_while_checking(tmp_path, mocker):
    import asyncio
    from collections import Counter
    from threading import Event

    from spotdl.download.progress_handler import ProgressHandler
    from spotdl.gui_worker import DesktopDownloader

    downloader = DesktopDownloader.__new__(DesktopDownloader)
    downloader.stop = Event()
    downloader.output_root = tmp_path.resolve()
    downloader.check_semaphore = asyncio.Semaphore(2)
    downloader.semaphore = asyncio.Semaphore(2)
    downloader.ready_found = 0
    downloader.outcomes = Counter()
    downloader.last_progress = {}
    downloader.progress_handler = ProgressHandler(simple_tui=True, web_ui=True)

    s1 = Song.from_missing_data(
        name="Fast Ready", artist="Artist", url="https://open.spotify.com/track/1"
    )
    s2 = Song.from_missing_data(
        name="Slow Check", artist="Artist", url="https://open.spotify.com/track/2"
    )
    mocker.patch.object(
        downloader, "file_path", side_effect=lambda song: tmp_path / f"{song.name}.mp3"
    )
    mocker.patch.object(downloader, "local_status", return_value=None)

    song1_download_started = Event()
    order = []

    def fake_probe(song):
        if song.url == s1.url:
            order.append("probe_1_done")
            return song, "Ready", ""
        assert song1_download_started.wait(timeout=3), "Download waited for all checks!"
        order.append("probe_2_done")
        return song, "No match", "Missing"

    async def fake_pool_download(song):
        order.append("download_1_started")
        song1_download_started.set()
        return song, tmp_path / f"{song.name}.mp3"

    mocker.patch.object(downloader, "probe", side_effect=fake_probe)
    mocker.patch.object(downloader, "pool_download", side_effect=fake_pool_download)

    asyncio.run(downloader.check_and_download([s1, s2], Event(), auto_download=True))
    assert order == ["probe_1_done", "download_1_started", "probe_2_done"]


def test_gui_parallel_check_and_download_events(mocker):
    tk = pytest.importorskip("tkinter")
    from spotdl.gui import PlaylistWindow

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")

    root.withdraw()
    try:
        window = PlaylistWindow(root)
        assert window.auto_download.get() is True
        assert window.check_button.cget("text") == "Check & download"

        window.auto_download.set(False)
        window.update_check_label()
        assert window.check_button.cget("text") == "Check playlist"

        window.process = mocker.Mock()
        window.process.stdin = mocker.Mock()
        window.phase = "checking"
        window.handle_event(
            {
                "event": "playlist",
                "name": "Playlist",
                "folder": ".",
                "repeats": 0,
                "tracks": [
                    {"key": "t1", "title": "Track 1"},
                    {"key": "t2", "title": "Track 2"},
                ],
            }
        )
        window.handle_event({"event": "track", "key": "t1", "status": "Ready"})
        window.handle_event({"event": "checked", "count": 1, "total": 2})
        assert str(window.download_button.cget("state")) == "normal"
        assert window.download_button.cget("text") == "Download 1 ready"

        window.download()
        window.process.stdin.write.assert_called_once_with("download\n")

        window.handle_event(
            {"event": "download_started", "total": 1, "streaming": True}
        )
        window.handle_event(
            {"event": "track", "key": "t1", "status": "Downloading", "progress": 50}
        )
        window.handle_event({"event": "track", "key": "t2", "status": "No match"})
        window.handle_event({"event": "checked", "count": 2, "total": 2})
        window.handle_event(
            {"event": "check_finished", "counts": {"Ready": 1, "No match": 1}}
        )
        assert window.phase == "downloading"
        window.handle_event(
            {"event": "track", "key": "t1", "status": "Downloaded", "progress": 100}
        )
        window.handle_event({"event": "downloaded", "count": 1, "total": 1})
        window.handle_event(
            {"event": "finished", "stopped": False, "counts": {"Downloaded": 1}}
        )
        assert float(window.progress_bar["value"]) == 200.0
    finally:
        window.process = None
        root.destroy()


def test_pool_download_marks_downloaded_when_raw_path_resolves(
    tmp_path, monkeypatch, mocker
):
    import asyncio
    from collections import Counter
    from pathlib import Path
    from threading import Event

    from spotdl.gui_worker import DesktopDownloader

    monkeypatch.chdir(tmp_path)
    saved_file = tmp_path / "Top Tamil Hits" / "Artist - Track.mp3"
    saved_file.parent.mkdir(parents=True)
    saved_file.write_bytes(b"mp3")

    downloader = DesktopDownloader.__new__(DesktopDownloader)
    downloader.stop = Event()
    downloader.output_root = tmp_path.resolve()
    downloader.semaphore = asyncio.Semaphore(1)
    downloader.ready_found = 1
    downloader.outcomes = Counter()
    downloader.errors = []
    downloader.last_progress = {}

    song = Song.from_missing_data(
        name="Track", artist="Artist", url="https://open.spotify.com/track/abc"
    )
    raw_unnormalized = mocker.MagicMock(spec=Path)
    raw_unnormalized.is_file.return_value = False
    raw_unnormalized.resolve.return_value = saved_file

    mocker.patch.object(
        downloader,
        "file_path",
        return_value=tmp_path / "Top Tamil Hits" / "missing.mp3",
    )
    mocker.patch.object(downloader, "local_status", return_value=None)
    mocker.patch.object(
        downloader,
        "async_search_and_download",
        return_value=(song, raw_unnormalized),
    )
    reported = []
    mocker.patch.object(
        downloader,
        "report_track",
        side_effect=lambda s, st, **kw: reported.append((st, kw.get("progress"))),
    )
    mocker.patch("spotdl.gui_worker.emit")

    downloaded, path = asyncio.run(downloader.pool_download(song))
    assert downloaded is song
    assert path == saved_file.resolve()
    assert downloader.outcomes["Downloaded"] == 1
    assert ("Downloaded", 100) in reported
