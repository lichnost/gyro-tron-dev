#include "blob_save.h"

#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#ifdef _WIN32
#include <direct.h>
#endif

// esp_rom_crc32_le is the CRC-32 the loader checks packages with; the host tests carry
// their own copy with the same behaviour (tests/stubs/esp_rom_crc.h).
#include "esp_rom_crc.h"

#define HEADER 12
#define FIRST_DELAY_US (1 * 1000 * 1000)
#define MAX_DELAY_US (256 * 1000 * 1000)

#pragma pack(push, 1)
typedef struct {
    uint32_t magic;
    uint16_t version, size;
    uint32_t crc;
} header_t;
#pragma pack(pop)

// Makes the folder and whatever folders lead to it: mkdir is one level at a time, and the
// saves root does not exist until the first game saves.
static void mkdir_once(const char *path)
{
    char part[208];
    snprintf(part, sizeof(part), "%s", path);
    for (char *slash = strchr(part + 1, '/'); slash; slash = strchr(slash + 1, '/')) {
        *slash = 0;
#ifdef _WIN32
        _mkdir(part);
#else
        mkdir(part, 0775);
#endif
        *slash = '/';
    }
#ifdef _WIN32
    _mkdir(part);
#else
    mkdir(part, 0775);
#endif
}

uint32_t tat_blob_id_hash(const char *id)
{
    uint32_t h = 2166136261u;
    for (; id && *id; id++) {
        h ^= (uint8_t)*id;
        h *= 16777619u;
    }
    return h;
}

bool tat_blob_init(tat_blob_store_t *st, const char *dir, uint32_t magic, uint16_t version,
                   uint8_t *scratch)
{
    memset(st, 0, sizeof(*st));
    if (!scratch || !dir) return false;
    if (snprintf(st->dir, sizeof(st->dir), "%s", dir) >= (int)sizeof(st->dir)) return false;
    st->magic = magic;
    st->version = version;
    st->scratch = scratch;
    mkdir_once(st->dir);
    return true;
}

// A key becomes part of a file name, so it is a name and nothing else: letters, digits,
// dash and underscore, short enough for the FAT's 8.3-free long names to carry as
// "<key>.sav". A slash or a dot-dot would reach outside the game's folder.
static bool key_ok(const char *key, char *out)
{
    if (!key || !key[0]) return false;
    size_t n = strlen(key);
    if (n >= TAT_BLOB_NAME - 4) return false;
    for (size_t i = 0; i < n; i++) {
        const char c = key[i];
        const bool good = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                          c == '_' || c == '-';
        if (!good) return false;
    }
    memcpy(out, key, n + 1);
    return true;
}

// The keys a game has used this session, so "a few per game" is a number and not a hope.
static bool key_admitted(tat_blob_store_t *st, const char *key)
{
    for (int i = 0; i < st->key_count; i++)
        if (strcmp(st->keys[i], key) == 0) return true;
    if (st->key_count >= TAT_BLOB_KEYS) return false;
    snprintf(st->keys[st->key_count], TAT_BLOB_NAME, "%s", key);
    st->key_count++;
    return true;
}

static void path_of(const tat_blob_store_t *st, const char *key, const char *ext, char *out, size_t n)
{
    snprintf(out, n, "%s/%s%s", st->dir, key, ext);
}

// The crc of a file image in `data`: the three leading fields, then the payload - the
// crc field between them is left out, whatever it holds.
static uint32_t file_crc(const uint8_t *data, uint16_t size)
{
    uint32_t crc = esp_rom_crc32_le(0, data, 8);
    return esp_rom_crc32_le(crc, data + HEADER, size);
}

// Reads the whole file into the scratch buffer: header followed by payload. Answers what
// the file turned out to be.
static tat_blob_err_t read_file(tat_blob_store_t *st, const char *key, header_t **head, uint8_t **payload,
                                size_t *payload_len)
{
    char path[216];
    path_of(st, key, ".sav", path, sizeof(path));
    *head = NULL;
    *payload = NULL;
    *payload_len = 0;
    FILE *f = fopen(path, "rb");
    if (!f) return TAT_BLOB_OK;   // nothing stored: not an error
    size_t got = fread(st->scratch, 1, TAT_BLOB_SCRATCH, f);
    const bool short_read = ferror(f) != 0;
    fclose(f);
    if (short_read || got < HEADER || got >= TAT_BLOB_SCRATCH) return TAT_BLOB_CORRUPT;
    header_t *h = (header_t *)st->scratch;
    const size_t total = HEADER + h->size;
    if (h->magic != st->magic || h->size > TAT_BLOB_MAX || got != total) return TAT_BLOB_CORRUPT;
    const uint32_t stored_crc = h->crc;
    const uint32_t crc = file_crc(st->scratch, h->size);
    if (crc != stored_crc) return TAT_BLOB_CORRUPT;
    *head = h;
    *payload = st->scratch + HEADER;
    *payload_len = h->size;
    return TAT_BLOB_OK;
}

// A stored save the running package must not touch. Version 0 is "not known": nothing is
// ever newer than it, and it is never newer than anything.
static bool stored_is_newer(const tat_blob_store_t *st, const header_t *h)
{
    return st->version != 0 && h->version > st->version;
}

