# gyro-tron-dev - one-shot environment setup (Windows).
#
# Detects what the toolkit needs, installs what is missing, prints what cannot be
# installed automatically, and finishes with selftest.py as the readiness check.
# The twin for bash shells is setup.sh beside this file - same checks, same text.
#
#     powershell -NoProfile -File setup.ps1 [-Python <path>] [-SkipCompiler] [-CheckOnly] [-Offline <dir>]
#
# What is installed when missing: Python 3.8+ (winget, then choco, then the python.org
# installer), Pillow + numpy + pyserial (pip), a C/C++ compiler (MSVC or gcc; winget,
# then choco, then a WinLibs gcc zip). Xtensa (only .tat packaging needs it) and
# dotnet (only installing to a watch needs it) are optional and printed by hand.
#
# -Offline <dir> points at a folder of staged public archives and makes the script use
# them before any network: a python.org installer exe, wheel files for pip
# (--no-index --find-links), and a compiler zip or exe (extracted, and the compiler's
# bin folder is added to the user PATH so it survives new shells). This is the way to
# set a machine up where the network is slow or metered: stage the files on any
# connected machine, carry the folder over, run with -Offline.
param(
    [string]$Python = "",
    [switch]$SkipCompiler,
    [switch]$CheckOnly,
    [string]$Offline = ""
)
$ErrorActionPreference = "Stop"

function Say($t) { Write-Host $t }
function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# The python command is one element (a path) or two ("py", "-3"); running it with more
# of its own arguments has to survive both shapes.
$pyArgs = @()
function InvokePy {
    # A native command's stderr becomes a terminating error under
    # ErrorActionPreference=Stop (PS 5.1), so the probes run with it relaxed.
    $eap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if ($script:pyArgs.Count -gt 1) { & $script:pyArgs[0] $script:pyArgs[1] @args; return }
        & $script:pyArgs[0] @args
    } finally {
        $ErrorActionPreference = $eap
    }
}

# ---------------------------------------------------------------- python
if ($Python) {
    $pyArgs = @($Python)
} else {
    foreach ($c in @("python", "python3")) {
        if (Have $c) { $pyArgs = @($c); break }
    }
    if (-not $pyArgs -and (Have py)) { $pyArgs = @("py", "-3") }
}
$pyVer = ""
if ($pyArgs) {
    try {
        $pyVer = (InvokePy -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null |
                  Select-Object -Last 1).ToString().Trim()
    } catch { $pyVer = "" }
}
if ($pyVer -and ([version]$pyVer -lt [version]"3.8")) {
    Say "python $pyVer is too old (3.8+ needed) - installing a newer one"
    $pyArgs = @()
}
if (-not $pyArgs) {
    Say "python not found - installing Python 3.12"
    $staged = if ($Offline) { Get-ChildItem -Path $Offline -Filter "python-3.*-amd64.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 } else { $null }
    if ($staged) {
        Say "using the staged installer: $($staged.Name)"
        $inst = $staged.FullName
        Start-Process -FilePath $inst -Wait -ArgumentList "/quiet","InstallAllUsers=0","PrependPath=1","Include_test=0"
    } elseif (Have winget) {
        winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements --silent
    } elseif (Have choco) {
        choco install python312 -y --no-progress
    } else {
        Say "no winget, no choco - downloading the python.org installer"
        $inst = Join-Path $env:TEMP "python-3.12.10-amd64.exe"
        Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" -OutFile $inst -UseBasicParsing
        Start-Process -FilePath $inst -Wait -ArgumentList "/quiet","InstallAllUsers=0","PrependPath=1","Include_test=0"
    }
    foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "python")) {
        if ($c -like "*python.exe" -and (Test-Path $c)) { $pyArgs = @($c); break }
        if ($c -eq "python" -and (Have python)) { $pyArgs = @("python"); break }
    }
    if (-not $pyArgs -and (Have py)) { $pyArgs = @("py", "-3") }
    if (-not $pyArgs) { Say "python did not come up - install it by hand and re-run this script"; exit 1 }
    $pyVer = (InvokePy -c "import sys; print('%d.%d' % sys.version_info[:2])" | Select-Object -Last 1).ToString().Trim()
}
Say "python $pyVer found ($($pyArgs -join ' '))"

# ---------------------------------------------------------------- packages
function PyHas($mod) {
    # 2>&1 into a sink: a module's absence prints a traceback, and under
    # ErrorActionPreference=Stop a native stderr line would kill the script.
    $null = InvokePy -c "import $mod" 2>&1
    return $LASTEXITCODE -eq 0
}
$need = @()
if (-not (PyHas "PIL") -or -not (PyHas "numpy")) { $need += "pillow"; $need += "numpy" }
if (-not (PyHas "serial")) { $need += "pyserial" }
if ($need) {
    Say "pip install $($need -join ' ')"
    $wheels = if ($Offline) { Get-ChildItem -Path $Offline -Filter "*.whl" -ErrorAction SilentlyContinue } else { $null }
    if ($wheels) {
        Say "using the staged wheels: $($wheels.Name -join ', ')"
        $null = InvokePy -m pip install --quiet --no-index --find-links $Offline @need 2>&1
    } else {
        $null = InvokePy -m pip install --quiet @need 2>&1
    }
    if ($LASTEXITCODE -ne 0) { Say "pip install failed - install $($need -join ' ') by hand"; exit 1 }
} else {
    Say "pillow, numpy, pyserial already present"
}

