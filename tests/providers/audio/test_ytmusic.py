import pytest

from spotdl.providers.audio import YouTubeMusic
from spotdl.providers.audio.ytmusic import is_view_count
from spotdl.types.result import Result
from spotdl.types.song import Song
from spotdl.utils.matching import order_soundtrack_results


@pytest.mark.parametrize(
    "title,album,duration,matched",
    [
        ("Soundtrack Theme", "Film Soundtrack", 241, True),
        ("Soundtrack Theme", "Different Album", 241, False),
        ("Soundtrack Theme", "Film Soundtrack", 248, False),
        ("Soundtrack Theme (Live)", "Film Soundtrack", 241, False),
    ],
)
def test_ytm_search_soundtrack_with_fewer_artist_credits(
    mocker, title, album, duration, matched
):
    song = Song.from_missing_data(
        name="Soundtrack Theme",
        artist="Film Composer",
        artists=["Film Composer", "Singer", "Lyricist"],
        album_name="Film Soundtrack",
        duration=240,
        song_id="spotify_track",
    )
    result = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=audio_match",
        verified=True,
        name=title,
        duration=duration,
        author="Film Composer",
        result_id="audio_match",
        artists=("Film Composer",),
        album=album,
    )
    provider = YouTubeMusic()
    mocker.patch.object(
        provider,
        "get_results",
        side_effect=lambda query, **_: (
            [result] if query == "soundtrack theme film composer" else []
        ),
    )

    assert provider.search(song) == (result.url if matched else None)


@pytest.mark.parametrize(
    "title,album,duration,artists,verified,matched",
    [
        ("Kadhorum Lolakku", "Sinna Mapplai", 304, ("Mano", "S. Janaki"), True, True),
        (
            "Kadhorum Lolakku (Female)",
            "Sinna Mapplai",
            304,
            ("Mano", "S. Janaki"),
            True,
            False,
        ),
        ("Kadhorum Lolakku", "Unrelated Film", 304, ("Mano", "S. Janaki"), True, False),
        ("Kadhorum Lolakku", "Sinna Mapplai", 336, ("Mano", "S. Janaki"), True, False),
        ("Kadhorum Lolakku", "Sinna Mapplai", 304, ("Another Singer",), True, False),
        (
            "Kadhoram Loolakku",
            "Chinna Mapillai",
            303,
            ("Mano", "S. Janaki"),
            False,
            False,
        ),
    ],
)
def test_ytm_search_matches_transliterated_soundtrack_titles(
    mocker, title, album, duration, artists, verified, matched
):
    song = Song.from_missing_data(
        name="Kadhoram Loolakku",
        artist="Mano",
        artists=["Mano", "S. Janaki"],
        album_name="Chinna Mapillai (Original Motion Picture Soundtrack)",
        duration=303,
        song_id="spotify_track",
    )
    result = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=soundtrack_match",
        verified=verified,
        name=title,
        duration=duration,
        author=artists[0],
        result_id="soundtrack_match",
        artists=artists,
        album=f"{album} (Original Motion Picture Soundtrack)",
    )
    provider = YouTubeMusic()
    search = mocker.patch.object(
        provider,
        "get_results",
        side_effect=lambda query, **_: (
            [result] if query == "kadhoram loolakku chinna mapillai" else []
        ),
    )

    assert provider.search(song) == (result.url if matched else None)
    assert any(
        call.args[0] == "kadhoram loolakku chinna mapillai"
        for call in search.call_args_list
    )


