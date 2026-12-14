
<!--- mdformat-toc start --slug=github --->

<!---
!!! IF EDITING THE README, MOST CHANGES SHOULD ALSO BE PROPAGATED TO index.md in `/docs/`.
!!! ADJUST FORMATTING THERE AS NEEDED, AND REMOVE README-ONLY / ReadTheDocs REFERENCES.
--->

<div align="center">

# spotDL v4

**spotDL** finds songs from Spotify playlists on YouTube and downloads them - along with album art, lyrics and metadata.

[![MIT License](https://img.shields.io/github/license/spotdl/spotify-downloader?color=44CC11&style=flat-square)](https://github.com/spotDL/spotify-downloader/blob/master/LICENSE)
[![PyPI version](https://img.shields.io/pypi/pyversions/spotDL?color=%2344CC11&style=flat-square)](https://pypi.org/project/spotdl/)
[![PyPi downloads](https://img.shields.io/pypi/dw/spotDL?label=downloads@pypi&color=344CC11&style=flat-square)](https://pypi.org/project/spotdl/)
![GitHub Repo stars](https://img.shields.io/github/stars/spotDL/spotify-downloader)
![Contributors](https://img.shields.io/github/contributors/spotDL/spotify-downloader?style=flat-square)
[![Discord](https://img.shields.io/discord/771628785447337985?label=discord&logo=discord&style=flat-square)](https://discord.gg/xCa23pwJWY)

> spotDL: The fastest, easiest and most accurate command-line music downloader.
</div>

______________________________________________________________________
**[Read the documentation on ReadTheDocs!](https://spotdl.readthedocs.io)**
______________________________________________________________________

## Installation

Refer to our [Installation Guide](docs/installation.md) for more details.

### Python (Recommended Method)

- _spotDL_ can be installed by running `pip install spotdl`.
- To update spotDL run `pip install --upgrade spotdl`

  > On some systems you might have to change `pip` to `pip3`.

<details>
    <summary style="font-size:1.25em"><strong>Other options</strong></summary>

- Prebuilt executable
  - You can download the latest version from the
    [Releases Tab](https://github.com/spotDL/spotify-downloader/releases)
- On Termux
  - `curl -L https://raw.githubusercontent.com/spotDL/spotify-downloader/master/scripts/termux.sh | sh`
- Arch
  - There is an [Arch User Repository (AUR) package](https://aur.archlinux.org/packages/spotdl/) for
    spotDL.
- Docker
  - Build image:

    ```bash
    docker build -t spotdl .
    ```

  - Launch container with spotDL parameters (see section below). You need to create mapped
    volume to access song files

    ```bash
    docker run --rm -v $(pwd):/music spotdl download [trackUrl]
    ```

  - For Docker Compose and permission-managed Docker downloads, see
    [the Docker section in `/docs/index.md`](docs/index.md#docker).

  - Build from source

    ```bash
    git clone https://github.com/spotDL/spotify-downloader && cd spotify-downloader
    pip install uv
    uv sync
    uv run scripts/build.py
    ```

    An executable is created in `spotify-downloader/dist/`.

</details>

### Installing FFmpeg

FFmpeg is required for spotDL. If using FFmpeg only for spotDL, you can simply install FFmpeg to your spotDL installation directory:
`spotdl --download-ffmpeg`

We recommend the above option, but if you want to install FFmpeg system-wide,
follow these instructions

- [Windows Tutorial](https://windowsloop.com/install-ffmpeg-windows-10/)
- OSX - `brew install ffmpeg`
- Linux - `sudo apt install ffmpeg` or use your distro's package manager

### Installing Deno

We strongly recommend installing Deno. spotDL uses yt-dlp for YouTube downloads, and some
videos require Deno to download successfully. Without Deno, spotDL may fail to download some
songs, including videos marked as "made for kids".

If using Deno only for spotDL, install Deno to your spotDL directory:
`spotdl --download-deno`

If you want to install Deno system-wide instead, follow the
[official Deno installation guide](https://docs.deno.com/runtime/getting_started/installation/).

## Fork Enhancements (`main`)

This repository (`R766746/spotify-downloader`, branch `main`) builds on upstream **spotDL v4** with a Windows desktop playlist GUI and improved soundtrack matching, resume, and lyrics support:

- **Desktop Playlist Window ([SpotDL GUI.pyw](SpotDL%20GUI.pyw), [spotdl/gui.py](spotdl/gui.py), [spotdl/gui_worker.py](spotdl/gui_worker.py))**:
  - **Streamed check & parallel download**: With **Download ready tracks in parallel while checking** enabled (default), **Check & download** scans local files and remote sources concurrently and begins downloading each `Ready` track immediately instead of waiting for the full playlist check to complete.
  - **Check-first & mid-check download**: Uncheck the toggle to run **Check playlist** first and inspect local matches vs. availability; **Download N ready** unlocks as soon as the first ready track is found so downloads can still be started mid-check or after checking finishes.
  - **Local verification before download**: Compares target MP3s in the playlist subfolder by their embedded Spotify track URL (`Already saved`), flags conflicting untagged files (`Filename conflict`), and isolates unmatchable/unavailable tracks under **Needs review only** (`No match`, `Source unavailable`, `Check failed`, `Filename conflict`, `Failed`).
  - **Windows path & windowless execution**: Handles Windows `\\?\` extended-length resolution, playlist folder names with trailing spaces/special characters, and windowless background `ffmpeg` execution (`CREATE_NO_WINDOW`).
- **Soundtrack & multilingual audio matching ([spotdl/utils/soundtrack.py](spotdl/utils/soundtrack.py), [spotdl/utils/formatter.py](spotdl/utils/formatter.py), [spotdl/providers/audio/base.py](spotdl/providers/audio/base.py), [spotdl/providers/audio/youtube.py](spotdl/providers/audio/youtube.py), [spotdl/providers/audio/ytmusic.py](spotdl/providers/audio/ytmusic.py))**:
  - Parses soundtrack titles with `(From "...")`, `- From "..."`, `Language: ...; Film: ...`, curly quotes, and trailing regional language tags (`[Tamil]`, `(Tamil)`, `(Telugu)`, `(Hindi)`, `(Malayalam)`, `(Kannada)`), while guarding against cross-language mismatches.
  - Matches transliterated film/song titles (including word-initial `ch`/`s` variants), `(feat. ...)` / `(mit ...)` suffixes, composer/split artist credits, `(Duet)` and solo `(M)` / `(F)` suffixes, and falls back to vocalist or lead-word soundtrack queries on YouTube Music and `ytsearch20` official-channel verification on YouTube.
  - Uses thread-local `YTMusic` clients for concurrent checks and deduplicates identical YouTube video IDs across `music.youtube.com` and `www.youtube.com` during format preflight checks.
- **Fast resume, LRCLIB lyrics & metadata enrichment ([spotdl/console/download.py](spotdl/console/download.py), [spotdl/providers/lyrics/lrclib.py](spotdl/providers/lyrics/lrclib.py), [spotdl/console/meta.py](spotdl/console/meta.py))**:
  - Skips already-downloaded MP3s matching the target Spotify URL before full metadata/audio lookups.
  - Adds **LRCLIB** as the default primary lyrics provider (`["lrclib", "genius", "azlyrics", "musixmatch"]`) and enriches missing MP3 tags/lyrics in place via `meta`.

### Running from this GitHub repository

```sh
git clone https://github.com/R766746/spotify-downloader.git
cd spotify-downloader
uv sync
uv run spotdl --download-ffmpeg
```

On Windows, double-click **SpotDL GUI.pyw** in File Explorer (or run `.venv\Scripts\pythonw.exe "SpotDL GUI.pyw"`) to open **SpotDL Playlist Downloader**.

## Usage

### Windows desktop window

1. Double-click **SpotDL GUI.pyw** in the repository root.
2. Paste a Spotify playlist link (`open.spotify.com/playlist/...` or `spotify:playlist:...`) and choose a download folder (`SpotDL` creates a subfolder named after the playlist inside it).
3. Leave **Download ready tracks in parallel while checking** checked and click **Check & download** to verify saved/available tracks and download ready songs concurrently — or uncheck it, click **Check playlist**, and trigger **Download ready** whenever you are ready.
4. Track overall progress, per-track status/progress, Activity logs, and use **Needs review only** to inspect skipped or unmatched songs.

Using SpotDL without options:

```sh
spotdl [urls]
```

You can run _spotDL_ as a package if running it as a script doesn't work:

```sh
python -m spotdl [urls]
```

General usage:

```sh
spotdl [operation] [options] QUERY
```

There are different **operations** spotDL can perform. The _default_ is `download`, which simply downloads the songs from YouTube and embeds metadata.

The **query** for spotDL is usually a list of Spotify URLs, but for some operations like **sync**, only a single link or file is required.
For a list of all **options** use ```spotdl -h```

<details>
<summary style="font-size:1em"><strong>Supported operations</strong></summary>

- `save`: Saves only the metadata from Spotify without downloading anything.
    - Usage:
        `spotdl save [query] --save-file {filename}.spotdl`

- `web`: Starts a web interface instead of using the command line. However, it has limited features and only supports downloading individual songs.

- `url`: Get user-friendly URL for each song from the query.
    - Usage:
        `spotdl url [query]`

- `sync`: Updates directories. Compares the directory with the current state of the playlist. Newly added songs will be downloaded and removed songs will be deleted. No other songs will be downloaded and no other files will be deleted.

    - Usage:
        `spotdl sync [query] --save-file {filename}.spotdl`

        This creates a new **sync** file. To update the directory in the future, use:

        `spotdl sync {filename}.spotdl`

- `meta`: Updates metadata for the provided song files.

</details>

## Music Sourcing and Audio Quality

spotDL uses YouTube as a source for music downloads. This method is used to avoid any issues related to downloading music from Spotify.

> **Note**
> Users are responsible for their actions and potential legal consequences. We do not support unauthorized downloading of copyrighted material and take no responsibility for user actions.

### Audio Quality

spotDL downloads music from YouTube and is designed to always download the highest possible bitrate; which is 128 kbps for regular users and 256 kbps for YouTube Music premium users.

Check the [Audio Formats](docs/usage.md#audio-formats-and-quality) page for more info.

## Contributing

Interested in contributing? Check out our [CONTRIBUTING.md](docs/CONTRIBUTING.md) to find
resources around contributing along with a guide on how to set up a development environment.

### Join our amazing community as a code contributor

<a href="https://github.com/spotDL/spotify-downloader/graphs/contributors">
  <img class="dark-light" src="https://contrib.rocks/image?repo=spotDL/spotify-downloader&anon=0&columns=25&max=100&r=true" />
</a>

## License

This project is Licensed under the [MIT](/LICENSE) License.
