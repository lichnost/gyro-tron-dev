// Loading a game that was not built into the firmware.
//
// A .tat is a header, a section table and the sections (docs/reference/GAME_API.md section 2). The
// one that matters here is CODE: a relocatable ELF, linked as one contiguous image at
// address 0 with the relocations kept. Section 6.1 explains why that leaves almost nothing
// to do - every branch and call inside the image is already correct, so the loader copies
// the image somewhere, adds the load address to the absolute references, points the few
// outward calls at the console's own libc, and hands back the game's descriptor.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "loader/sig.h"
#include "tat/tat_api.h"

#ifdef __cplusplus
extern "C" {
#endif

// A hard cap for the tables that describe installed games (the carousel's, the store's,
// the USB link's list). Not a storage limit - a game installs while storage_can_fit()
// says the package and its saves have room - but everything that names a game holds
// LOADER_MAX_GAMES of them, so bumping it costs real RAM. The tables live in PSRAM,
// which has room to spare; the cap is the guard on that growth, not on the drive.
#define LOADER_MAX_GAMES 50

// What the launcher needs to show an installed game without loading a byte of its code.
typedef struct {
    char path[96];     // where the .tat lives on storage
    char id[16];
    char name[24];
    char author[24];
    uint16_t version;
    uint16_t api_major, api_minor;
    uint8_t accent_r, accent_g, accent_b;
    uint32_t size;     // the whole file, for showing and for uninstalling
    uint32_t stamp;    // the header's CRC, which covers every section's: differs if the file does
    bool runnable;     // false when this console cannot satisfy its API version
} loader_entry_t;

// Read every package in the games folder. Cheap: headers only, no code. Returns how many
// were found, which is also how many entries were filled in.
int loader_scan(loader_entry_t *out, int max);

// The same facts about a package that is already in memory - a factory copy carried in the
// firmware, say. `path` is left empty. False if it is not a sound package.
bool loader_inspect(const uint8_t *buf, size_t len, loader_entry_t *out);

// A package's own icon: the PNG from its ICON section, copied out so the file can be
// closed. NULL if it has none or is not a sound package. Give it back with loader_free().
// Like the scan, this never touches the game's code.
uint8_t *loader_read_icon(const char *path, size_t *len);
void loader_free(void *p);

// The folder installed packages live in, under the storage root. Sending a .tat here is
// what installing IS - there is no separate install command, and deleting the file is
// the uninstall.
const char *loader_games_dir(void);

// A loaded game: the memory it lives in and the descriptor to run it with.
typedef struct loader_game loader_game_t;

// Read `path`, check it, put its code in memory and relocate it. Returns NULL and logs
// why on any failure - a bad package must never take the console down with it.
loader_game_t *loader_open(const char *path);

// The descriptor to hand to tat::HostedGame. Valid until loader_close.
const tat_game_t *loader_descriptor(loader_game_t *g);

// A packaged game's files, read from its .tat on demand rather than held in memory -
// a multi-MB asset bundle must not have to be resident for the game to run.
int loader_asset_count(loader_game_t *g);
const char *loader_asset_name(loader_game_t *g, int i);   // NUL-terminated, owned by the loader
size_t loader_asset_size(loader_game_t *g, int i);
int loader_asset_read(loader_game_t *g, int i, size_t skip, void *dst, size_t n);   // bytes, or -1

// An asset's bytes, whole and resident. The first ask reads them out of the package;
// after that the pointer is stable for the game's life, like the old resident tables.
const void *loader_asset_data(loader_game_t *g, int i, size_t *len);

// The package currently loaded and running, or NULL for a built-in game (or none).
// api->asset() uses this to tell a streamed package from a factory asset table.
loader_game_t *loader_resident(void);

// Give back the code, the assets and the mapping.
void loader_close(loader_game_t *g);

#ifdef __cplusplus
}
#endif
