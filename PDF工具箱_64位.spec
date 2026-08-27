# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('D:\\Code\\pdftoolbox\\assets\\icon.ico', 'assets')]
binaries = [('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-conio-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-convert-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-environment-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-filesystem-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-heap-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-locale-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-math-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-multibyte-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-private-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-process-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-runtime-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-stdio-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-string-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-time-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\api-ms-win-crt-utility-l1-1-0.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\msvcp140.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\python3.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\ucrtbase.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\vcruntime140.dll', 'pymupdf'), ('D:\\Code\\pdftoolbox\\assets\\runtimes\\x64\\vcruntime140_1.dll', 'pymupdf')]
hiddenimports = []
tmp_ret = collect_all('pymupdf')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('tkinterdnd2')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


block_cipher = None


a = Analysis(
    ['D:\\Code\\pdftoolbox\\app\\main.py'],
    pathex=['D:\\Code\\pdftoolbox\\app'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='PDF工具箱_64位',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['D:\\Code\\pdftoolbox\\assets\\icon.ico'],
)
