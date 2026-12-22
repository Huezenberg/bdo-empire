"""Write the Windows version resource (name, version, author) that PyInstaller embeds.

usage: python installer/version_info.py 2.0.24 installer/version.txt
"""

import sys

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3F, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'Huezenberg'),
      StringStruct('FileDescription', 'BDO Empire'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'BDO Empire'),
      StringStruct('OriginalFilename', 'BDO Empire.exe'),
      StringStruct('ProductName', 'BDO Empire'),
      StringStruct('ProductVersion', '{version}'),
      StringStruct('Comments', 'https://github.com/Huezenberg/bdo-empire'),
    ])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])]),
  ],
)
"""

version, target = sys.argv[1:]
nums = (*(int(n) for n in version.split(".")), 0)
with open(target, "w", encoding="utf-8") as f:
    f.write(TEMPLATE.format(version=version, nums=nums))