# ---------------------------------------------------------------- compiler
if (-not $SkipCompiler) {
    $cc = ""
    foreach ($c in @("gcc", "clang", "cl")) {
        if (Have $c) { $cc = $c; break }
    }
    if ($cc) {
        Say "$cc found ($((Get-Command $cc).Source)) - the emulator uses it on this machine"
    } else {
        Say "no C/C++ compiler - installing MinGW-w64 gcc (the emulator's preferred compiler)"
        $dst = "C:\w64devkit"
        $staged = $null
        if ($Offline) {
            $staged = Get-ChildItem -Path $Offline -ErrorAction SilentlyContinue |
                      Where-Object { $_.Name -match "winlibs.*\.zip$|w64devkit.*\.exe$" } | Select-Object -First 1
        }
        if ($staged) {
            Say "using the staged compiler archive: $($staged.Name)"
            if ($staged.Name -match "\.zip$") {
                Expand-Archive -Path $staged.FullName -DestinationPath $dst -Force
            } else {
                # a w64devkit self-extracting archive: -o aims it, -y answers its one prompt
                Start-Process -FilePath $staged.FullName -Wait -ArgumentList "-o$dst","-y"
            }
        } elseif (Have winget) {
            winget install -e --id BrechtSanders.WinLibs.POSIX.UCRT --accept-source-agreements --accept-package-agreements --silent
        } elseif (Have choco) {
            choco install mingw -y --no-progress
        } else {
            Say "no winget, no choco - downloading a WinLibs gcc (zip) from GitHub"
            $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/brechtsanders/winlibs_mingw/releases/latest"
            $asset = $rel.assets | Where-Object { $_.name -match "x86_64-posix-seh.*ucrt.*\.zip$" } | Select-Object -First 1
            if (-not $asset) { Say "could not pick a WinLibs asset - install gcc by hand and re-run"; exit 1 }
            $zip = Join-Path $env:TEMP $asset.name
            Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -UseBasicParsing
            Expand-Archive -Path $zip -DestinationPath $dst -Force
        }
        # A zip-installed gcc never reaches the PATH by itself, and the session's PATH
        # dies with this shell - persist it on the user PATH, or the toolkit loses the
        # compiler the moment this script is over.
        $bin = Get-ChildItem -Path $dst, "$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "C:\ProgramData\chocolatey", "C:\Program Files\mingw-w64", "C:\msys64" -Recurse -Filter "gcc.exe" -ErrorAction SilentlyContinue |
               Select-Object -First 1
        if ($bin) {
            $bindir = $bin.DirectoryName
            Say "gcc at $bindir"
            $env:PATH += ";" + $bindir
            $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
            if (($userPath -split ";") -notcontains $bindir) {
                [Environment]::SetEnvironmentVariable("Path", "$userPath;$bindir", "User")
                Say "added to the user PATH (new shells pick it up)"
            }
        }
        if (Have gcc) { Say "gcc now available" }
        else { Say "gcc still not on PATH - a new shell may be needed, or install it by hand"; exit 1 }
    }
}

# ---------------------------------------------------------------- what is printed, not installed
if (-not (Test-Path "C:\Espressif\tools\xtensa-esp-elf") -and -not (Test-Path "$env:USERPROFILE\.espressif\tools\xtensa-esp-elf")) {
    Say ""
    Say "xtensa toolchain not found (optional - only .tat packaging needs it):"
    Say "  install ESP-IDF, or just the toolchain, into C:\Espressif\tools\xtensa-esp-elf"
    Say "  (https://docs.espressif.com/projects/esp-idf - the Windows offline installer);"
    Say "  compile/screenshot testing never needs it."
}
if (-not (Have dotnet)) {
    Say ""
    Say "dotnet not found (optional - only publishing the manager needs it):"
    Say "  winget install Microsoft.DotNet.SDK.8, or skip - install via the manager GUI."
}

# ---------------------------------------------------------------- the manager, published once
# cli.py install runs gyrotron-manager from the user tools folder (or PATH) - never
# `dotnet run` against the sdk's copy, which would compile bin/ and obj/ into the
# read-only plugin.
$Tools = Join-Path $env:USERPROFILE ".gyro-tron-dev\tools"
if ((Test-Path "sdk\app\GyroTron.Manager") -and (Have dotnet) -and
    -not (Test-Path (Join-Path $Tools "gyrotron-manager.exe"))) {
    Say ""
    Say "publishing gyrotron-manager to $Tools (dotnet found)"
    New-Item -ItemType Directory -Force -Path $Tools | Out-Null
    # The apphost shim needs a runtime identifier; --self-contained false keeps it small.
    $pub = dotnet publish sdk\app\GyroTron.Manager -c Release -r win-x64 --self-contained false -o $Tools
    if ($LASTEXITCODE -eq 0 -and (Test-Path (Join-Path $Tools "gyrotron-manager.exe"))) {
        Say "  published (win-x64)"
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        if ((";$userPath;" -notlike "*;$Tools;*")) {
            [Environment]::SetEnvironmentVariable("Path", "$userPath;$Tools", "User")
            $env:PATH += ";" + $Tools
            Say "  added to the user PATH (new shells pick it up)"
        }
    } else {
        Say "  publish failed - cli.py install prints how to do it by hand"
    }
}

# ---------------------------------------------------------------- readiness
if ($CheckOnly) { Say "check-only: done"; exit 0 }
Say ""
Say "running the self-test (the readiness check)..."
InvokePy selftest.py
exit $LASTEXITCODE
