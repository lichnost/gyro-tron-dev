// Directory walking for MSVC, which has no dirent.h. Unlike the host tests' stub, this
// one walks a real folder: the emulator runs against real files (packages, themes, blob
// saves), and code that removes a folder has to see what is in it. std::filesystem does
// the walking; this is only the dirent-shaped front the firmware's code calls.
#pragma once
#include <stdio.h>
#include <string.h>
#include <filesystem>
#include <new>

#define DT_DIR 4
#define DT_REG 8

struct dirent {
    char d_name[256];
    int d_type;
};

struct DIR {
    std::filesystem::directory_iterator it, end;
    struct dirent cur;
};

static inline DIR *opendir(const char *path)
{
    if (!path) return 0;
    std::error_code ec;
    DIR *d = new (std::nothrow) DIR();
    if (!d) return 0;
    // path(char8_t*) and not the deprecated u8path(): the same bytes, spelled the
    // way every compiler since C++20 takes without a warning.
    d->it = std::filesystem::directory_iterator(
        std::filesystem::path(reinterpret_cast<const char8_t *>(path)), ec);
    if (ec) {
        delete d;
        return 0;
    }
    d->cur.d_name[0] = 0;
    return d;
}

static inline struct dirent *readdir(DIR *d)
{
    if (!d || d->it == d->end) return 0;
    // UTF-8 either way: MSVC's u8string() is a char8_t string, GCC's a char one.
    const auto name = d->it->path().filename().u8string();
    strncpy(d->cur.d_name, reinterpret_cast<const char *>(name.c_str()), sizeof(d->cur.d_name) - 1);
    d->cur.d_name[sizeof(d->cur.d_name) - 1] = 0;
    std::error_code ec;
    d->cur.d_type = d->it->is_directory(ec) ? DT_DIR : DT_REG;
    d->it.increment(ec);
    if (ec) d->it = d->end;
    return &d->cur;
}

static inline int closedir(DIR *d)
{
    delete d;
    return 0;
}
