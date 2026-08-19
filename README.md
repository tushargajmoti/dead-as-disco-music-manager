# Dead as Disco Music Manager

An unofficial desktop companion for searching, previewing, batching, and preparing custom music for **Dead as Disco**.

> [!IMPORTANT]
> Only download and import audio that you are permitted to use. This community project is not affiliated with or endorsed by the developers or publishers of Dead as Disco.

## What it does

- Searches YouTube Music and previews results in the app.
- Builds a multi-song import queue.
- Downloads and converts each selection to the game's `Audio.ogg` format.
- Generates a `Meta.json` file beside every imported song.
- Keeps imported songs available for playback and playlist management.
- Supports Windows and Linux development, including Steam/Proton on Bazzite.

Each completed song has this structure:

```text
ImportedSongs/
└── Song Name/
    ├── Audio.ogg
    └── Meta.json
```

## Requirements

- [Node.js 22](https://nodejs.org/)
- npm
- Python 3
- FFmpeg (see the platform notes below)
- Dead as Disco installed through Steam

The current ArrowVortex tempo detector is a Windows executable and is not included in this repository. When it is unavailable, imports still complete using the template tempo and beat-offset values.

## Install and run

Clone the repository, enter it, and then follow the instructions for your platform.

### Linux / Bazzite

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm install
npm --prefix frontend install
npm start
```

On Fedora/Bazzite, confirm that FFmpeg is available before starting:

```bash
ffmpeg -version
```

### Windows

From PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm install
npm --prefix frontend install
npm start
```

The current Windows importer first expects `tools\ffmpeg.exe`. Place an FFmpeg executable there and also make FFmpeg available on `PATH` for yt-dlp post-processing.

The app builds the React frontend, starts the Python backend, and opens Electron. A second DevTools window also opens during development; this is expected.

## Prepare songs in the manager

### 1. Choose an output folder

Open **Settings**, select **Choose Folder**, and choose where the game-ready song folders should be written. The selection saves immediately for the current session and is intentionally cleared when the app closes.

<p align="center">
  <img src="guide_images/first_go_to_Setting_and_set_path_to_save.png" alt="Music Manager settings with the Choose Folder button" width="900">
</p>

For direct installation, use the game's `ImportedSongs` directory.

**Windows**

```text
%LOCALAPPDATA%\Pagoda\Saved\ImportedSongs
```

**Steam/Proton on Linux**

Dead as Disco has Steam App ID `3404260`. In the default Steam library, its directory is:

```text
~/.local/share/Steam/steamapps/compatdata/3404260/pfx/drive_c/users/steamuser/AppData/Local/Pagoda/Saved/ImportedSongs
```

If the game is installed in another Steam library, begin at that library's `steamapps/compatdata/3404260` directory instead. Launch Dead as Disco at least once so Proton creates the prefix. Create `ImportedSongs` if it does not exist.

You may instead choose a normal music folder, such as `~/Music/DeadAsDisco`. If you do, you must locate that folder from Dead as Disco's in-game file browser later.

### 2. Search and preview

Open **Search**, enter a song or artist, and select **Search**. Use the play button to verify a result, then select **Add** to place it in the queue.

<p align="center">
  <img src="guide_images/search_your_song_in_app.png" alt="Search results and preview controls in the Music Manager" width="900">
</p>

### 3. Import the queue

Open **Queue**, arrange or remove selections if necessary, and select **Import Songs to Game**. Keep the app open while it downloads, converts, and writes every song.

<p align="center">
  <img src="guide_images/batch_import_now_go_to_game.png" alt="Three songs ready for batch import" width="900">
</p>

Wait until every queue item reports that it was imported. Resolve any reported failure before opening the game.

## Set up the songs in Dead as Disco

Close Dead as Disco before changing its music files. Once the manager finishes, start or restart the game so it can refresh its music data.

### 1. Enter Infinite Disco

From level selection, choose **Infinite Disco**.

<p align="center">
  <img src="guide_images/level_select.jpg" alt="Infinite Disco selected on the Dead as Disco level screen" width="900">
</p>

### 2. Open Custom mode

Select **Custom** from the Infinite Disco mode screen.

<p align="center">
  <img src="guide_images/click_custom.jpg" alt="Custom mode selected in Infinite Disco" width="900">
</p>

### 3. Add your music

Select **Add My Music** above the song list.

<p align="center">
  <img src="guide_images/select_add_song.jpg" alt="Add My Music button in the Custom challenge screen" width="900">
</p>

### 4. Locate the output folder

Choose the drive containing the folder selected in the Music Manager.

<p align="center">
  <img src="guide_images/find_drive.jpg" alt="Drive selection in the Dead as Disco file browser" width="900">
</p>

> [!NOTE]
> Under Proton, Windows-style drive letters are mappings into Linux. `Z:` commonly exposes the Linux filesystem, while other drive letters may represent mounted Steam libraries or removable disks. The exact letter depends on your Proton prefix—choose the one that leads to your selected output folder.

Open the output directory and then the folder named after the song.

<p align="center">
  <img src="guide_images/find_directory.jpg" alt="Generated song folders shown in the Dead as Disco file browser" width="900">
</p>

Select `Audio.ogg`.

<p align="center">
  <img src="guide_images/find_song.jpg" alt="Audio.ogg selected inside a generated song folder" width="900">
</p>

### 5. Review and save the song

Review the song name, artist, tempo, and beat offset. Edit them if needed, then select **Save to Song List**.

<p align="center">
  <img src="guide_images/name_your_song.jpg" alt="Dead as Disco song metadata and Save to Song List button" width="900">
</p>

Repeat the in-game registration for any generated song that does not already appear in the song list. Keep the generated source folders in place; moving or deleting them can require adding the songs again.

## Recommended workflow

1. Close Dead as Disco.
2. Start the Music Manager with `npm start`.
3. Choose an output folder in Settings.
4. Search, preview, and add songs to the queue.
5. Import the entire queue and wait for completion.
6. Start Dead as Disco.
7. Open Infinite Disco → Custom → Add My Music.
8. Register any songs that are not already listed.

## Development

Run all automated tests:

```bash
npm test
```

Build only the frontend:

```bash
npm run frontend:build
```

The project uses an Electron/React frontend, a Python HTTP backend, yt-dlp for permitted media acquisition, FFmpeg for audio conversion, and small platform adapters for Windows and Linux behavior.

## Current limitations

- Dead as Disco must be restarted after filesystem changes.
- The output folder must be selected again each time the manager starts.
- Native Linux ArrowVortex tempo analysis is not yet available.
- Packaged Linux distribution is not yet configured; Linux development runs from source.
- Playlist export remains experimental and should be verified in-game.

## Project status

This project is under active development. Contributions should remain small, cross-platform, testable, and easy to review.

## License

No license has been selected yet.
