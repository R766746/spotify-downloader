from spotdl.providers.lyrics.lrclib import LrcLib


def test_lrclib_uses_recording_credits_and_duration(mocker):
    response = mocker.Mock(status_code=200)
    recording = {
        "trackName": "Theme Song",
        "artistName": "Composer & Singer",
        "albumName": "Film Soundtrack",
        "duration": 300,
        "syncedLyrics": "[00:12.34]Timed lyric",
        "plainLyrics": "Plain lyric",
    }
    response.json.return_value = [
        {**recording, "trackName": "Theme Song (Live)", "syncedLyrics": "Live"},
        {**recording, "artistName": "Different Singer", "syncedLyrics": "Cover"},
        recording,
    ]
    request = mocker.patch(
        "spotdl.providers.lyrics.lrclib.requests.get", return_value=response
    )

    lyrics = LrcLib().get_lyrics(
        'Theme Song - From "Film"', ["Singer"], album_name="Film Soundtrack", duration=301
    )

    assert lyrics == "[00:12.34]Timed lyric"
    assert request.call_args.kwargs["params"] == {"track_name": "Theme Song"}


def test_lrclib_rejects_timestamps_for_a_different_duration(mocker):
    response = mocker.Mock(status_code=200)
    response.json.return_value = [
        {
            "trackName": "Theme Song",
            "artistName": "Singer",
            "albumName": "Film Soundtrack",
            "duration": 300,
            "syncedLyrics": "[00:12.34]Timed lyric",
            "plainLyrics": "Plain lyric",
        }
    ]
    mocker.patch("spotdl.providers.lyrics.lrclib.requests.get", return_value=response)
    metadata = {"album_name": "Film Soundtrack", "duration": 305}

    assert LrcLib().get_lyrics("Theme Song", ["Singer"], **metadata) == "Plain lyric"
    assert LrcLib().get_lyrics(
        "Theme Song", ["Singer"], allow_plain_format=False, **metadata
    ) is None
