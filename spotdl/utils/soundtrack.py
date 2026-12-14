"""Soundtrack-specific title, credit, and result matching helpers."""

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from rapidfuzz import fuzz

from spotdl.types.result import Result
from spotdl.types.song import Song
from spotdl.utils.formatter import (
    ratio,
    slugify,
    soundtrack_album_name,
    split_soundtrack_title,
)

__all__ = [
    "order_soundtrack_results",
    "order_youtube_soundtrack_results",
]

SOUNDTRACK_VERSIONS = {
    "male",
    "female",
    "duet",
    "happy",
    "sad",
    "reprise",
    "instrumental",
}
VERSION_ABBREVIATIONS = {"f": "female", "m": "male", "d": "duet"}
_ARTIST_SPLIT = re.compile(
    r"\s*(?:[,/&|;]|\b(?:feat\.?|ft\.?|featuring)\b)\s*", re.IGNORECASE
)
_VERSION_SUFFIX = re.compile(
    r"(?:\s*[\(\[]\s*(?:male|female|duet|happy|sad|reprise|instrumental|f|m|d)\s*[\)\]]"
    r"|\s*-\s*(?:male|female|duet|happy|sad|reprise|instrumental))\s*$",
    re.IGNORECASE,
)
_COMPILATION_ALBUM = re.compile(
    r"\b(?:hits|evergreen|vol|collection|best of|special)\b", re.IGNORECASE
)
_TRAILING_FEAT = re.compile(
    r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring|with|mit)\b[^()\[\]]*[\)\]]\s*$",
    re.IGNORECASE,
)
_LANGUAGE_QUALIFIER = re.compile(
    r"(?:\s*-\s*|\s*[\(\[])\s*(tamil|telugu|hindi|malayalam|kannada)"
    r"(?:\s+version)?\s*[\)\]]?",
    re.IGNORECASE,
)
_FORBIDDEN_WORDS = (
    "bassboosted",
    "remix",
    "remastered",
    "remaster",
    "reverb",
    "bassboost",
    "live",
    "acoustic",
    "8daudio",
    "concert",
    "acapella",
    "slowed",
    "instrumental",
    "cover",
    "karaoke",
)
_YT_REJECT_WORDS = {
    "karaoke",
    "cover",
    "status",
    "whatsapp",
    "dialogue",
    "jukebox",
    "mashup",
    "medley",
    "trailer",
    "teaser",
    "making",
    "reaction",
    "tutorial",
    "lesson",
    "piano",
    "guitar",
    "flute",
    "ringtone",
    "lofi",
    "unplugged",
    "promo",
    "nonstop",
    "collection",
}
_YT_REJECT_PHRASES = ("golden-voice", "voice-of", "hits-of", "full-movie")
_YT_OFFICIAL_CHANNELS = (
    "official",
    "ilaiyaraaja",
    "ayngaran",
    "pyramid",
    "saregama",
    "star music",
    "mango music",
    "sony music",
    "think music",
    "sun music",
    "rajshri",
    "metro music",
    "ap international",
    "aditya music",
)


def _has_forbidden_word(song: Song, result: Result) -> bool:
    song_name = slugify(song.name).replace("-", "")
    to_check = slugify(result.name).replace("-", "")
    return any(word in to_check and word not in song_name for word in _FORBIDDEN_WORDS)


def _expand_artist_credits(artists: Iterable[str]) -> List[str]:
    credit_list: List[str] = []
    for artist in artists:
        for part in _ARTIST_SPLIT.split(artist):
            part = part.strip()
            if part:
                credit_list.append(part)
    return credit_list


def _credits_align(
    song_slug: str, song_comp: str, result_slug: str, result_comp: str
) -> bool:
    if song_comp == result_comp:
        return True
    # Handle merged multi-artist strings without separators (e.g. "S.Janaki K.J. Yesudas").
    if (len(result_comp) >= 6 and result_comp in song_comp) or (
        len(song_comp) >= 6 and song_comp in result_comp
    ):
        return True
    # Handle single-name vs full-name credits (e.g. "Jency" vs "Jency Anthony").
    song_tokens = song_slug.split("-")
    result_tokens = result_slug.split("-")
    first_name_match = (
        len(song_tokens) == 1 and len(song_comp) >= 4 and song_slug == result_tokens[0]
    )
    reverse_first_name = (
        len(result_tokens) == 1
        and len(result_comp) >= 4
        and result_slug == song_tokens[0]
    )
    if first_name_match or reverse_first_name:
        return True
    return (
        min(len(song_comp), len(result_comp)) >= 6
        and ratio(song_comp, result_comp) >= 85
    )