@pytest.mark.parametrize(
    "spotify_title,catalogue_title,delta,accepted",
    [
        ("Pottuvaitha Kaadhal", "Pottu Vaitha Kathal Thittam", 6, True),
        ("Nandri Solli Unnakku", "Nandri Sollave Unaku", 1, True),
        ("Oru Mantharappu", "Oru Manthara Poo", 3, True),
        ("Inji Idupazhagi", "Inji Idupazhaga (Female)", 1, False),
        ("Inji Idupazhagi", "Inji Idupazhaga (F)", 1, False),
        ("Pottuvaitha Kaadhal", "Pottu Vaitha Kathal Thittam", 30, False),
    ],
)
def test_catalogue_fallback_requires_recording_evidence(
    spotify_title, catalogue_title, delta, accepted
):
    song = Song.from_missing_data(
        name=spotify_title,
        artists=["Singer", "Second Singer"],
        album_name="Film",
        duration=303,
        song_id="spotify_track",
    )
    result = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=recording",
        verified=True,
        name=catalogue_title,
        duration=song.duration + delta,
        author="Singer",
        result_id="recording",
        artists=("Singer", "Second Singer"),
        album="Film (Original Motion Picture Soundtrack)",
    )

    assert (result in order_soundtrack_results([result], song)) is accepted


@pytest.mark.parametrize(
    "song_title,song_artists,album_artist,result_title,result_artists,result_album,delta,accepted",
    [
        (
            'Kungkummam Manjalukku (From "Enga Muthalali")',
            ["S.Janaki K.J. Yesudas"],
            None,
            "Kungumam Manjalukku",
            ("Ilaiyaraaja", "K. J. Yesudas", "S. Janaki", "Vaali"),
            "Enga Muthalali (Original Motion Picture Soundtrack)",
            2,
            True,
        ),
        (
            "Kattapulle Kutta Pulle",
            ["T. M. Soundararajan", "S. Janaki"],
            None,
            "KATTAPULLE KUTTA PULLE",
            ("T. M. SOUNDARA RAJAN, S. JANAKI",),
            "BHAIRAVI",
            1,
            True,
        ),
        (
            "Poththi Vachcha",
            ["S. P. Balasubrahmanyam", "S. Janaki"],
            None,
            "Poththi Vacha (Duet)",
            ("Ilaiyaraaja", "S. P. Balasubrahmanyam", "S. Janaki"),
            "Mann Vaasanai (Original Motion Picture Soundtrack)",
            2,
            True,
        ),
        (
            "Vaa Vaa Vathiyare Vanchukodi",
            ["Malaysia Vasudevan", "S. P. Sailaja"],
            "Ilaiyaraaja",
            "Vaa Vaa Vathiyare Vanchukodi",
            ("Ilaiyaraaja", "Na. Kamarajan", "Muthulingam"),
            "Mundhanai Mudichu (Original Motion Picture Soundtrack)",
            1,
            True,
        ),
        (
            "Chinnakannan",
            ["S. Janaki"],
            "Ilaiyaraaja",
            "Chinnakannan",
            ("Dr Balamurali Krishna",),
            "Kavikkuyil",
            1,
            False,
        ),
        (
            'Vaanmathiye Vaanmathiye (From "Aranmanai Kili")',
            ["S. Janaki"],
            None,
            "Vaanmathiye",
            ("Ilaiyaraaja", "S. Janaki"),
            "Aranmanai Kili (Original Motion Picture Soundtrack)",
            1,
            True,
        ),
        (
            "Ennai Thalatta Varuvala (From \u201cKadhalakku Mariyathai\u201d)",
            ["Hariharan", "Bhavatharini"],
            None,
            "Ennai Thalatta Varuvala (Hariharan)",
            ("Hariharan",),
            "Kadhalukku Mariyadai",
            1,
            True,
        ),
        (
            'Chutti Chutti (From "Chinna Gounder")',
            ["Malaysia Vasudevan"],
            None,
            "Sutti Sutti Un Vaalai",
            ("Ilaiyaraaja", "Malaysia Vasudevan"),
            "Chinna Gounder (Original Motion Picture Soundtrack)",
            1,
            True,
        ),
        (
            "Oolathumbathirunnooyalaadum",
            ["K. J. Yesudas"],
            "Ilaiyaraaja",
            "Olathumbathu (M)",
            ("KJ Yesudas",),
            "Pappayude Swantham Appoos",
            1,
            True,
        ),
        (
            "Olathumbathu",
            ["S. Janaki"],
            "Ilaiyaraaja",
            "Olathumbathu (F)",
            ("S Janaki",),
            "Pappayude Swantham Appoos",
            31,
            False,
        ),
    ],
)
def test_soundtrack_match_catalogue_variants(
    song_title,
    song_artists,
    album_artist,
    result_title,
    result_artists,
    result_album,
    delta,
    accepted,
):
    song = Song.from_missing_data(
        name=song_title,
        artists=song_artists,
        album_name=result_album,
        album_artist=album_artist,
        duration=275,
        song_id="spotify_track",
    )
    result = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=recording",
        verified=True,
        name=result_title,
        duration=song.duration + delta,
        author=result_artists[0],
        result_id="recording",
        artists=result_artists,
        album=result_album,
    )

    assert (result in order_soundtrack_results([result], song)) is accepted


