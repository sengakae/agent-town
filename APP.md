# Desktop app plan

A Tauri app that wraps Agent town for one person on several Windows PCs. Each PC uses its own Claude Code and login.

**Status:** steps 1 to 4 are done. Step 5 has an installer that works on the build PC; it still has to be tried on a second PC.

## Why

- Start the town with one click, with no terminal to keep open.
- Hear about approvals when the window is hidden. Agents sit idle until they are answered.
- Install it on another PC without setting up Python.

## Not doing

- Other people using it. That needs a check of Anthropic's login rules first.
- Sharing chats, tasks or files between PCs. Each PC has its own town.
- Automatic updates, code signing, Mac or Linux.
- Rewriting the server in Rust, or changing how the page looks.

## Options considered

| Option | For | Against |
|---|---|---|
| **Tauri (chosen)** | Small shell, real installer, tray and notifications | Adds Rust |
| Electron | JavaScript only | Adds 100-200 MB, frequent major versions |
| pywebview | Stays in Python | Installer, tray and notifications are all extra work |

## How it fits together

```
Agent town.exe (Tauri: window, tray, notifications)
  starts -> town-server.exe (today's Python server, packaged)
              starts -> claude.exe (the PC's own, already signed in)
  shows  -> http://127.0.0.1:8765
```

1. The app starts the server and waits for it to say it is ready.
2. Only then does the window open the server's address. The page must come from that address: the server refuses approvals sent from anywhere else.
3. The app and the server talk only through the server's input and output. The page gets no access to Tauri at all, so nothing shown in it can control the PC through the app.

| Moment | What happens |
|---|---|
| Something needs you | The server prints a line. The tray icon gets a yellow dot, and if you are not already looking at the window, the app shows a notification. Clicking either opens the window. |
| Closing the window | Hides it to the tray. Agents keep working. If the server has already stopped, closing really quits. |
| Quit in the tray menu | Asks first if a request is running, then stops everything. |
| The server stops by itself | The window says why, and a notification points to it. |
| The app crashes | The server sees its input close and exits. Its agents and commands already end with it. |
| Opening the app twice | Brings the first window forward. |
| Claude Code missing or signed out | The window says so and shows what to do. |

## Changes to today's code

| File | Change |
|---|---|
| `town.py` (done) | Keep data outside the program folder when packaged. Run from the project, everything stays where it is now. Explain a missing or signed-out Claude Code in plain words. |
| `server.py` (done) | With `--app`: print `ready <address>` once the page answers, print `working <0 or 1>` when a request starts or ends and `waiting <count>` when the number of waiting approvals changes, and exit when the app closes its input. If it cannot start, it says why on the error output and exits with code 1. |
| `town-server.spec` | Package the server with PyInstaller, as a folder, without the SDK's bundled `claude.exe`. |
| `app/` | The Tauri project: `src/main.rs` starts, shows and stops the server; `pages/` is what the window shows before the server is ready or when it fails. |
| `art/icon.py` | Makes the app's icon and the two tray icons from the lamplighter. |

`python server.py` in a browser keeps working as it does today.

## Where things live on each PC

