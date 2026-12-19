#pragma once

#include <cstdint>

// Saved settings and scores. Every game and every console screen keeps a handful of small
// values in NVS, and this wrapper is the one place that opens, range-checks and closes -
// without it the same kind of value ends up validated a different way in every game, and
// in one not at all.
//
//   void load()
//   {
//       wc::Store s("racer");
//       s.get("mirror", mirror);
//       s.get("pitch", pitch_sens, 4);   // ignored unless 0 <= value < 4
//       s.get("best", best);
//   }
//
//   void save()
//   {
//       wc::Store s("racer", wc::Store::Write);
//       s.set("mirror", mirror);
//       s.set("pitch", pitch_sens);
//       s.set("best", best);
//   }
//
// A value that isn't stored yet, or is out of range, leaves the variable alone - so the
// caller's initialiser is the default, written once where it is declared.
//
// Missing and failed are not the same thing, and the getters say which one happened: a
// record that could not be read looks exactly like a free slot otherwise, and the next
// save writes 0 over it. Every failure is also latched for the process (storeHealth), so
// a screen nowhere near the failing save can say so - a value that quietly reads as its
// default is otherwise indistinguishable from a wiped store.
namespace wc {

// The worst thing any Store has run into since boot, in rising order.
enum class StoreHealth {
    Ok,         // nothing has failed
    ReadError,  // a stored value could not be read
    WriteError, // a write or its commit was refused
    Closed,     // a namespace would not open: the NVS may not have started at all
    Full,       // no room left for a write
};

StoreHealth storeHealth();
// One line for a grown-up, or nullptr while storeHealth() is Ok.
const char *storeHealthLine();
// The NVS error behind the latched state (0 before anything failed).
int storeHealthErr();
// Forgets the latched state - tests, and a store that has been re-initialised.
void storeHealthClear();

class Store {
public:
    enum Mode { Read, Write };
    // What a get() found. `Failed` keeps the variable alone, like `Missing` does.
    enum class Found { Value, Missing, Failed };

    explicit Store(const char *name_space, Mode mode = Read);
    ~Store();                      // commits and closes if opened for writing
    Store(const Store &) = delete;
    Store &operator=(const Store &) = delete;

    bool ok() const { return handle_ != 0; }

    // `limit` > 0 rejects anything outside 0 .. limit-1, for values that index a table.
    Found get(const char *key, int &v, int limit = 0) const;
    Found get(const char *key, bool &v) const;
    Found get(const char *key, float &v) const;

    // True when the value is in the store afterwards - written, or already there.
    bool set(const char *key, int v);
    bool set(const char *key, bool v);
    bool set(const char *key, float v);

    // True when the key is gone afterwards.
    bool erase(const char *key);

private:
    uint32_t handle_ = 0;
    bool writing_ = false;
    int open_err_ = 0;   // why handle_ stayed 0
};

}  // namespace wc
