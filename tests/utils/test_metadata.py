from pathlib import Path

import pytest
from mutagen.id3 import APIC, ID3, TIT2
from yt_dlp import YoutubeDL

import spotdl.utils.config
import spotdl.utils.ffmpeg
from spotdl.types.song import Song
from spotdl.utils.ffmpeg import convert
from spotdl.utils.metadata import embed_metadata, enrich_mp3_metadata, get_file_metadata


def test_enrich_mp3_metadata_keeps_existing_tags_and_audio(tmp_path):
    path = tmp_path / "track.mp3"
    audio = b"test audio payload"
    path.write_bytes(audio)
    tags = ID3()
    tags.add(TIT2(encoding=3, text="Existing title"))
    tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=b"art"))
    tags.save(path, v2_version=3)
    song = Song.from_missing_data(
        name="Other title",
        album_name="Film (Original Motion Picture Soundtrack)",
        publisher="Example Records",
        lyrics="[00:12.34]Test line",
    )

    assert enrich_mp3_metadata(path, song)
    tags = ID3(path)
    assert tags["TIT2"].text == ["Existing title"]
    assert tags["APIC:Cover"].data == b"art"
    assert tags["TPUB"].text == ["Example Records"]
    assert tags["TCON"].text == ["Soundtrack"]
    assert tags.getall("USLT")[0].text == "Test line"
    assert tags.getall("SYLT")[0].text == [("Test line", 12340)]
    assert path.read_bytes().endswith(audio)
    assert not enrich_mp3_metadata(path, song)


@pytest.mark.live
@pytest.mark.parametrize(
    "output_format",
    [
        "mp3",
        "flac",
        "opus",
        "ogg",
        "m4a",
    ],
)
def test_embed_metadata(tmp_path, monkeypatch, output_format):
    """
    Test convert function.
    """

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(spotdl.utils.ffmpeg, "get_spotdl_path", lambda *_: tmp_path)

    youtube = YoutubeDL(
        {
            "format": "bestaudio",
            "encoding": "UTF-8",
        }
    )

    download_info = youtube.extract_info(
        "https://www.youtube.com/watch?v=h-nHdqC3pPs", download=False
    )

    song_obj = {
        "name": "Ropes",
        "artists": ["Dirty Palm", "Chandler Jewels"],
        "album_id": "15b3456b34562b3456b34",
        "album_name": "Ropes",
        "album_artist": "Dirty Palm",
        "album_type": "single",
        "genres": ["Gaming Edm"],
        "disc_number": 1,
        "duration": 188,
        "year": 2021,
        "date": "2021-10-28",
        "track_number": 1,
        "tracks_count": 1,
        "isrc": "GB2LD2110301",
        "song_id": "1t2qKa8K72IBC8yQlhD9bU",
        "cover_url": "https://i.scdn.co/image/ab67616d0000b273fe2cb38e4d2412dbb0e54332",
        "explicit": False,
        "download_url": "link",
        "artist": "Dirty Palm",
        "disc_count": 1,
        "copyright_text": "",
        "publisher": "",
        "url": "https://open.spotify.com/track/1t2qKa8K72IBC8yQlhD9bU",
        "popularity": 0,
    }

    song = Song.from_dict(song_obj)
    output_file = Path(tmp_path / f"test.{output_format}")

    assert download_info is not None
    assert convert(
        input_file=(download_info["url"], download_info["ext"]),
        output_file=output_file,
        output_format=output_format,
    ) == (True, None)

    embed_metadata(output_file, song)

    assert output_file.exists()

    file_metadata = get_file_metadata(output_file)

    assert file_metadata is not None

    for key, value in song_obj.items():
        meta_val = file_metadata.get(key)
        if meta_val is None:
            continue

        assert file_metadata[key] == value
