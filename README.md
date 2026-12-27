# MomenTown — Local pixel-art multi-agent harness for Claude Code

It runs on Windows and macOS. You talk to one orchestrator, which hands work to three specialists and shows it all as a small pixel-art village.

- **Orchestrator:** chats with you and passes the work on.
- **Librarian:** answers quick questions from what Claude already knows. When it isn't sure, it passes the question on to the Researcher. It cannot see your files.
- **Researcher:** searches and reads the web. It cannot see your files.
- **Carpenter:** writes files and runs commands in its own folder. Each change and command waits for your approval.

An approved command can reach anything your account on the computer can, so read it before you approve it.

It runs on your own Claude Code sign-in and counts towards your Claude plan's limits. The page is served only to your own computer, at `127.0.0.1:8765`.

There are two ways to run it. Both use port 8765, so run one at a time. Each keeps its own chats.

## Install on Windows

You need:

| What | Why |
|---|---|
| Windows 10 or 11, 64-bit | |
| [Claude Code](https://code.claude.com/docs/en/setup), from its native installer | Runs the agents. The npm version does not work here. |
| [Git for Windows](https://git-scm.com/download/win) | Gives the Carpenter a shell for its commands |
| WebView2 | Draws the window. Windows 11 has it; the installer adds it if it is missing. |

1. Install Claude Code, then run `claude` once and sign in:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

2. Download the installer from this repository's Releases page and run it. It is not signed, so Windows may warn about an unknown publisher: choose "More info", then "Run anyway".

## Install on a Mac

This is new. It has been built, started and stopped on one of GitHub's Macs, but not yet used with Claude or tried with notifications.

You need macOS 13 or newer on Apple silicon (M1 or later), and [Claude Code](https://code.claude.com/docs/en/setup) from its native installer. macOS brings the rest.

1. Install Claude Code in Terminal, then run `claude` once and sign in:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

2. Open the `.dmg` and drag MomenTown to Applications.
3. Open it. macOS stops it the first time, because it is not signed by a registered developer. Go to System Settings, Privacy & Security, and choose "Open Anyway". Only do this for a copy you built yourself.

## Using the app

Closing the window hides it, and agents keep working. The icon in the Windows tray or the Mac menu bar gets a yellow dot when something needs you. Click it to open the window, or right-click it to quit.

| What | Windows | macOS |
|---|---|---|
| Chats, tasks, approvals, `server.log` | `%LOCALAPPDATA%\MomenTown data` | `~/Library/Application Support/MomenTown data` |
| The Carpenter's files | `%USERPROFILE%\momentown`, or the folder chosen in Options > Settings | `~/momentown`, or the folder chosen in Settings |

Updating and uninstalling leave both alone.

Up to version 0.5.0 the app was called Agent town. If you had it before, your folders keep their old names, "Agent town data" and "Agent town".

## Updates

From version 0.3.0 the app looks for a new version when it starts and once a day, and asks before installing it. You can also choose "Check for updates" in the Options menu (on a Mac, the MomenTown menu) or in the tray or menu bar icon's menu. "About MomenTown" below it shows your version. It never updates during a request, and it refuses an update that was not signed with this project's key.

To get to 0.3.0 from an older version, run the new installer over it. If Windows asks, choose "Do not uninstall".

Updating from Agent town on Windows replaces it with MomenTown. If you had pinned it to the taskbar, pin it again. On a Mac, the update keeps the file's name, "Agent town", in Applications. If you install from the `.dmg` instead, delete the old one.

## Run it from the code

These commands are for Windows. On a Mac, use `python3` for the first one and `.venv/bin/` in place of `.venv\Scripts\`.

You need Python 3.10 or newer, a Claude Code sign-in on this computer, and on Windows also Git for Windows. The Python packages include their own copy of Claude Code.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python server.py
```

Then open http://localhost:8765. Chats are kept in `town.db` and the Carpenter works in `workspace/`; git ignores both.

It also works from the terminal while the page is stopped:

```powershell
.venv\Scripts\python town.py ask "What can you do?"
.venv\Scripts\python town.py tasks
```

Run the tests, which use no network and no Claude usage:

```powershell
.venv\Scripts\python -m unittest
```

## Build the installer

Each system's installer has to be built on that system. On top of the above, you need:

- [Rust](https://rustup.rs) 1.94 or newer
- On Windows, [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/), with "Desktop development with C++"
- On a Mac, Apple's command line tools: `xcode-select --install`
- [Node.js](https://nodejs.org), to run Tauri's build tool

Package the server first, then build the app around it:

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\pyinstaller town-server.spec --noconfirm
cd app
npx @tauri-apps/cli@2.13.1 build
```

The first build downloads its parts and takes several minutes. The installer lands in `app\target\release\bundle`, under `nsis` on Windows and `dmg` on a Mac.

## Release a new version

GitHub builds both installers, so you need neither a Mac nor a clean Windows PC.

1. Raise `version` in `app/Cargo.toml`, run `cargo update -p momentown` in `app`, and push.
2. Start the build. It tests the app on both systems, including a real update, and makes a draft release:

   ```powershell
   gh workflow run release.yml
   ```

3. Write what changed in the draft and publish it. Installed copies are offered the update from then on.

The build needs the repository secret `TAURI_SIGNING_PRIVATE_KEY`. Keep a copy of that key somewhere safe: without it, installed copies cannot be updated any more.

## All dependencies

| Package | Version | Used for | Listed in |
|---|---|---|---|
| claude-agent-sdk | 0.2.205 | Running the agents | `requirements.txt` |
| starlette | 1.7.0 | The page's server | `requirements.txt` |
| uvicorn | 0.54.0 | The page's server | `requirements.txt` |
| pyinstaller | 6.22.3 | Packaging the server (build only) | `requirements-build.txt` |
| tauri, tauri-build | 2.13, 2.8 | The desktop window and tray icon | `app/Cargo.toml` |
| tauri-plugin-dialog | 2 | The question before quitting | `app/Cargo.toml` |
| tauri-plugin-updater, serde_json | 2, 1 | Updates | `app/Cargo.toml` |
| tauri-plugin-single-instance | 2.5 | Keeping to one open window | `app/Cargo.toml` |
| tauri-winrt-notification | 0.9 | Notifications (Windows only) | `app/Cargo.toml` |
| objc2, block2, objc2-foundation, objc2-user-notifications | 0.6, 0.6, 0.3, 0.3 | Notifications (Mac only) | `app/Cargo.toml` |
| @tauri-apps/cli | 2.13.1 | Building the installer (build only) | the command above |

`app/Cargo.lock` holds the exact Rust versions. The page and the art need nothing else: the page is plain HTML, CSS and JavaScript, and the art scripts use only Python itself.

## What is where

| File | What it does |
|---|---|
| `town.py` | The orchestrator, the specialists and the terminal commands |
| `server.py` | The web page's server |
| `approvals.py` | Which actions wait for you, and what you are shown |
| `store.py` | Chats, tasks and approvals, in one SQLite file |
| `processes.py` | Stops everything the agents started when the town stops |
| `usage.py` | The Claude usage bar |
| `static/` | The page |
| `art/` | Draws the village, the characters and the icons. `characters.md` describes the characters. Redraw them with `.venv\Scripts\python art\characters.py`, and the map with `art\village.py`. |
| `app/` | The desktop app |
