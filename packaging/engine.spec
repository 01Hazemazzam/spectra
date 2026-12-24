# PyInstaller: uv run pyinstaller packaging/engine.spec --noconfirm --distpath build/engine --workpath build/pyinstaller
# One folder, not one file: a single file would unpack itself again for every worker process.
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ["engine_main.py"],
    pathex=["../backend"],
    hiddenimports=collect_submodules("spectra"),
    excludes=["tkinter", "IPython", "pytest", "hypothesis", "PyQt5", "PyQt6", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
# A console program without a window of its own: the desktop shell starts it hidden and reads stdout.
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="spectra-engine", console=True, upx=False)
COLLECT(exe, a.binaries, a.datas, name="spectra-engine", upx=False)
