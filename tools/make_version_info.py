"""Generate version_info.txt (Windows file properties) for PyInstaller from APP_VERSION."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={tuple},
    prodvers={tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', 'SIFO'),
         StringStruct('FileDescription', 'SIFO GAME HUB'),
         StringStruct('FileVersion', '{dotted}'),
         StringStruct('InternalName', 'SIFO GAME HUB'),
         StringStruct('LegalCopyright', 'Copyright (c) SIFO'),
         StringStruct('OriginalFilename', 'SIFO GAME HUB.exe'),
         StringStruct('ProductName', 'SIFO GAME HUB'),
         StringStruct('ProductVersion', '{dotted}')])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def render(version: str) -> str:
    numbers = [int(n) for n in re.findall(r"\d+", version)][:4]
    numbers += [0] * (4 - len(numbers))
    return TEMPLATE.format(tuple=tuple(numbers), dotted=".".join(map(str, numbers)))


if __name__ == "__main__":
    from sifo_game_hub.config import APP_VERSION

    target = ROOT / "version_info.txt"
    target.write_text(render(APP_VERSION), encoding="utf-8")
    print("written", target)
