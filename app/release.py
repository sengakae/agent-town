"""Steps of .github/workflows/release.yml. Finished files go in out/.

    python app/release.py version         prints the version in Cargo.toml
    python app/release.py collect         copies this system's installer and signed update there
    python app/release.py latest <url>    writes latest.json, which tells installed apps what is new
"""
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

APP = Path(__file__).parent
OUT = APP.parent / "out"
BUNDLE = APP / "target" / "release" / "bundle"
WINDOWS, MAC = "Windows_x64-setup.exe", "Mac_Apple-silicon"
UPDATES = {"windows-x86_64": WINDOWS, "darwin-aarch64": f"{MAC}.app.tar.gz"}  # the updater's names for them


def version() -> str:
    return re.search(r'^version = "(.+)"', (APP / "Cargo.toml").read_text(), re.M)[1]


def collect() -> None:
    OUT.mkdir(exist_ok=True)
    if sys.platform == "win32":
        kinds = {f"nsis/*_{version()}_*-setup.exe": WINDOWS, f"nsis/*_{version()}_*-setup.exe.sig": f"{WINDOWS}.sig"}
    else:
        kinds = {"dmg/*.dmg": f"{MAC}.dmg", "macos/*.tar.gz": f"{MAC}.app.tar.gz", "macos/*.sig": f"{MAC}.app.tar.gz.sig"}
    for pattern, name in kinds.items():
        (built,) = BUNDLE.glob(pattern)
        shutil.copy(built, OUT / f"Agent.town_{version()}_{name}")


def latest(url: str, folder: Path = OUT) -> None:
    platforms = {}
    for platform, name in UPDATES.items():
        file = folder / f"Agent.town_{version()}_{name}"
        if file.exists():
            signature = file.with_name(f"{file.name}.sig").read_text()
            platforms[platform] = {"url": f"{url}/{file.name}", "signature": signature}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    news = {"version": version(), "pub_date": now, "platforms": platforms}
    (folder / "latest.json").write_text(json.dumps(news, indent=2))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["version"]:
            print(version())
        case ["collect"]:
            collect()
        case ["latest", url]:
            latest(url)
        case _:
            sys.exit(__doc__)
