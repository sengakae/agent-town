"""Updates a real installed copy: 0.0.1, still called Agent town, to the version just built. For GitHub's machines: it
replaces the installed app.

First it offers a damaged update, which must be refused, then the good one.
"""
import ctypes
import functools
import http.server
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from release import BUNDLE, OUT, UPDATES, latest, version

WINDOWS = sys.platform == "win32"
ADDRESS = ("127.0.0.1", 8766)  # as in try-update.json
OLD = "0.0.1"
SERVED = OUT.parent / "served"
if WINDOWS:
    import winreg

    UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    LOCAL = Path(os.environ["LOCALAPPDATA"])
    OLD_PROGRAM = LOCAL / "Agent town" / "agent-town.exe"
    PROGRAM = LOCAL / "MomenTown" / "momentown.exe"
    START_MENU = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
else:
    LOCAL = Path.home() / "Library/Application Support"
    OLD_PROGRAM = Path("/Applications/Agent town.app/Contents/MacOS/agent-town")
    PROGRAM = OLD_PROGRAM.with_name("momentown")  # an update leaves the bundle's own name alone
DATA = LOCAL / "Agent town data"  # already there, so both versions have to go on using it


def install_old() -> None:
    DATA.mkdir(exist_ok=True)
    if WINDOWS:
        (setup,) = BUNDLE.glob(f"nsis/*_{OLD}_*-setup.exe")
        subprocess.run([setup, "/S"], check=True)
    else:
        app = OLD_PROGRAM.parents[2]
        shutil.rmtree(app, ignore_errors=True)
        subprocess.run(["ditto", BUNDLE / "macos" / app.name, app], check=True)


def installed(name: str = "MomenTown") -> str | None:
    if WINDOWS:  # not from the program itself: reading that while the installer replaces it makes the installer fail
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{UNINSTALL}\{name}") as key:
                return winreg.QueryValueEx(key, "DisplayVersion")[0]
        except FileNotFoundError:
            return None
    return plistlib.loads((PROGRAM.parents[1] / "Info.plist").read_bytes())["CFBundleShortVersionString"]


def program_version() -> str:
    """The version of the program file. Only once the installer is done with it."""
    if not WINDOWS:
        return installed()
    command = f"(Get-Item '{PROGRAM}').VersionInfo.ProductVersion"
    return subprocess.run(["powershell", "-NoProfile", command], capture_output=True, text=True).stdout.strip()


def old_app_is_gone() -> bool:
    leftovers = installed("Agent town") or OLD_PROGRAM.parent.exists() or (START_MENU / "Agent town.lnk").exists()
    return not leftovers and (START_MENU / "MomenTown.lnk").exists()


def start() -> None:
    subprocess.Popen([OLD_PROGRAM] if WINDOWS else ["open", OLD_PROGRAM.parents[2]])


def stop() -> None:
    subprocess.run(["taskkill", "/F", "/IM", OLD_PROGRAM.name] if WINDOWS else ["pkill", "-9", "-x", OLD_PROGRAM.name], check=True)
    wait("the town has stopped", lambda: not answers())


def answers() -> bool:
    try:
        return urllib.request.urlopen("http://127.0.0.1:8765/api/state", timeout=2).status == 200
    except OSError:
        return False


def press_first_button() -> bool:
    """Press "Update" or "OK" in the app's question. False while there is none."""
    if not WINDOWS:
        script = f"""tell application "System Events" to tell process "{OLD_PROGRAM.name}"
            repeat with w in windows
                if exists sheet 1 of w then set w to sheet 1 of w
                repeat with b in buttons of w
                    if name of b is "Update" or name of b is "OK" then
                        click b
                        return "pressed"
                    end if
                end repeat
            end repeat
        end tell"""
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if result.stderr:
            print("  ", result.stderr.strip())
        return "pressed" in result.stdout
    user32 = ctypes.windll.user32
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowExW.restype = ctypes.c_void_p
    question = user32.FindWindowExW(None, None, "#32770", None)
    while question:
        title = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(ctypes.c_void_p(question), title, 200)
        if title.value.startswith("MomenTown") and user32.IsWindowVisible(ctypes.c_void_p(question)):
            print("   question:", title.value)
            for button in (1000, 1):  # the dialog library's number for a first button with its own text, then plain OK
                user32.PostMessageW(question, 0x0466, button, 0)  # TDM_CLICK_BUTTON
            return True
        question = user32.FindWindowExW(None, question, "#32770", None)
    return False


def screenshot(name: str) -> None:
    if WINDOWS:
        code = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b = [Windows.Forms.SystemInformation]::VirtualScreen;"
            "$p = New-Object Drawing.Bitmap $b.Width, $b.Height; [Drawing.Graphics]::FromImage($p).CopyFromScreen(0, 0, 0, 0, $p.Size);"
            f"$p.Save('{OUT.parent / name}')"
        )
        subprocess.run(["powershell", "-NoProfile", code])
    else:
        subprocess.run(["screencapture", "-x", name], cwd=OUT.parent)


def wait(what: str, ready, seconds: int = 90) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            print("ok:", what, flush=True)
            return
        time.sleep(1)
    screenshot("failed.png")
    sys.exit(f"FAILED: {what}")


def main() -> None:
    if not os.environ.get("CI"):
        sys.exit("This is only for GitHub's machines.")
    shutil.copytree(OUT, SERVED)
    latest("http://{}:{}".format(*ADDRESS), SERVED)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SERVED)
    threading.Thread(target=http.server.ThreadingHTTPServer(ADDRESS, handler).serve_forever, daemon=True).start()
    update = SERVED / f"MomenTown_{version()}_{UPDATES['windows-x86_64' if WINDOWS else 'darwin-aarch64']}"
    good = update.read_bytes()

    install_old()
    wait(f"{OLD} is installed", lambda: installed("Agent town") == OLD)
    update.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
    start()
    wait("the town answers", answers)
    time.sleep(5)
    screenshot("question.png")
    wait("it offers the damaged update", press_first_button)
    time.sleep(5)
    screenshot("refused.png")
    wait("it says the damaged update was not installed", press_first_button)
    wait(f"it is still {OLD}", lambda: installed("Agent town") == OLD and answers())
    stop()

    update.write_bytes(good)
    (DATA / "kept.txt").write_text("kept")
    start()
    wait("the town answers again", answers)
    time.sleep(3)
    wait("it offers the good update", press_first_button)
    wait(f"{version()} is installed", lambda: installed() == version())
    wait("the new version opened by itself and answers", answers)
    wait(f"its program file is {version()}", lambda: program_version() == version())
    if WINDOWS:
        wait("Agent town is gone, and MomenTown is in the Start menu", old_app_is_gone)
    time.sleep(5)
    screenshot("updated.png")
    wait("chats and files are still there", lambda: (DATA / "kept.txt").exists() and (DATA / "town.db").exists() and (DATA / "server.log").exists())


main()