def _matched_song_credits(
    song_artists: Iterable[str], result_artists: Iterable[str]
) -> Tuple[Set[str], int]:
    song_list = [
        (slug, slug.replace("-", ""))
        for slug in (slugify(artist) for artist in _expand_artist_credits(song_artists))
        if slug
    ]
    result_list = [
        (slug, slug.replace("-", ""))
        for slug in (
            slugify(artist) for artist in _expand_artist_credits(result_artists)
        )
        if slug
    ]
    matched: Set[str] = set()
    for song_slug, song_comp in song_list:
        for result_slug, result_comp in result_list:
            if _credits_align(song_slug, song_comp, result_slug, result_comp):
                matched.add(song_comp)
                break
    return matched, len(song_list)


def _strip_artist_paren(title: str, artists: Iterable[str]) -> str:
    paren = re.search(r"\s*\(([^()]+)\)\s*$", title)
    if not paren:
        return title
    inner = slugify(paren.group(1)).replace("-", "")
    if not inner:
        return title
    for artist in _expand_artist_credits(artists):
        credit = slugify(artist).replace("-", "")
        if credit and (inner == credit or (len(inner) >= 5 and inner in credit)):
            return title[: paren.start()].strip()
    return title


def _dedup_slug_words(slug: str) -> str:
    deduped: List[str] = []
    for word in slug.split("-"):
        if word and (not deduped or deduped[-1] != word):
            deduped.append(word)
    return "-".join(deduped)


def _phonetic_slug(slug: str) -> str:
    """Normalize common Tamil/Indic initial consonant transliteration variants."""
    return re.sub(r"(?:^|-)ch", lambda match: f"{match.group(0)[:-2]}s", slug)


def _soundtrack_versions(title: str, slug: str) -> set:
    versions = SOUNDTRACK_VERSIONS & set(slug.split("-"))
    abbreviation = re.search(r"\(([fmd])\)\s*$", title, re.IGNORECASE)
    if abbreviation:
        versions.add(VERSION_ABBREVIATIONS[abbreviation.group(1).lower()])
    return versions


def _score_catalogue_pair(
    title_score: float,
    album_score: float,
    duration_delta: float,
    shared_credits: Set[str],
    song_slug: str,
    result_slug: str,
) -> Optional[float]:
    short_title, long_title = sorted(
        (song_slug.replace("-", ""), result_slug.replace("-", "")), key=len
    )
    score: Optional[float] = None
    multi_credit = len(shared_credits) >= 2
    exact_album_ok = album_score >= 85 or (multi_credit and duration_delta <= 2)
    fuzzy_album_ok = album_score >= 85 or (
        multi_credit and album_score >= 75 and duration_delta <= 3
    )
    if title_score == 100 and exact_album_ok:
        score = (title_score + album_score - duration_delta) / 2
    elif duration_delta <= 6 and title_score >= 90 and fuzzy_album_ok:
        score = (title_score + album_score - duration_delta) / 2
    elif duration_delta <= 6 and album_score >= 87:
        prefix_score = ratio(short_title, long_title[: len(short_title)])
        partial_score = fuzz.partial_ratio(short_title, long_title)
        common_words = set(song_slug.split("-")) & set(result_slug.split("-"))
        has_long_word = any(len(word) >= 5 for word in common_words)
        partial_supported = (
            prefix_score >= 80
            or has_long_word
            or title_score >= 70
            or len(shared_credits) >= 2
        )
        if len(short_title) >= 12 and title_score >= 76 and prefix_score >= 88:
            score = (prefix_score + album_score - duration_delta) / 2
        elif (
            title_score >= 82
            and len(shared_credits) >= 2
            and duration_delta <= 5
            and album_score >= 90
        ):
            score = (title_score + album_score - duration_delta) / 2
        elif (
            len(short_title) >= 9
            and partial_score >= 85
            and duration_delta <= 5
            and album_score >= 90
            and partial_supported
        ):
            score = (partial_score + album_score - duration_delta) / 2
        elif title_score >= 82 and duration_delta <= 2 and has_long_word:
            score = (title_score + album_score - duration_delta) / 2
    return score


