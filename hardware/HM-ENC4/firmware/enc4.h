/* HomeMate ENC4 A0. Portable reference decoder. No GPIO or motion control. */
#ifndef HOMEMATE_ENC4_H
#define HOMEMATE_ENC4_H

#include <stdint.h>

enum { ENC4_WL, ENC4_WR, ENC4_GL, ENC4_GR, ENC4_CHANNELS };

typedef struct {
    int64_t count[ENC4_CHANNELS];
    uint32_t invalid[ENC4_CHANNELS];
    uint8_t previous;
} enc4_t;

/* Bit 0..7 read the J5 odd signal pins 3,5,...,17 in order: B,A for each.
 * Call once after supply and inputs settle. This is relative zero only. */
static inline void enc4_start(enc4_t *d, uint8_t sample) {
    *d = (enc4_t){.previous = sample};
}

/* One coherent sample, from one execution context. A leads B = positive.
 * Both bits changing together: skip the count, report, resynchronize.
 * Lost whole cycles cannot be identified from quadrature alone. */
static inline void enc4_sample(enc4_t *d, uint8_t sample) {
    static const int8_t delta[16] = {
         0, -1,  1,  0,
         1,  0,  0, -1,
        -1,  0,  0,  1,
         0,  1, -1,  0
    };
    for (unsigned i = 0; i < ENC4_CHANNELS; ++i) {
        const unsigned old_ab = (d->previous >> (2u * i)) & 3u;
        const unsigned new_ab = (sample >> (2u * i)) & 3u;
        if ((old_ab ^ new_ab) == 3u) {
            if (d->invalid[i] < UINT32_MAX) ++d->invalid[i];
        } else {
            d->count[i] += delta[old_ab * 4u + new_ab];
        }
    }
    d->previous = sample;
}
#endif
