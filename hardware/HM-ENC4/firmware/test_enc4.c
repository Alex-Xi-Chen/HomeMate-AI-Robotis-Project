/* Simulated GPIO samples only. Use a C99 compiler with assertions enabled. */
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include "enc4.h"

int main(void) {
    enc4_t d;
    const uint8_t cycle[4] = {0, 2, 3, 1};
    for (unsigned ch = 0; ch < 4; ++ch) {
        for (unsigned start = 0; start < 4; ++start) {
            for (unsigned jump = 0; jump < 4; ++jump) {
                const unsigned shift = 2u * ch;
                uint8_t before = (uint8_t)(cycle[start] << shift);
                uint8_t after = (uint8_t)(cycle[(start + jump) % 4] << shift);
                enc4_start(&d, before);
                enc4_sample(&d, after);
                enc4_sample(&d, after);
                for (unsigned i = 0; i < 4; ++i) {
                    int expected = i != ch ? 0 : jump == 1 ? 1 : jump == 3 ? -1 : 0;
                    assert(d.count[i] == expected);
                    assert(d.invalid[i] == (i == ch && jump == 2));
                }
            }
        }
    }
    puts("PASS 64 transitions, unchanged samples, all four channels");
    /* 10 s at simulated 100 kHz. Rounded edge rates at no load, with
       opposite signs on right channels. No assertion of target CPU timing. */
    const uint32_t rate[4] = {10454, 10454, 6626, 6626};
    enc4_start(&d, 0);
    for (uint32_t tick = 1; tick <= 1000000; ++tick) {
        uint8_t pins = 0;
        for (unsigned i = 0; i < 4; ++i) {
            uint32_t step = (uint32_t)(((uint64_t)tick * rate[i]) / 100000u);
            unsigned pos = ((i & 1u) ? 0u - step : step) % 4u;
            pins |= (uint8_t)(cycle[pos] << (2u * i));
        }
        enc4_sample(&d, pins);
    }
    for (unsigned i = 0; i < 4; ++i) {
        assert(d.count[i] == (int64_t)rate[i] * ((i & 1u) ? -10 : 10));
        assert(d.invalid[i] == 0);
        printf("channel %u: %" PRId64 " counts, no invalid transitions\n", i + 1, d.count[i]);
    }
    enc4_start(&d, 0);
    enc4_sample(&d, 0xff);
    enc4_sample(&d, 0x55);
    for (unsigned i = 0; i < 4; ++i) assert(d.count[i] == 1 && d.invalid[i] == 1);
    puts("PASS 1,000,000 simulated samples, simultaneous fault and resync");
    return 0;
}
