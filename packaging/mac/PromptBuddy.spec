# PyInstaller recipe of the macOS app. Run from the repository's folder on a Mac:
#     python -m PyInstaller --noconfirm packaging/mac/PromptBuddy.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent.parent  # noqa: F821 – given by PyInstaller

a = Analysis([str(ROOT / "app.py")], pathex=[str(ROOT)],  # noqa: F821
             hiddenimports=["keyring.backends.macOS"], excludes=["tkinter"])
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Prompt Buddy", console=False)  # noqa: F821
coll = COLLECT(exe, a.binaries, a.datas, name="Prompt Buddy")  # noqa: F821
app = BUNDLE(coll, name="Prompt Buddy.app", icon=None, bundle_identifier="com.vibeprompting.promptbuddy",  # noqa: F821
             info_plist={
                 "LSUIElement": True,               # menu bar app, no Dock icon
                 "NSHighResolutionCapable": True,
                 "CFBundleShortVersionString": "0.2.0",
                 "NSDocumentsFolderUsageDescription":
                     "Prompt Buddy keeps your saved prompts and context cards in a folder you choose.",
             })