def test_ytm_get_results_uses_thread_local_clients_on_workers(mocker):
    from concurrent.futures import ThreadPoolExecutor

    main_client = mocker.Mock()
    worker_a = mocker.Mock()
    worker_b = mocker.Mock()
    for client, title in (
        (main_client, "Main"),
        (worker_a, "WorkerA"),
        (worker_b, "WorkerB"),
    ):
        client.search.return_value = [
            {
                "videoId": f"id_{title}",
                "resultType": "song",
                "title": title,
                "artists": [{"name": "Artist"}],
                "duration": "3:00",
            }
        ]
    mocker.patch(
        "spotdl.providers.audio.ytmusic.YTMusic",
        side_effect=[main_client, worker_a, worker_b],
    )

    provider = YouTubeMusic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(provider.get_results, "query 1")
        f2 = pool.submit(provider.get_results, "query 2")
        res1, res2 = f1.result(), f2.result()

    assert {res1[0].name, res2[0].name} <= {"WorkerA", "WorkerB"}
    assert main_client.search.call_count == 0


@pytest.mark.vcr()
def test_ytm_search(mocker):
    # Tie-breaking on view count goes through yt-dlp, which YouTube bot-checks on CI
    mocker.patch.object(YouTubeMusic, "get_views", return_value=0)
    provider = YouTubeMusic()

    assert (
        provider.search(
            Song.from_dict(
                {
                    "name": "Nobody Else",
                    "artists": ["Abstrakt"],
                    "artist": "Abstrakt",
                    "album_id": "0kx3ml8bdAYrQtcIwvkhp8",
                    "album_name": "Nobody Else",
                    "album_artist": "Abstrakt",
                    "album_type": "album",
                    "genres": [],
                    "disc_number": 1,
                    "disc_count": 1,
                    "duration": 162.406,
                    "year": 2022,
                    "date": "2022-03-17",
                    "track_number": 1,
                    "tracks_count": 1,
                    "isrc": "GB2LD2210007",
                    "song_id": "0kx3ml8bdAYrQtcIwvkhp8",
                    "cover_url": "https://i.scdn.co/image/ab67616d0000b27345f5ba253b9825efc88bc236",
                    "explicit": False,
                    "publisher": "NCS",
                    "url": "https://open.spotify.com/track/0kx3ml8bdAYrQtcIwvkhp8",
                    "copyright_text": "2022 NCS",
                    "download_url": None,
                }
            )
        )
        is not None
    )


@pytest.mark.vcr()
def test_ytm_get_results():
    provider = YouTubeMusic()

    results = provider.get_results("Lost Identities Moments")

    assert len(results) > 3


def test_ytm_get_results_retries_with_new_client(mocker):
    first_client = mocker.Mock()
    first_client.search.return_value = []
    second_client = mocker.Mock()
    second_client.search.return_value = [
        {
            "videoId": "video_0",
            "resultType": "song",
            "title": "Test Song",
            "artists": [{"name": "Test Artist"}],
            "duration": "1:23",
        }
    ]
    mocker.patch(
        "spotdl.providers.audio.ytmusic.YTMusic",
        side_effect=[first_client, second_client],
    )

    provider = YouTubeMusic()
    results = provider.get_results("Test Song")

    assert len(results) == 1
    assert results[0].url == "https://music.youtube.com/watch?v=video_0"
    assert results[0].name == "Test Song"
    assert first_client.search.call_count == 1
    assert second_client.search.call_count == 1


