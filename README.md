# Agent town

A personal agent harness for Windows. You talk to one orchestrator, which hands work to two specialists and shows it all as a small pixel-art village.

- **Orchestrator:** answers simple questions and passes real work on.
- **Researcher:** searches and reads the web. It cannot see your files.
- **Builder:** writes files and runs commands in its own folder. Each change and command waits for your approval.

An approved command can reach anything your Windows account can, so read it before you approve it.

It runs on your own Claude Code sign-in and counts towards your Claude plan's limits. The page is served only to your own PC, at `127.0.0.1:8765`.

There are two ways to run it. Both use port 8765, so run one at a time. Each keeps its own chats.

## Install the desktop app

You need:

| What | Why |
|---|---|
| Windows 10 or 11, 64-bit | |
| [Claude Code](https://code.claude.com/docs/en/setup), from its native installer | Runs the agents. The npm version does not work here. |
| [Git for Windows](https://git-scm.com/download/win) | Gives the Builder a shell for its commands |
| WebView2 | Draws the window. Windows 11 has it; the installer adds it if it is missing. |

1. Install Claude Code, then run `claude` once and sign in:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

2. Download the installer from this repository's Releases page and run it. It is not signed, so Windows may warn about an unknown publisher: choose "More info", then "Run anyway".

Closing the window hides it to the tray, and agents keep working. To quit, right-click the tray icon.

| What | Where |
|---|---|
| Chats, tasks, approvals, `server.log` | `%LOCALAPPDATA%\Agent town data` |
| The Builder's files | `%USERPROFILE%\Agent town` |

Updating and uninstalling leave both alone.

## Run it from the code

You need Python 3.10 or newer, Git for Windows, and a Claude Code sign-in on this PC. The Python packages include their own copy of Claude Code.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python server.py
```

Then open http://localhost:8765. Chats are kept in `town.db` and the Builder works in `workspace/`; git ignores both.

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

On top of the above, you need:

- [Rust](https://rustup.rs) 1.94 or newer, with the MSVC toolchain
- [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/), with "Desktop development with C++"
- [Node.js](https://nodejs.org), to run Tauri's build tool

Package the server first, then build the app around it:

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\pyinstaller town-server.spec --noconfirm
cd app
npx @tauri-apps/cli@2.13.1 build
```

The first build downloads its parts and takes several minutes. The installer lands in `app\target\release\bundle\nsis`. For a new version, raise `version` in `app/Cargo.toml` first.

## All dependencies

| Package | Version | Used for | Listed in |
|---|---|---|---|
| claude-agent-sdk | 0.2.205 | Running the agents | `requirements.txt` |
| starlette | 1.7.0 | The page's server | `requirements.txt` |
| uvicorn | 0.54.0 | The page's server | `requirements.txt` |
| pyinstaller | 6.22.3 | Packaging the server (build only) | `requirements-build.txt` |
| tauri, tauri-build | 2.13, 2.8 | The desktop window and tray icon | `app/Cargo.toml` |
| tauri-plugin-dialog | 2 | The question before quitting | `app/Cargo.toml` |
| tauri-plugin-single-instance | 2.5 | Keeping to one open window | `app/Cargo.toml` |
| tauri-winrt-notification | 0.9 | Windows notifications | `app/Cargo.toml` |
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
| `art/` | Draws the village, the lamplighter and the icons. Redraw the map with `.venv\Scripts\python art\village.py`. |
| `app/` | The desktop app |
