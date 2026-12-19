// The emulator's game build force-includes this (before any game source), so a
// game's fixture hook (tat/tat_api.h's docs, debug hooks) leaves the library: MSVC
// exports only annotated symbols, and the Python driver finds tat_dbg by name. GCC
// exports globals from a shared library by default; there the define is a no-op.
#pragma once

#if defined(_WIN32) && defined(_MSC_VER)
#define tat_dbg __declspec(dllexport) tat_dbg
#endif