@pytest.mark.parametrize(
    "name",
    [
        "185.711\xa0Wiedergaben",
        "1\xa0Wiedergabe",
        "42 Wiedergaben",
        "1,2\xa0Mio.\xa0Wiedergaben",
        "3,4 Mrd. Wiedergaben",
    ],
)
def test_is_view_count(name):
    assert is_view_count(name)


@pytest.mark.parametrize(
    "name",
    ["LUCØ", "Alice Gray", "Wiedergaben", "Mio. Wiedergaben", "Blink-182", "112"],
)
def test_is_not_view_count(name):
    assert not is_view_count(name)


def test_ytm_get_results_drops_view_count_artists(mocker):
    client = mocker.Mock()
    client.search.return_value = [
        {
            "videoId": "0X93DSg2ZQg",
            "resultType": "song",
            "title": "Wasted",
            "artists": [
                {"name": "LUCØ", "id": "UCUtQq-artist"},
                {"name": "185.711\xa0Wiedergaben", "id": None},
            ],
            "duration": "2:40",
        },
        {
            "videoId": "video_1",
            "resultType": "song",
            "title": "Wasted",
            "artists": [
                {"name": "LUCØ", "id": "UCUtQq-artist"},
                {"name": "Alice Gray", "id": None},
                {"name": "1,2\xa0Mio.\xa0Wiedergaben", "id": None},
            ],
            "duration": "2:40",
        },
        {
            "videoId": "video_2",
            "resultType": "song",
            "title": "Only Views",
            "artists": [{"name": "1\xa0Wiedergabe", "id": None}],
            "duration": "2:40",
        },
    ]
    mocker.patch("spotdl.providers.audio.ytmusic.YTMusic", return_value=client)

    provider = YouTubeMusic()
    results = provider.get_results("LUCØ - Wasted", filter="songs")

    assert [result.result_id for result in results] == ["0X93DSg2ZQg", "video_1"]
    assert results[0].artists == ("LUCØ",)
    assert results[0].author == "LUCØ"
    # Real artists without a channel id are kept
    assert results[1].artists == ("LUCØ", "Alice Gray")


def test_ytm_search_soundtrack_falls_back_to_lead_word(mocker):
    song = Song.from_missing_data(
        name='Sivakami Nenappinilae (From "Kilipetchu Ketkava")',
        artist="S. P. Balasubrahmanyam",
        artists=["S. P. Balasubrahmanyam", "S. Janaki"],
        album_name="SPB Duets",
        duration=300,
        song_id="sivakami_track",
    )
    result = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=sivakami_match",
        verified=True,
        name="Sivakami Ninaipilae",
        duration=303,
        author="Ilaiyaraaja",
        result_id="sivakami_match",
        artists=("Ilaiyaraaja", "S. P. Balasubrahmanyam", "S. Janaki"),
        album="Kili Petchu Ketkava (Original Motion Picture Soundtrack)",
    )
    provider = YouTubeMusic()
    search = mocker.patch.object(
        provider,
        "get_results",
        side_effect=lambda query, **_: (
            [result] if query == "sivakami s. p. balasubrahmanyam" else []
        ),
    )

    assert provider.search(song) == result.url
    assert any(
        call.args[0] == "sivakami s. p. balasubrahmanyam"
        and call.kwargs.get("filter") == "songs"
        for call in search.call_args_list
    )