static bool write_pending(tat_blob_store_t *st)
{
    char path[216], tmp[216];
    path_of(st, st->pending_key, ".sav", path, sizeof(path));
    path_of(st, st->pending_key, ".tmp", tmp, sizeof(tmp));
    // The folder may have gone with a storage format since the store was opened.
    mkdir_once(st->dir);
    bool ok = false;
    FILE *f = fopen(tmp, "wb");
    if (f) {
        ok = fwrite(st->scratch, 1, (size_t)st->pending_len, f) == (size_t)st->pending_len;
        if (fclose(f) != 0) ok = false;
    }
    // FatFS will not rename over an existing file, so the old save goes first. The window
    // between the two is a power cut that loses this key's save, not every key's.
    if (ok && remove(path) != 0 && errno != ENOENT) ok = false;
    if (ok && rename(tmp, path) != 0) ok = false;
    // Only our own partial file goes: POSIX remove() takes a directory too (rmdir), and
    // cleaning the blocker out of tmp's place would turn the failed write into a landed one.
    if (!ok && f) remove(tmp);
    return ok;
}

static void schedule(tat_blob_store_t *st, int64_t now_us, bool first)
{
    st->retry_delay_us = first ? FIRST_DELAY_US : st->retry_delay_us * 2;
    if (st->retry_delay_us > MAX_DELAY_US) st->retry_delay_us = MAX_DELAY_US;
    st->retry_at_us = now_us + st->retry_delay_us;
}

int tat_blob_get(tat_blob_store_t *st, const char *key, void *buf, size_t max)
{
    char name[TAT_BLOB_NAME];
    st->last_error = TAT_BLOB_OK;
    if (!st->scratch || !key_ok(key, name)) {
        st->last_error = TAT_BLOB_REFUSED;
        return -1;
    }
    header_t *h;
    uint8_t *p;
    size_t len;
    const tat_blob_err_t r = read_file(st, name, &h, &p, &len);
    // A torn or foreign file reads as nothing stored: the game starts from its defaults,
    // and the next save writes over it.
    if (r != TAT_BLOB_OK) {
        st->last_error = r;
        return 0;
    }
    if (!h) return 0;
    if (stored_is_newer(st, h)) {
        st->last_error = TAT_BLOB_NEWER;
        return 0;
    }
    if (len > max) {
        st->last_error = TAT_BLOB_READ_FAILED;
        return -1;
    }
    if (len) memcpy(buf, p, len);
    return (int)len;
}

bool tat_blob_set(tat_blob_store_t *st, const char *key, const void *buf, size_t len, int64_t now_us)
{
    char name[TAT_BLOB_NAME];
    st->last_error = TAT_BLOB_OK;
    // Zero length is how a game would erase its progress by accident (an uninitialised
    // struct, a save called before the first level). It is not a request the store takes.
    if (!st->scratch || !buf || len == 0 || !key_ok(key, name) || len > TAT_BLOB_MAX ||
        !key_admitted(st, name)) {
        st->last_error = TAT_BLOB_REFUSED;
        return false;
    }
    header_t *h;
    uint8_t *p;
    size_t old_len;
    read_file(st, name, &h, &p, &old_len);   // corrupt reads as nothing, and is overwritten
    if (h && stored_is_newer(st, h)) {
        st->last_error = TAT_BLOB_NEWER;
        return false;
    }
    // Same bytes as are already there: no write, and nothing left pending either.
    if (h && old_len == len && memcmp(p, buf, len) == 0) {
        if (st->pending_len && strcmp(st->pending_key, name) == 0) st->pending_len = 0;
        return true;
    }
    // Only one key waits at a time. A second failing key drops the first: its bytes were
    // refused once already, and the newest save is the one the player expects to find.
    if (st->pending_len && strcmp(st->pending_key, name) != 0) {
        st->pending_len = 0;
        st->last_error = TAT_BLOB_WRITE_FAILED;   // logged by the caller as the loss it is
    }
    if (st->pending_len) {
        // The same key failed a moment ago: keep the newest bytes and wait out the delay
        // rather than hammering a full disk once a frame.
        if (now_us < st->retry_at_us) {
            header_t *ph = (header_t *)st->scratch;
            ph->size = (uint16_t)len;
            memcpy(st->scratch + HEADER, buf, len);
            ph->crc = file_crc(st->scratch, (uint16_t)len);
            st->pending_len = HEADER + (int)len;
            st->last_error = TAT_BLOB_WRITE_FAILED;
            return false;
        }
    }
    // read_file has just used the scratch for the old contents; build the new file in it.
    header_t nh;
    nh.magic = st->magic;
    nh.version = st->version;
    nh.size = (uint16_t)len;
    nh.crc = 0;
    memcpy(st->scratch, &nh, HEADER);
    memcpy(st->scratch + HEADER, buf, len);
    nh.crc = file_crc(st->scratch, (uint16_t)len);
    memcpy(st->scratch, &nh, HEADER);
    snprintf(st->pending_key, sizeof(st->pending_key), "%s", name);
    st->pending_len = HEADER + (int)len;
    if (write_pending(st)) {
        st->pending_len = 0;
        return true;
    }
    st->last_error = TAT_BLOB_WRITE_FAILED;
    schedule(st, now_us, true);
    return false;
}

bool tat_blob_tick(tat_blob_store_t *st, int64_t now_us, bool force)
{
    if (!st->pending_len) return true;
    if (!force && now_us < st->retry_at_us) return false;
    if (write_pending(st)) {
        st->pending_len = 0;
        return true;
    }
    schedule(st, now_us, st->retry_delay_us == 0);
    return false;
}
