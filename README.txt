GAME MUSIC MANAGER v2

CURRENT PIPELINE
----------------
1. Search YouTube Music
2. Select songs
3. Add songs to the queue
4. Online songs are acquired through the replaceable audio provider
5. Existing importer converts audio -> Audio.ogg
6. Meta.json is created
7. Files are copied into the game's ImportedSongs folder

INSTALL
-------
From the project folder with the virtual environment activated:

    python -m pip install -r requirements.txt

If you already installed ytmusicapi:

    python -m pip install -U "yt-dlp[default]"

RUN
---
    python main.py

FFMPEG
------
FFmpeg must be available on PATH because both the acquisition post-processing
and the existing game importer use FFmpeg.

AUDIO PROVIDER
--------------
The first provider is YouTubeAudioProvider in:

    download/provider.py

It is isolated from the search and importer layers so another provider can be
added later without rewriting the rest of the application.

Use downloading only for audio you are permitted to download.

CALIBRATION
-----------
Tempo and beat offset are intentionally unchanged:
    tempo = 112
    beatOffset = 0

The calibration work is postponed.

ARROWVORTEX TEMPO / BEAT OFFSET
-------------------------------
Song import now runs the standalone ArrowVortex detector before Meta.json is
written. The detector supplies the final BPM, beat offset (milliseconds), and
fitness. The existing game metadata schema is preserved, including the
analyseResult block when present.

DETECTOR
--------
Place the tested Windows executable at:

    tools/arrowvortex_detector.exe

Development import uses that file directly. In a PyInstaller onedir backend,
the existing tools collection places it under the backend's _internal/tools
directory automatically.

The current integration parses the detector's existing labeled console output;
no second backend/server is required. Python remains the application backend,
and the C++ detector is a subprocess-based analysis engine.
