# Packages the server as a folder. Build with: .venv\Scripts\pyinstaller town-server.spec --noconfirm
from PyInstaller.utils.hooks import copy_metadata

analysis = Analysis(["server.py"], datas=[("static", "static"), *copy_metadata("mcp")])


def without_claude(files):
    """Leave out the SDK's own claude.exe (329 MB): each PC uses the Claude Code it is signed in to."""
    return [file for file in files if "_bundled" not in file[0]]


program = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="town-server", console=True)
COLLECT(program, without_claude(analysis.binaries), without_claude(analysis.datas), name="town-server")
