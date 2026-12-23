"""Writes the version details Windows shows for SQE.exe (right click, Properties, Details).

build_exe.bat runs it before PyInstaller:  python tools/make_version_info.py build/sqe_version.txt
Everything comes from sqe/__init__.py, so the exe always carries the version it was built from.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sqe  # noqa: E402  (the path has to be set first)

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', {author!r}),
      StringStruct('FileDescription', {name!r}),
      StringStruct('FileVersion', {version!r}),
      StringStruct('InternalName', {short!r}),
      StringStruct('LegalCopyright', {license!r}),
      StringStruct('OriginalFilename', 'SQE.exe'),
      StringStruct('ProductName', {name!r}),
      StringStruct('ProductVersion', {version!r}),
      StringStruct('Comments', 'https://github.com/MarkuzJuniuz/SQE')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def four_numbers(version):
    """"0.41.868" -> (0, 41, 868, 0): Windows wants exactly four numbers."""
    numbers = []
    for part in re.findall(r"\d+", version):
        numbers.append(int(part))
    while len(numbers) < 4:
        numbers.append(0)
    return tuple(numbers[:4])


def copyright_line():
    """The copyright line of the LICENSE file, as it stands there."""
    for line in (ROOT / "LICENSE").read_text(encoding="utf-8").splitlines():
        if line.strip().lower().startswith("copyright"):
            return line.strip()
    return "See LICENSE.txt"


def main():
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    text = TEMPLATE.format(numbers=four_numbers(sqe.__version__), version=sqe.__version__, author=sqe.AUTHOR, name=sqe.APP_NAME,
                           short=sqe.SHORT, license=copyright_line())
    target.write_text(text, encoding="utf-8")
    print("Version details for", sqe.SHORT, sqe.__version__, "written to", target)


if __name__ == "__main__":
    main()
