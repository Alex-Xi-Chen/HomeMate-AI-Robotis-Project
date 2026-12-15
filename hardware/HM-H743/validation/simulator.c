/* Host harness, linked with the exact same control.c and wire.c as the MCU.
 * The Python plant generates normalized encoder deltas. No register emulation. */
#include "wire.h"
static hm_controller ctrl;
static hm_rx rx;
void bench_init(void) {
    ctrl = (hm_controller){0};
    rx = (hm_rx){0};
}
unsigned bench_feed(const uint8_t *buf, unsigned len) {
    unsigned accepted = 0;
    for (unsigned i = 0; i < len; ++i) {
        hm_command cmd;
        if (hm_byte(&rx, buf[i], &cmd) && hm_accept(&ctrl, &cmd))
            ++accepted;
    }
    return accepted;
}
void bench_step(const int32_t *delta, uint32_t flags, float *duty, uint8_t *report) {
    hm_inputs in = {.drive_ok = flags & 1,
                    .driver_fault = (flags >> 1) & 1,
                    .home = {(flags >> 2) & 1, (flags >> 3) & 1},
                    .end = {(flags >> 4) & 1, (flags >> 5) & 1}};
    for (int i = 0; i < 4; i++)
        in.delta[i] = delta[i];
    hm_step(&ctrl, in);
    for (int i = 0; i < 4; i++)
        duty[i] = ctrl.enable ? ctrl.output[i] : 0;
    hm_report(&ctrl, report);
}