| What | Where |
|---|---|
| Program | `%LOCALAPPDATA%\Agent town` unless you choose another folder (no admin rights needed) |
| Chats, tasks, approvals | `%LOCALAPPDATA%\Agent town data` (not the installer's own folder) |
| The Builder's files | `%USERPROFILE%\Agent town` |

Uninstalling removes the program only.

To keep this PC's history, copy `town.db` and what is in `workspace/` across once. Old chats stay readable, but Claude Code ties a conversation to its folder, so the town starts a new one and says so.

## What each PC needs

1. Windows 10 or 11.
2. Claude Code from the native installer, signed in once. The npm version does not work: the SDK refuses to start it.
3. Git for Windows. Without it Claude Code has no Bash tool, so the Builder could edit files but not run commands.

This PC has Git, but its Claude Code is the npm version, so it needs the native one too.

## Installing on a PC

1. Install Git for Windows from https://git-scm.com/download/win.
2. In PowerShell, run `irm https://claude.ai/install.ps1 | iex`, then run `claude` once and sign in.
3. Run `Agent town_0.1.0_x64-setup.exe`. If Windows warns about it, choose "More info", then "Run anyway".
4. Open Agent town and check these:
   - The page opens and the usage bar shows your numbers.
   - Ask: "Have the builder create hello.txt containing hi, then run: cat hello.txt". Approve both.
   - Send another request that needs approval and close the window. A notification should appear; clicking it opens the window.
   - Quit from the tray icon.

If something fails, the reason is usually in the chat or in `%LOCALAPPDATA%\Agent town data\server.log`.

## Build steps

Each step ends with something that can be tried.

1. **Prove the risky part.** Package the server without `claude.exe` and run it with this PC's own. *Done when* a real request and an approved command work from the packaged folder. If this fails, stop and rethink.
   **Done 2026-12-26.** The packaged folder is 38 MB. A copy outside the project ran a real request and an approved command on Claude Code 2.1.312. Killing the server during a command ended its agents and the command.
2. **Prepare the server.** The changes to `town.py` and `server.py`, with tests. *Done when* the server exits by itself when its input closes, and the browser version is unchanged.
   **Done 2026-12-26.** Started and stopped through a pipe, as the app will do it: ready in about a second, and gone within 3 seconds of the pipe closing, even during a command.
3. **The window.** Tauri starts the server, waits, opens the page and stops it. *Done when* quitting, and killing the app in Task Manager, both leave no process behind during a running command.
   **Done 2026-12-26.** The page opens in under 2 seconds. Closing the window during a command left nothing running, and so did killing the app while idle.
4. **Tray and notifications.** *Done when* an approval raises a notification while the window is hidden, and the tray icon opens the window on it.
   **Done 2026-12-26.** Windows received the notification while the window was hidden, but showed no pop-up on this PC during the test, so clicking one still needs a check by hand. Until step 5 installs the app, notifications say they come from Windows PowerShell, because Windows only shows names an installer registered.
5. **Installer.** *Done when* it installs, runs and uninstalls on a second PC that has never had Python.
   **Built 2026-12-26.** The installer is 15 MB. On the build PC it installed, answered a real request, updated a running copy, and uninstalled, each in about 3 seconds or less, and kept the chats throughout. `installer.nsh` clears the old server files before an update.

## Updating

Raise `version` in `app/Cargo.toml`, build the installer, and run it on each PC over the old one. It closes a running town first, which stops any request in progress. Automatic updates would need a public download address or a small server, which is not worth it for a few PCs.

## Risks

| Risk | What we do |
|---|---|
| Claude Code updates itself on each PC, while the SDK version is fixed | Tested with 2.1.312 and 2.1.358. The usage bar relies on an unofficial call, so it is the likeliest to break; it then says "unavailable" and the rest works. |
| Windows warns about an unknown publisher | Expected without a paid certificate. Choose "More info", then "Run anyway", but only for an installer you built yourself. |
| Antivirus distrusts packaged Python | Packaging as a folder, not one file, makes this less likely. It also avoids the leftover processes that one-file builds are known for. |
| Another program already uses port 8765, such as the browser version | The app says so and does not open the page. |

## Needed to build it

- Rust 1.94 or newer (this PC has 1.101).
- Microsoft's C++ build tools and WebView2 (this PC has both).
- PyInstaller (`requirements-build.txt`), only on the PC that builds.

- Node, for Tauri's installer tool.

To build, first the server, then the installer (about 6 minutes the first time):

```powershell
.venv\Scripts\pyinstaller town-server.spec --noconfirm
cd app
npx @tauri-apps/cli@2.13.1 build
```

The installer lands in `app\target\release\bundle\nsis`.
