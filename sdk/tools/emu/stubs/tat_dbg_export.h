// The emulator's game build force-includes this (before any game source), so a
// game's fixture hook (tat/tat_api.h's docs, debug hooks) leaves the library and the
// Python driver finds tat_dbg by name. Every Windows compiler needs the annotation:
// a Windows DLL built from sources that also carry the emulator's dllexport'd hooks
// exports only annotated symbols, whatever the compiler - a mingw ld that sees one
// dllexport in the link drops its export-all default. On ELF (Linux) globals leave a
// shared library by default and the define stays out of the way.
#pragma once

#if defined(_WIN32) && (defined(_MSC_VER) || defined(__MINGW32__))
#define tat_dbg __declspec(dllexport) tat_dbg
#endif
