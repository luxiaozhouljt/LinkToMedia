$root = $PSScriptRoot
$work = Join-Path $root '.dev'
foreach ($name in 'temp','cache','home','config','local','tools') {
    [void][IO.Directory]::CreateDirectory((Join-Path $work $name))
}
$env:TMP = $env:TEMP = $env:TMPDIR = Join-Path $work 'temp'
$env:HOME = $env:USERPROFILE = Join-Path $work 'home'
$env:APPDATA = Join-Path $work 'config'
$env:LOCALAPPDATA = Join-Path $work 'local'
$env:XDG_CACHE_HOME = Join-Path $work 'cache'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $work 'cache\pyinstaller'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PIP_CACHE_DIR = Join-Path $work 'cache\pip'
$env:PIP_CONFIG_FILE = 'NUL'
$env:PATH = "$work\tools;$work\venv\Scripts;$env:PATH"
$python = Join-Path $work 'venv\Scripts\python.exe'
