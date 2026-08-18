Dead as Disco Music Manager



A desktop utility designed to make custom music management in Dead as Disco faster and more convenient.



About



Dead as Disco is a combat-and-music game where combat is synchronized with the music. The game allows players to add their own music, but its built-in music-import workflow can become inconvenient when working with a large number of songs.



Normally, custom music has to be added one song at a time. For each song, the user has to go through the music-import process and allow the game to determine the song's tempo and offset.



This becomes especially inconvenient when adding a large music library.



For example, adding 20 songs requires repeatedly performing the same process 20 times.



Dead as Disco Music Manager was created to simplify this workflow.



What This Project Does



The application provides a more automated workflow for adding and managing custom music.



🎵 Batch Music Import



Instead of adding songs one at a time, the application allows the user to process multiple songs in a single operation.



This makes it much easier to add an entire collection of music.



🎧 Music Acquisition



The application can acquire music directly instead of requiring the user to manually obtain and prepare every song beforehand.



The music can then be processed and imported into the game's music system.



⚙️ Automatic Tempo \& Offset Detection



The application automatically analyzes the imported music and determines its:



BPM / tempo

Music offset



The detection is designed to closely match the values produced by the game itself.



The results are highly accurate in most cases, although detection may occasionally differ slightly from the game's values.



📥 Automatic Import



After processing, the application handles the necessary steps to import the music into the game's music library.



This removes much of the repetitive manual work involved in adding custom songs.



📋 Playlist Creation



The application also provides functionality for creating playlists for the game.



This allows users to:



Select multiple songs.

Create a playlist.

Import the playlist into the game.

Start the game with the prepared music library.



This makes managing larger collections of custom music significantly more convenient.



Typical Workflow



The intended workflow is:



Select / acquire music

&#x20;       ↓

Batch music processing

&#x20;       ↓

Tempo \& offset detection

&#x20;       ↓

Automatic game import

&#x20;       ↓

Create playlist (optional)

&#x20;       ↓

Start Dead as Disco

&#x20;       ↓

Play with the imported music



Instead of manually repeating the game's music-import process for every song, the application automates the majority of these steps.



Important: Restart Required



The application is intended to be used before starting the game.



The game needs to refresh its music data after changes have been made.



Therefore:



Live changes are not currently supported.



After using the Music Manager, the game should be restarted before the newly imported music or playlists are expected to appear.



Recommended workflow



Either:



Close game

&#x20;  ↓

Run Music Manager

&#x20;  ↓

Import / process music

&#x20;  ↓

Create playlists

&#x20;  ↓

Start game



or:



Run Music Manager

&#x20;  ↓

Make all required changes

&#x20;  ↓

Start / restart game

Why This Project?



Adding a few custom songs manually may not be a major problem.



However, when building a larger custom music library, repeatedly performing the same process becomes time-consuming.



This project aims to turn that process from:



Song 1 → configure → confirm

Song 2 → configure → confirm

Song 3 → configure → confirm

Song 4 → configure → confirm

...



into a much more automated workflow:



Select multiple songs

&#x20;       ↓

Process automatically

&#x20;       ↓

Import automatically

&#x20;       ↓

Create playlist

&#x20;       ↓

Start the game

Features

&#x20;Batch music processing

&#x20;Automatic BPM detection

&#x20;Automatic offset detection

&#x20;Automatic music importing

&#x20;Music acquisition

&#x20;Game playlist generation

&#x20;Electron-based desktop interface

&#x20;ArrowVortex-based audio analysis

&#x20;Support for processing multiple songs

&#x20;Live in-game updates without restarting

Technology



The project currently consists of several components, including:



Electron — desktop application and user interface

JavaScript / React — frontend

Python — backend and audio/game-data processing

ArrowVortex analysis — BPM and offset detection

Audio processing tools

Game music and playlist data processing

Current Limitations

Game restart required



Changes made by the application are not reflected in an already-running game.



The game must be restarted after importing or modifying music.



Detection is not guaranteed to be perfect



The tempo and offset detection is designed to closely reproduce the game's behavior and is highly accurate in most cases.



However, some songs may produce slightly different results from the game's own detection.



Music compatibility



The application is designed around the music and data structures used by Dead as Disco, so its functionality is specifically intended for this game.



Project Status



This project is currently under development.



The main goal is to make custom music management for Dead as Disco faster, more automated, and more convenient, particularly for users who want to manage larger music collections.



Disclaimer



This project is an independent community-made tool and is not affiliated with or endorsed by the developers or publishers of Dead as Disco.



License



License information will be added later.