def test_ytm_search_soundtrack_handles_language_tags_and_singer_fallback(mocker):
    fear_song = Song.from_missing_data(
        name='Fear Song (From "Devara Part 1") [Tamil]',
        artist="Anirudh Ravichander",
        artists=["Anirudh Ravichander", "Vishnu Edavan"],
        album_name='Fear Song (From "Devara Part 1") [Tamil]',
        duration=195,
        song_id="fear_tamil",
    )
    telugu_fear = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=fear_telugu",
        verified=True,
        name="Fear Song",
        duration=196,
        author="Anirudh Ravichander",
        result_id="fear_telugu",
        artists=("Anirudh Ravichander",),
        album="Devara Part 1 - Telugu",
    )
    tamil_fear = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=fear_tamil",
        verified=True,
        name="Fear Song",
        duration=196,
        author="Anirudh Ravichander",
        result_id="fear_tamil",
        artists=("Anirudh Ravichander",),
        album="Devara Part 1 - Tamil",
    )
    saami_song = Song.from_missing_data(
        name='Saami Saami (From "Pushpa - The Rise")(Tamil)',
        artist="Devi Sri Prasad",
        artists=["Devi Sri Prasad", "Rajalakshmi Senthiganesh", "Viveka"],
        album_name='Saami Saami (From "Pushpa - The Rise")(Tamil)',
        duration=224,
        song_id="saami_tamil",
    )
    tamil_saami = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=saami_tamil",
        verified=True,
        name="Saami Saami (mit Allu Arjun & Rashmika Mandanna)",
        duration=224,
        author="Rajalakshmi Senthiganesh",
        result_id="saami_tamil",
        artists=("Rajalakshmi Senthiganesh",),
        album="Pushpa - The Rise",
    )
    provider = YouTubeMusic()
    mocker.patch.object(
        provider,
        "get_results",
        side_effect=lambda query, **_: (
            [telugu_fear, tamil_fear]
            if query == "fear song devara part 1"
            else (
                [tamil_saami] if query == "saami saami rajalakshmi senthiganesh" else []
            )
        ),
    )

    assert provider.search(fear_song) == tamil_fear.url
    assert provider.search(saami_song) == tamil_saami.url
    assert order_soundtrack_results([telugu_fear], fear_song) == {}


def test_soundtrack_match_handles_regional_versions_and_feat_suffixes():
    bimbilikki = Song.from_missing_data(
        name='Bimbilikki Pilapi (From "Prince ")(Tamil)',
        artist="Thaman S",
        artists=["Thaman S", "Anirudh Ravichander", "Ramya Behara"],
        album_name='Bimbilikki Pilapi (From "Prince ")(Tamil)',
        duration=247,
        song_id="bimbilikki",
    )
    bimbilikki_match = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=bimbilikki",
        verified=True,
        name="Bimbilikki Pilapi (feat. Sivakarthikeyan)",
        duration=247,
        author="Anirudh Ravichander",
        result_id="bimbilikki",
        artists=("Anirudh Ravichander", "Ramya Behara"),
        album="Prince (Tamil)",
    )
    salangaigal = Song.from_missing_data(
        name="Salangaigal",
        artist="Vishal-Shekhar",
        artists=["Vishal-Shekhar", "Rahul Vaidya", "Anusha Mani"],
        album_name="War - Tamil",
        duration=303,
        song_id="salangaigal",
    )
    salangaigal_match = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=salangaigal",
        verified=True,
        name='Salangaigal - Tamil Version (From "WAR")',
        duration=304,
        author="Vishal-Shekhar",
        result_id="salangaigal",
        artists=("Vishal and Sheykhar", "Rahul Vaidya", "Anusha Mani"),
        album="War",
    )
    bujji = Song.from_missing_data(
        name="Bujji Theme",
        artist="Santhosh Narayanan",
        artists=["Santhosh Narayanan", "Priya Ragu"],
        album_name="Kalki 2898 AD (Tamil)",
        duration=46,
        song_id="bujji",
    )
    bujji_match = Result(
        source="YouTubeMusic",
        url="https://music.youtube.com/watch?v=bujji",
        verified=True,
        name='Bujji Theme (From "Kalki 2898 AD")',
        duration=47,
        author="Santhosh Narayanan",
        result_id="bujji",
        artists=("Santhosh Narayanan",),
        album='Bujji Theme (From "Kalki 2898 AD")',
    )

    assert bimbilikki_match in order_soundtrack_results([bimbilikki_match], bimbilikki)
    assert salangaigal_match in order_soundtrack_results(
        [salangaigal_match], salangaigal
    )
    assert bujji_match in order_soundtrack_results([bujji_match], bujji)