def _score_catalogue_match(
    title_score: float,
    album_score: float,
    duration_delta: float,
    shared_credits: Set[str],
    song_slug: str,
    result_slug: str,
) -> Optional[float]:
    best = _score_catalogue_pair(
        title_score, album_score, duration_delta, shared_credits, song_slug, result_slug
    )
    phon_song = _phonetic_slug(song_slug)
    phon_result = _phonetic_slug(result_slug)
    if (phon_song, phon_result) != (song_slug, result_slug):
        phon_title_score = max(
            title_score,
            ratio(phon_song.replace("-", ""), phon_result.replace("-", "")),
        )
        phon_score = _score_catalogue_pair(
            phon_title_score,
            album_score,
            duration_delta,
            shared_credits,
            phon_song,
            phon_result,
        )
        if phon_score is not None:
            adjusted = phon_score - 0.5
            best = adjusted if best is None else max(best, adjusted)
    return best


def _soundtrack_match(
    song: Song, result: Result, *, max_exact_delta: int = 12
) -> Optional[float]:
    """Recognize spelling variants supported by catalogue and recording details."""
    if not (
        result.verified
        and result.artists
        and song.artists
        and song.duration
        and result.duration
    ):
        return None
    duration_delta = abs(song.duration - result.duration)
    if duration_delta > max_exact_delta or _has_forbidden_word(song, result):
        return None

    song_title, song_film = split_soundtrack_title(song.name)
    result_title, result_film = split_soundtrack_title(result.name)
    song_langs = {
        tag.lower()
        for tag in _LANGUAGE_QUALIFIER.findall(f"{song.name} {song.album_name or ''}")
    }
    result_langs = {
        tag.lower()
        for tag in _LANGUAGE_QUALIFIER.findall(f"{result.name} {result.album or ''}")
    }
    if song_langs and result_langs and not song_langs & result_langs:
        return None
    song_title = soundtrack_album_name(_TRAILING_FEAT.sub("", song_title).strip())
    result_title = soundtrack_album_name(_TRAILING_FEAT.sub("", result_title).strip())
    all_artists = list(song.artists) + list(result.artists)
    song_title = _strip_artist_paren(song_title, all_artists)
    result_title = _strip_artist_paren(result_title, all_artists)

    song_versions = _soundtrack_versions(song_title, slugify(song_title))
    result_versions = _soundtrack_versions(result_title, slugify(result_title))

    song_slug = slugify(_VERSION_SUFFIX.sub("", song_title).strip())
    result_slug = slugify(_VERSION_SUFFIX.sub("", result_title).strip())

    shared_credits, total_song_credits = _matched_song_credits(
        song.artists, result.artists
    )
    all_song_matched = (
        total_song_credits > 0 and len(shared_credits) == total_song_credits
    )
    if song_versions != result_versions:
        duet_match = (
            (song_versions ^ result_versions) == {"duet"}
            and len(song.artists) >= 2
            and all_song_matched
            and duration_delta <= 5
        )
        solo_gender_match = (
            not song_versions
            and result_versions in ({"male"}, {"female"})
            and total_song_credits == 1
            and all_song_matched
            and duration_delta <= 3
        )
        if not (duet_match or solo_gender_match):
            return None

    short_title, long_title = sorted(
        (song_slug.replace("-", ""), result_slug.replace("-", "")), key=len
    )
    dedup_short, dedup_long = sorted(
        (
            _dedup_slug_words(song_slug).replace("-", ""),
            _dedup_slug_words(result_slug).replace("-", ""),
        ),
        key=len,
    )
    title_score = max(ratio(short_title, long_title), ratio(dedup_short, dedup_long))

    song_album = song_film or soundtrack_album_name(song.album_name)
    result_album = result_film or soundtrack_album_name(result.album)
    album_score = (
        ratio(
            slugify(song_album).replace("-", ""),
            slugify(result_album).replace("-", ""),
        )
        if song_album and result_album
        else 0.0
    )
    if not (song_album and result_album) or (
        song_film and result_film and album_score < 90
    ):
        return None

    score: Optional[float] = None
    if not shared_credits:
        has_composer = bool(
            song.album_artist and slugify(song.album_artist) != "various-artists"
        )
        if (
            has_composer
            and title_score == 100
            and album_score >= 90
            and duration_delta <= 2
            and _matched_song_credits([song.album_artist or ""], result.artists)[0]
        ):
            score = (title_score + album_score - duration_delta) / 2 - 1
    else:
        score = _score_catalogue_match(
            title_score,
            album_score,
            duration_delta,
            shared_credits,
            song_slug,
            result_slug,
        )
    return score


