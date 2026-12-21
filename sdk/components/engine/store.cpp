#include "engine/store.h"

#include <atomic>
#include <cstring>

#include "esp_log.h"
#include "nvs.h"

namespace wc {

const char *TAG = "store";

namespace {

// Everything is written as i32, so a setting can grow from a flag to a 0..3 choice
// without the saved value becoming unreadable. Reading tries the narrower widths too:
// saved values may predate this wrapper (u8, u16), and nobody should lose a high score
// to a refactor.
//
// "Not stored" and "stored, unreadable" both come back from NVS as an error, and only
// the code tells them apart: NOT_FOUND is a free key, anything else (a page that fails its
// checksum, a half-written entry) is a value that exists and cannot be had.
bool readInt(uint32_t h, const char *key, int32_t &out, bool &failed)
{
    esp_err_t e = nvs_get_i32(h, key, &out);
    if (e == ESP_OK) return true;
    failed |= e != ESP_ERR_NVS_NOT_FOUND;
    uint8_t u8 = 0;
    e = nvs_get_u8(h, key, &u8);
    if (e == ESP_OK) {
        out = u8;
        return true;
    }
    failed |= e != ESP_ERR_NVS_NOT_FOUND && e != ESP_ERR_NVS_TYPE_MISMATCH;
    uint16_t u16 = 0;
    e = nvs_get_u16(h, key, &u16);
    if (e == ESP_OK) {
        out = u16;
        return true;
    }
    failed |= e != ESP_ERR_NVS_NOT_FOUND && e != ESP_ERR_NVS_TYPE_MISMATCH;
    return false;
}

const char *const kHealthName[] = {"ok", "a stored value could not be read", "a save was refused",
                                   "the save store did not open", "the save store is full"};

// The latch is process-wide: saves happen in whoever's screen, and the one that reports
// it is Settings, much later. It only ever gets worse until cleared.
std::atomic<int> s_health{int(StoreHealth::Ok)};
std::atomic<int> s_health_err{0};

void noteFailure(StoreHealth h, esp_err_t err)
{
    if (h == StoreHealth::Ok || err == ESP_OK) return;
    int cur = s_health.load();
    if (int(h) > cur) s_health.compare_exchange_strong(cur, int(h));
    int seen = 0;
    s_health_err.compare_exchange_strong(seen, int(err));
    ESP_LOGE(TAG, "save store: %s (error %d)", kHealthName[int(h)], int(err));
}

}  // namespace

StoreHealth storeHealth() { return StoreHealth(s_health.load()); }

int storeHealthErr() { return s_health_err.load(); }

void storeHealthClear()
{
    s_health = int(StoreHealth::Ok);
    s_health_err = 0;
}

const char *storeHealthLine()
{
    // Closed counts as full: on this partition the two have the same cause and the same
    // fix, and one sentence is all the screen has room for.
    switch (storeHealth()) {
    case StoreHealth::Closed:
    case StoreHealth::Full: return "SAVES FAILING: STORAGE FULL?";
    case StoreHealth::ReadError:
    case StoreHealth::WriteError: return "SAVES FAILING: STORAGE ERROR";
    default: return nullptr;
    }
}


Store::Store(const char *name_space, Mode mode) : writing_(mode == Write)
{
    nvs_handle_t h = 0;
    const esp_err_t e = nvs_open(name_space, writing_ ? NVS_READWRITE : NVS_READONLY, &h);
    if (e == ESP_OK) {
        handle_ = h;
        return;
    }
    // A read from a namespace that does not exist yet is every brand-new game's first
    // save_get, not a fault: nothing has been stored, the defaults are the truth, and
    // the first write creates the namespace.
    if (!writing_ && e == ESP_ERR_NVS_NOT_FOUND) {
        open_err_ = e;
        return;
    }
    open_err_ = e;
    // No room and not-started both keep every stored byte where it is; the store stays
    // shut rather than answering defaults as if nothing had been saved.
    noteFailure(e == ESP_ERR_NVS_NOT_ENOUGH_SPACE ? StoreHealth::Full : StoreHealth::Closed, e);
}

Store::~Store()
{
    if (!handle_) return;
    if (writing_) {
        const esp_err_t e = nvs_commit(handle_);
        if (e != ESP_OK)
            noteFailure(e == ESP_ERR_NVS_NOT_ENOUGH_SPACE ? StoreHealth::Full : StoreHealth::WriteError, e);
    }
    nvs_close(handle_);
}

Store::Found Store::get(const char *key, int &v, int limit) const
{
    if (!handle_) return Found::Failed;
    int32_t raw = 0;
    bool failed = false;
    if (!readInt(handle_, key, raw, failed)) {
        if (failed) noteFailure(StoreHealth::ReadError, ESP_FAIL);
        return failed ? Found::Failed : Found::Missing;
    }
    if (limit > 0 && (raw < 0 || raw >= limit)) return Found::Missing;   // a stale or corrupt value
    v = int(raw);
    return Found::Value;
}

Store::Found Store::get(const char *key, bool &v) const
{
    int n = v ? 1 : 0;
    const Found r = get(key, n);
    if (r == Found::Value) v = n != 0;
    return r;
}

Store::Found Store::get(const char *key, float &v) const
{
    if (!handle_) return Found::Failed;
    size_t len = sizeof(float);
    float raw = 0;
    const esp_err_t e = nvs_get_blob(handle_, key, &raw, &len);
    if (e == ESP_ERR_NVS_NOT_FOUND) return Found::Missing;
    // The wrong length is a value under this key that is not what was written: unreadable,
    // not absent.
    if (e != ESP_OK || len != sizeof(float)) {
        noteFailure(StoreHealth::ReadError, e == ESP_OK ? ESP_FAIL : e);
        return Found::Failed;
    }
    v = raw;
    return Found::Value;
}

bool Store::set(const char *key, int v)
{
    if (!handle_ || !writing_) return false;
    // Writing an unchanged value still costs a flash write, and NVS rewrites an entry
    // every time: a game saving every frame would wear the partition out in days. The
    // games only ever reach their values through here, so comparing first is enough.
    int32_t cur;
    bool failed = false;
    if (readInt(handle_, key, cur, failed) && cur == v) return true;
    // An existing key of another NVS type (e.g. u8) cannot be overwritten in place.
    // Clear it and write the new one.
    esp_err_t e = nvs_set_i32(handle_, key, int32_t(v));
    if (e != ESP_OK) {
        nvs_erase_key(handle_, key);
        e = nvs_set_i32(handle_, key, int32_t(v));
    }
    if (e != ESP_OK) noteFailure(e == ESP_ERR_NVS_NOT_ENOUGH_SPACE ? StoreHealth::Full : StoreHealth::WriteError, e);
    return e == ESP_OK;
}

bool Store::set(const char *key, bool v)
{
    return set(key, v ? 1 : 0);
}

bool Store::set(const char *key, float v)
{
    if (!handle_ || !writing_) return false;
    float cur;
    size_t len = sizeof(cur);
    const esp_err_t e = nvs_get_blob(handle_, key, &cur, &len);
    if (e == ESP_OK && len == sizeof(cur) && cur == v) return true;
    const esp_err_t w = nvs_set_blob(handle_, key, &v, sizeof(v));
    if (w != ESP_OK) noteFailure(w == ESP_ERR_NVS_NOT_ENOUGH_SPACE ? StoreHealth::Full : StoreHealth::WriteError, w);
    return w == ESP_OK;
}

bool Store::erase(const char *key)
{
    if (!handle_ || !writing_) return false;
    // Erasing what is not there is the state that was asked for.
    const esp_err_t e = nvs_erase_key(handle_, key);
    if (e != ESP_OK && e != ESP_ERR_NVS_NOT_FOUND) {
        noteFailure(StoreHealth::WriteError, e);
        return false;
    }
    return true;
}

}  // namespace wc
