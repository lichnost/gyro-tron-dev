// Blob saves for a game: a few small byte arrays under string keys, each one a file.
//
// The console owns the envelope and the game never sees it: a game hands over bytes and
// gets the same bytes back, or nothing. The file is
//
//     magic u32 | version u16 | size u16 | crc32 u32 | payload
//
// with the crc over everything before it. The magic is the game id's hash and the version
// the package's, so a file left by another game, by a torn write, or by a newer build is
// told apart from the bytes this game wrote:
//
//   - a save from a NEWER package version is never handed out, overwritten or erased. The
//     game plays from nothing, and the file waits for the update to come back.
//   - a file whose crc or magic does not check out reads as "nothing stored".
//   - a zero-length write stores nothing and erases nothing.
//
// Writes go to a temporary name and are renamed into place, so a power cut leaves the old
// save rather than half of the new one. A write whose bytes are already on disk is
// skipped (flash wears out, and NVS/FAT rewrites cost seconds at the wrong moment), and a
// write that failed stays pending: it is retried no sooner than a doubling delay, and the
// latest bytes for that key are the ones that land.
//
// No ESP-IDF here - plain C and stdio, so the host tests run it against a real folder.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TAT_BLOB_MAX 4096      // payload bytes per blob
#define TAT_BLOB_KEYS 8        // keys one game may hold
#define TAT_BLOB_NAME 16       // a key's name, NUL included

// One work buffer for a store: the bytes being compared or retried. The owner supplies
// it (in PSRAM on the watch), so nothing this size sits in internal RAM.
#define TAT_BLOB_SCRATCH (TAT_BLOB_MAX + 16)

typedef struct tat_blob_store {
    char dir[192];   // a host checkout nests far deeper than the watch's /data
    uint32_t magic;
    uint16_t version;
    uint8_t *scratch;
    char keys[TAT_BLOB_KEYS][TAT_BLOB_NAME];
    int key_count;
    char pending_key[TAT_BLOB_NAME];
    int pending_len;          // 0: nothing pending
    int64_t retry_at_us;
    int64_t retry_delay_us;
    int last_error;           // tat_blob_err_t, for the owner to log
} tat_blob_store_t;

typedef enum {
    TAT_BLOB_OK = 0,
    TAT_BLOB_WRITE_FAILED,    // the file could not be written; it is pending
    TAT_BLOB_READ_FAILED,     // the file exists and could not be read
    TAT_BLOB_CORRUPT,         // it read, and is not what it says it is
    TAT_BLOB_REFUSED,         // key name, size or quota: the game asked for what it cannot have
    TAT_BLOB_NEWER,           // a newer package's save is there; left alone
} tat_blob_err_t;

// `dir` is created if needed. `version` 0 means "not known": no version rule is applied.
// False when the folder cannot be made.
bool tat_blob_init(tat_blob_store_t *st, const char *dir, uint32_t magic, uint16_t version,
                   uint8_t *scratch);

// FNV-1a, the id hash that tells one game's files from another's under the same folder.
uint32_t tat_blob_id_hash(const char *id);

// The bytes stored under `key`, 0 when nothing usable is (including a newer build's), -1
// when it could not be read. `buf` is left alone unless the answer is positive. A stored
// blob larger than `max` answers -1 rather than handing over a truncated one.
int tat_blob_get(tat_blob_store_t *st, const char *key, void *buf, size_t max);

// True when the bytes are on disk afterwards. False leaves them pending (WRITE_FAILED) or
// refuses them outright (REFUSED, NEWER). `now_us` is the same clock tick() is given.
bool tat_blob_set(tat_blob_store_t *st, const char *key, const void *buf, size_t len, int64_t now_us);

// Retries what is due. True when nothing is pending afterwards. `force` ignores the
// delay, for the last call before a game goes away.
bool tat_blob_tick(tat_blob_store_t *st, int64_t now_us, bool force);

#ifdef __cplusplus
}
#endif
