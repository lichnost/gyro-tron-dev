// Bit packing for saves that would not fit otherwise. One description of a layout both
// writes and reads it, so pack and unpack cannot drift: `v = tat_bits_io(&b, v, n)`
// stores v's low n bits (and gives v back), or, reading, gives back the n bits stored
// there. Bits go in from each byte's low end; a value that does not fit its n bits, or
// a buffer too short either way, clears tat_bits_ok and nothing past the end is touched.
//
// The save-contract rules around this - version the layout, accept older versions'
// frozen sizes, check pack->unpack->byte-equality before letting a packed blob replace
// the stored one - are in docs/reference/GAME_API.md (the save contract).
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    const uint8_t *in;   // reading from here; NULL while writing
    uint8_t *out;        // writing here (zeroed by the caller); NULL while reading
    size_t cap;          // bytes in the buffer
    size_t at;           // bits used so far
    bool bad;
} tat_bits_t;

static inline void tat_bits_writer(tat_bits_t *b, uint8_t *zeroed, size_t bytes)
{
    b->in = NULL;
    b->out = zeroed;
    b->cap = bytes;
    b->at = 0;
    b->bad = false;
}
static inline void tat_bits_reader(tat_bits_t *b, const uint8_t *data, size_t bytes)
{
    b->in = data;
    b->out = NULL;
    b->cap = bytes;
    b->at = 0;
    b->bad = false;
}
static inline bool tat_bits_ok(const tat_bits_t *b) { return !b->bad && b->at <= b->cap * 8; }
static inline size_t tat_bits_bytes(const tat_bits_t *b) { return (b->at + 7) / 8; }

static inline uint32_t tat_bits_io(tat_bits_t *b, uint32_t v, int n)
{
    if (b->out && n < 32 && v >> n) b->bad = true;
    uint32_t got = 0;
    for (int i = 0; i < n; i++, b->at++) {
        if (b->at >= b->cap * 8) continue;
        const uint8_t bit = (uint8_t)(1u << (b->at % 8));
        if (b->in) got |= (uint32_t)((b->in[b->at / 8] & bit) != 0) << i;
        else if (v >> i & 1) b->out[b->at / 8] |= bit;
    }
    return b->in ? got : v;
}

// A value that is usually zero: one bit, and its n bits only when it is not.
static inline uint32_t tat_bits_sparse(tat_bits_t *b, uint32_t v, int n)
{
    return tat_bits_io(b, v != 0, 1) ? tat_bits_io(b, v, n) : 0;
}

// The fewest bits that hold v: the n a packed field's layout was written for.
static inline int tat_bits_for(uint32_t v)
{
    int n = 0;
    while (n < 32 && v >> n) n++;
    return n;
}
