import pytest

from spotdl.console.download import download
from spotdl.types.song import Song
from spotdl.utils.config import DOWNLOADER_OPTIONS


@pytest.mark.parametrize(
    "existing_url, extra_settings, reused",
    [
        ("https://open.spotify.com/track/track-one", {}, True),
        ("https://open.spotify.com/track/other-recording", {}, False),
        (None, {}, False),
        ("https://open.spotify.com/track/track-one", {"overwrite": "metadata"}, False),
        ("https://open.spotify.com/track/track-one", {"m3u": "playlist.m3u"}, False),
    ],
)
def test_download_reuses_only_verified_outputs(
    tmp_path, mocker, existing_url, extra_settings, reused
):
    song = Song.from_missing_data(
        name="Example Track",
        artist="Example Artist",
        artists=["Example Artist"],
        song_id="track-one",
        url="https://open.spotify.com/track/track-one",
        list_name="Example Playlist",
    )
    output = tmp_path / song.list_name / f"{song.artist} - {song.name}.mp3"
    output.parent.mkdir()
    output.touch()
    downloader = mocker.Mock(
        settings={
            **DOWNLOADER_OPTIONS,
            "output": str(tmp_path / "{list-name}" / "{artists} - {title}.{output-ext}"),
            **extra_settings,
        }
    )
    mocker.patch("spotdl.console.download.get_simple_songs", return_value=[song])
    mocker.patch("spotdl.console.download.get_file_metadata", return_value={"url": existing_url})

    download([song.url], downloader)

    downloader.download_multiple_songs.assert_called_once_with([] if reused else [song])
