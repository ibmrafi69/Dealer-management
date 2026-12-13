# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


project_root = Path(SPECPATH)
datas = [
    (str(project_root / 'templates'), 'templates'),
    (str(project_root / 'static'), 'static'),
]
if (project_root / 'app.ico').exists():
    datas.append((str(project_root / 'app.ico'), '.'))

media_root = project_root / 'media'
if media_root.exists():
    datas.append((str(media_root), 'seed_media'))

hiddenimports = collect_submodules('django.core.management.commands')
for app_name in ('config', 'dealers', 'products', 'sales', 'inventory', 'reports', 'godown_stock', 'partners', 'payroll'):
    hiddenimports.extend(collect_submodules(app_name))
    for resource_name in ('templates', 'static', 'locale'):
        resource_root = project_root / app_name / resource_name
        if resource_root.exists():
            datas.append((str(resource_root), str(Path(app_name) / resource_name)))

datas.extend(collect_data_files('django'))
hiddenimports.extend(['wsgiref', 'wsgiref.simple_server', 'wsgiref.handlers', 'django.contrib.staticfiles.handlers', 'socketserver'])

# PDF and Excel exports
hiddenimports.extend(collect_submodules('reportlab'))
datas.extend(collect_data_files('reportlab'))
hiddenimports.extend(collect_submodules('openpyxl'))
datas.extend(collect_data_files('openpyxl'))
hiddenimports.extend(collect_submodules('PIL'))
datas.extend(collect_data_files('PIL'))

a = Analysis(
    ['launcher.py'],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# PyInstaller discovers the development SQLite database from active settings.
# It must NEVER enter the distributable: installations use their own clean data/db.sqlite3.
a.datas = [entry for entry in a.datas if Path(entry[0]).name.lower() != "db.sqlite3"]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Dealer Management',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / 'app.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Dealer Management',
)
