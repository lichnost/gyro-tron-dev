#!/usr/bin/env bash
# gyro-tron-dev - one-shot environment setup (Unix).
#
# Detects what the toolkit needs, installs what is missing, prints what cannot be
# installed automatically, and finishes with selftest.py as the readiness check.
# The twin for Windows shells is setup.ps1 beside this file - same checks, same text.
#
#     ./setup.sh [--python <path>] [--skip-compiler] [--check-only] [--offline <dir>]
#
# What is installed when missing: Python 3.8+ (the distro's package manager or brew),
# Pillow + numpy + pyserial (pip), a C/C++ compiler (gcc/clang via the same package
# manager). Xtensa (only .tat packaging needs it) and dotnet (only installing to a
# watch needs it) are optional and printed by hand.
#
# --offline <dir> points at a folder of staged public archives and makes pip use them
# before the network (--no-index --find-links; *.whl files, e.g. Pillow, numpy and
# pyserial wheels for this platform). This is the way to set a machine up where the
# network is slow or metered; python and the compiler on Unix come from the distro's
# own repositories and still need the network.
set -u

SAY() { printf '%s\n' "$*"; }
HAVE() { command -v "$1" >/dev/null 2>&1; }

python_arg=""
skip_compiler=0
check_only=0
offline=""
while [ $# -gt 0 ]; do
    case "$1" in
        --python) python_arg="$2"; shift 2 ;;
        --python=*) python_arg="${1#--python=}"; shift ;;
        --skip-compiler) skip_compiler=1; shift ;;
        --check-only) check_only=1; shift ;;
        --offline) offline="$2"; shift 2 ;;
        --offline=*) offline="${1#--offline=}"; shift ;;
        *) SAY "unknown flag: $1"; exit 2 ;;
    esac
done

PKG=""
if HAVE apt-get; then PKG="apt"; elif HAVE brew; then PKG="brew"; fi
# apt wants root; a root shell (a container, a provisioned server) has no sudo to call.
SUDO=""
if [ "$(id -u)" != "0" ] && HAVE sudo; then SUDO="sudo"; fi

# ---------------------------------------------------------------- python
PYARGS=""
if [ -n "$python_arg" ]; then
    PYARGS="$python_arg"
else
    for c in python3 python; do
        if HAVE "$c"; then PYARGS="$c"; break; fi
    done
fi
pyver=""
if [ -n "$PYARGS" ]; then
    pyver=$("$PYARGS" -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>/dev/null | tail -1)
fi
if [ -n "$pyver" ]; then
    major=${pyver%%.*}; minor=${pyver#*.}
    if [ "$major" -lt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -lt 8 ]; }; then
        SAY "python $pyver is too old (3.8+ needed) - installing a newer one"
        PYARGS=""
    fi
fi
if [ -z "$PYARGS" ]; then
    SAY "python not found - installing python3"
    if [ "$PKG" = "apt" ]; then
        $SUDO apt-get update && $SUDO apt-get install -y python3 python3-pip
    elif [ "$PKG" = "brew" ]; then
        brew install python3
    else
        SAY "no apt, no brew - install python3 by hand and re-run this script"
        exit 1
    fi
    for c in python3 python; do
        if HAVE "$c"; then PYARGS="$c"; break; fi
    done
    [ -n "$PYARGS" ] || { SAY "python did not come up - install it by hand and re-run"; exit 1; }
    pyver=$("$PYARGS" -c "import sys; print('%d.%d' % sys.version_info[:2])" | tail -1)
fi
SAY "python $pyver found ($PYARGS)"

