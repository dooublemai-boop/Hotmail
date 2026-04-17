# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all


flask_datas, flask_binaries, flask_hiddenimports = collect_all("flask")
jinja2_datas, jinja2_binaries, jinja2_hiddenimports = collect_all("jinja2")
werkzeug_datas, werkzeug_binaries, werkzeug_hiddenimports = collect_all("werkzeug")
click_datas, click_binaries, click_hiddenimports = collect_all("click")
blinker_datas, blinker_binaries, blinker_hiddenimports = collect_all("blinker")
itsdangerous_datas, itsdangerous_binaries, itsdangerous_hiddenimports = collect_all("itsdangerous")
markupsafe_datas, markupsafe_binaries, markupsafe_hiddenimports = collect_all("markupsafe")


datas = [
    ("templates", "templates"),
]
datas += flask_datas + jinja2_datas + werkzeug_datas + click_datas + blinker_datas + itsdangerous_datas + markupsafe_datas

binaries = []
binaries += flask_binaries + jinja2_binaries + werkzeug_binaries + click_binaries + blinker_binaries + itsdangerous_binaries + markupsafe_binaries

hiddenimports = []
hiddenimports += flask_hiddenimports + jinja2_hiddenimports + werkzeug_hiddenimports
hiddenimports += click_hiddenimports + blinker_hiddenimports + itsdangerous_hiddenimports + markupsafe_hiddenimports


a = Analysis(
    ["start_hotmail.pyw"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Hotmail账号管理",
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
    icon=["app_icon.ico"],
)
