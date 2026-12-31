$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. .\env.ps1
$env:QT_QPA_PLATFORM = 'offscreen'
@'
from pathlib import Path
from struct import pack
from PySide6.QtWidgets import QApplication
from views import icon
app=QApplication([])
b=Path(".dev")
ico=bytearray(pack("<HHH",0,1,5))
data=bytearray()
for s in (16,24,32,48,128):
    icon("logo").pixmap(s,s).save(str(b/"logo.png"))
    raw=(b/"logo.png").read_bytes()
    ico += pack("<BBBBHHII",s,s,0,0,1,32,len(raw),86+len(data))
    data += raw
(b/"app.ico").write_bytes(ico+data)
'@ | & $python -B -
if ($LASTEXITCODE) { throw "Failed to build icon" }
# This Python runtime opens a CA policy file next to ssl.py on every TLS connection.
$sslPolicy = & $python -B -c "import ssl; from pathlib import Path; ssl.create_default_context(); print(Path(ssl.__file__).with_name('codex-rejected-cas.pem'))"
if ($LASTEXITCODE) { throw "Python TLS initialization failed" }
$sslFiles = @()
if (Test-Path -LiteralPath $sslPolicy) {
    $sslFiles = @('--add-data', "$sslPolicy;.")
}
& $python -B -m PyInstaller --noconfirm --onedir --windowed --contents-directory components --name LinkToMedia --icon "$work\app.ico" --specpath .dev --workpath .dev\build --distpath .dev\dist --log-level WARN @sslFiles --add-binary "$work\tools\ffmpeg.exe;." --add-data "$work\tools\LICENSE;ffmpeg-license" --exclude-module tkinter --exclude-module unittest.mock --exclude-module PySide6.QtQmlCompiler main.py
if ($LASTEXITCODE) { throw "Failed to package" }
if ($sslFiles.Count -and !(Test-Path -LiteralPath "$work\dist\LinkToMedia\components\codex-rejected-cas.pem")) {
    throw "The packaged TLS policy file is missing"
}



# Copy the portable release. Qt Quick UI modules and developer-only resources are unused.
@'
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns
import sys
base=Path('.dev/dist/LinkToMedia')
copytree(base/'components','components',dirs_exist_ok=True,
         ignore=ignore_patterns('*.debug.pak','*.debug.bin','qml','qmltooling'))
for pkg in Path('.dev/venv/Lib/site-packages').glob('*.dist-info'):
    if (pkg/'licenses').is_dir():
        copytree(pkg/'licenses',Path('components/licenses')/pkg.stem, dirs_exist_ok=True)
copy2(Path(sys.base_prefix)/'LICENSE.txt','components/licenses/Python-LICENSE.txt')
copy2('licenses/LGPL-3.0.txt','components/licenses/LGPL-3.0.txt')
copy2(base/'LinkToMedia.exe','LinkToMedia.exe')
'@ | & $python -B -
if ($LASTEXITCODE) { throw "Failed to copy release" }