# ---------------------------------------------------------------- packages
need=""
"$PYARGS" -c "import PIL, numpy" 2>/dev/null || need="$need pillow numpy"
"$PYARGS" -c "import serial" 2>/dev/null || need="$need pyserial"
if [ -n "$need" ]; then
    SAY "pip install${need}"
    if [ -n "$offline" ] && ls "$offline"/*.whl >/dev/null 2>&1; then
        SAY "using the staged wheels from $offline"
        "$PYARGS" -m pip install --quiet --no-index --find-links "$offline" $need \
            || "$PYARGS" -m pip install --quiet --break-system-packages --no-index --find-links "$offline" $need \
            || { SAY "pip install from the staged wheels failed - install${need} by hand"; exit 1; }
    else
        "$PYARGS" -m pip install --quiet $need \
            || "$PYARGS" -m pip install --quiet --break-system-packages $need \
            || { SAY "pip install failed - install${need} by hand"; exit 1; }
    fi
else
    SAY "pillow, numpy, pyserial already present"
fi

# ---------------------------------------------------------------- compiler
if [ "$skip_compiler" -eq 0 ]; then
    cc=""
    for c in gcc clang cc; do
        if HAVE "$c"; then cc="$c"; break; fi
    done
    if [ -n "$cc" ]; then
        SAY "$cc found ($(command -v "$cc")) - the emulator uses it on this machine"
    else
        SAY "no C/C++ compiler - installing gcc (the emulator's preferred compiler)"
        if [ "$PKG" = "apt" ]; then
            $SUDO apt-get update && $SUDO apt-get install -y build-essential
        elif [ "$PKG" = "brew" ]; then
            brew install gcc
        else
            SAY "no apt, no brew - install gcc by hand and re-run"
            exit 1
        fi
        if HAVE gcc || HAVE cc; then SAY "gcc now available"; else SAY "gcc still not on PATH - install it by hand"; exit 1; fi
    fi
fi

# ---------------------------------------------------------------- what is printed, not installed
if [ ! -d "$HOME/.espressif/tools/xtensa-esp-elf" ]; then
    SAY ""
    SAY "xtensa toolchain not found (optional - only .tat packaging needs it):"
    SAY "  install ESP-IDF, or just the toolchain, into ~/.espressif/tools/xtensa-esp-elf"
    SAY "  (https://docs.espressif.com/projects/esp-idf - the esp-idf installer);"
    SAY "  compile/screenshot testing never needs it."
fi
if ! HAVE dotnet; then
    SAY ""
    SAY "dotnet not found (optional - only publishing the manager needs it):"
    SAY "  install the .NET SDK by hand, or skip - install via the manager GUI."
fi

# ---------------------------------------------------------------- the manager, published once
# cli.py install runs gyrotron-manager from the user tools folder (or PATH) - never
# `dotnet run` against the sdk's copy, which would compile bin/ and obj/ into the
# read-only plugin.
TOOLS="$HOME/.gyro-tron-dev/tools"
if [ -d "sdk/app/GyroTron.Manager" ] && HAVE dotnet && [ ! -x "$TOOLS/gyrotron-manager" ]; then
    rid="linux-x64"
    case "$(uname -s)/$(uname -m)" in
        Darwin/arm64) rid="osx-arm64" ;;
        Darwin/x86_64) rid="osx-x64" ;;
    esac
    SAY ""
    SAY "publishing gyrotron-manager to $TOOLS (dotnet found)"
    mkdir -p "$TOOLS"
    if dotnet publish sdk/app/GyroTron.Manager -c Release -r "$rid" --self-contained false \
        -o "$TOOLS" >/dev/null 2>&1 && [ -x "$TOOLS/gyrotron-manager" ]; then
        SAY "  published ($rid)"
        case ":$PATH:" in
            *":$TOOLS:"*) ;;
            *) SAY "  add it to PATH for new shells: export PATH=\"$TOOLS:\$PATH\"" ;;
        esac
    else
        SAY "  publish failed - cli.py install prints how to do it by hand"
    fi
fi

# ---------------------------------------------------------------- readiness
if [ "$check_only" -eq 1 ]; then SAY "check-only: done"; exit 0; fi
SAY ""
SAY "running the self-test (the readiness check)..."
"$PYARGS" selftest.py
exit $?