def _best_window_ratio(target_slug: str, result_words: List[str]) -> float:
    target_words = [word for word in target_slug.split("-") if word]
    target_comp = "".join(target_words)
    if not target_comp or not result_words:
        return 0.0
    max_width = min(len(result_words), len(target_words) + 2)
    min_width = max(1, len(target_words) - 1)
    best = 0.0
    for start in range(len(result_words)):
        for width in range(min_width, max_width + 1):
            end = start + width
            if end > len(result_words):
                break
            best = max(best, ratio(target_comp, "".join(result_words[start:end])))
    return best


def _youtube_recording_evidence(
    result: Result, artist_inputs: List[str]
) -> Tuple[bool, bool]:
    author_lower = (result.author or "").lower()
    official_channel = any(hint in author_lower for hint in _YT_OFFICIAL_CHANNELS)
    haystack_slug = slugify(f"{result.name} {result.author}")
    haystack_comp = haystack_slug.replace("-", "")
    haystack_words = set(haystack_slug.split("-"))
    artist_evidence = any(
        slugify(artist).replace("-", "") in haystack_comp
        or (
            len(artist.split()) >= 2
            and "".join(part[0].lower() for part in re.findall(r"[A-Za-z]+", artist))
            in haystack_words
        )
        for artist in _expand_artist_credits(artist_inputs)
        if len(slugify(artist).replace("-", "")) >= 4
    )
    return official_channel, artist_evidence


def order_youtube_soundtrack_results(
    results: List[Result], song: Song
) -> Dict[Result, float]:
    """Rank unverified YouTube uploads only when title, film, duration, and credits align."""
    song_title, song_film = split_soundtrack_title(song.name)
    film = song_film or soundtrack_album_name(song.album_name)
    if not film or (not song_film and _COMPILATION_ALBUM.search(film)):
        return {}

    song_base_slug = slugify(_VERSION_SUFFIX.sub("", song_title).strip())
    song_base_words = [word for word in song_base_slug.split("-") if word]
    film_slug = slugify(film)
    if len("".join(song_base_words)) < 5 or len(film_slug.replace("-", "")) < 4:
        return {}

    song_name_slug = slugify(song.name)
    song_name_words = set(song_name_slug.split("-"))
    song_versions = _soundtrack_versions(song_title, slugify(song_title))
    artist_inputs = list(song.artists or ())
    if song.album_artist and slugify(song.album_artist) != "various-artists":
        artist_inputs.append(song.album_artist)

    matches: Dict[Result, float] = {}
    for result in results:
        if result.source != "YouTube" or not result.duration or not song.duration:
            continue
        duration_delta = abs(song.duration - result.duration)
        if duration_delta > 5 or _has_forbidden_word(song, result):
            continue

        result_slug = slugify(result.name)
        result_words_list = [word for word in result_slug.split("-") if word]
        result_words = set(result_words_list)
        if any(
            word in result_words and word not in song_name_words
            for word in _YT_REJECT_WORDS
        ):
            continue
        if any(
            phrase in result_slug and phrase not in song_name_slug
            for phrase in _YT_REJECT_PHRASES
        ):
            continue

        result_versions = _soundtrack_versions(result.name, result_slug)
        if (result_versions and song_versions != result_versions) or (
            (song_versions - {"happy"}) and song_versions != result_versions
        ):
            continue

        title_score = _best_window_ratio(song_base_slug, result_words_list)
        film_score = _best_window_ratio(film_slug, result_words_list)
        if title_score < 88 or film_score < 88:
            continue
        if not any(len(word) >= 4 for word in (set(song_base_words) & result_words)):
            continue

        official_channel, artist_evidence = _youtube_recording_evidence(
            result, artist_inputs
        )
        if not (official_channel or artist_evidence):
            continue

        score = (title_score + film_score) / 2 - duration_delta
        if official_channel:
            score += 3
        if artist_evidence:
            score += 2
        matches[result] = min(score, 100.0)

    return matches


def order_soundtrack_results(
    results: List[Result], song: Song, *, max_exact_delta: int = 12
) -> Dict[Result, float]:
    """Rank verified results when searching by song and film."""
    matches = {}
    for result in results:
        score = _soundtrack_match(song, result, max_exact_delta=max_exact_delta)
        if score is not None:
            matches[result] = score
    return matches
