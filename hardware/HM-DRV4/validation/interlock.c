/* Event-level model of U5/U7 and the supervisor reset holds. J4 feeds the
 * original H743 controller. These tests do not model contact or gate delay. */
#include <assert.h>
#include <stdio.h>
#include "control.h"

enum { LOOP_OPEN, INPUT_12V_LOW, VM24_LOW, VM12_LOW, NFAULT_WL, NFAULT_WR,
       NFAULT_GL, NFAULT_GR, OVER_WL, OVER_WR, OVER_GL, OVER_GR, NONE };

typedef struct {
    bool power, run, last_button;
} drive;

/* Events are sampled after asynchronous clears have propagated. A release
 * delay must elapse before another clock can set Q2. */
static void step(drive *s, int fault, bool button, bool delay_elapsed) {
    bool rising = button && !s->last_button;
    bool power_good = fault != LOOP_OPEN && fault != INPUT_12V_LOW;
    bool run_clear = !power_good || !s->power || !delay_elapsed || fault != NONE;
    s->last_button = button;
    s->power = power_good && (s->power || rising);
    s->run = !run_clear && (s->run || rising);
}

static bool send(hm_controller *c, unsigned op) {
    hm_command cmd = {.seq = c->seq + 1, .echo_tick = c->tick, .op = op,
                      .velocity_mm_s = op == HM_RUN ? 150 : 0};
    return hm_accept(c, &cmd);
}

static void sample(hm_controller *c, drive s) {
    hm_inputs input = {.drive_ok = s.power, .driver_fault = !s.run};
    hm_step(c, input);
}

static void scenario(int fault) {
    hm_controller c = {0};
    drive s = {0};
    step(&s, NONE, false, true);
    sample(&c, s);
    assert(!send(&c, HM_ARM));
    step(&s, NONE, true, true);  /* first press */
    assert(s.power && !s.run);
    step(&s, NONE, false, false);
    step(&s, NONE, true, false); /* before post-contact delay */
    assert(!s.run);
    step(&s, NONE, true, true);  /* held button does not create a clock edge */
    assert(!s.run);
    sample(&c, s);
    assert(!send(&c, HM_ARM));
    step(&s, NONE, false, true);
    step(&s, NONE, true, true);
    assert(s.power && s.run);
    step(&s, NONE, false, true);
    sample(&c, s);
    assert(send(&c, HM_ARM) && send(&c, HM_RUN));
    sample(&c, s);
    assert(c.enable && c.output[0] > 0 && c.output[1] > 0);
    step(&s, fault, false, true);
    assert(!s.run && s.power == (fault > INPUT_12V_LOW));
    sample(&c, s);
    assert(!c.enable && c.mode == HM_FAULT && (c.faults & HM_DRIVE));
    assert((bool)(c.faults & HM_INTERLOCK) == !s.power);
    for (int i = 0; i < 4; ++i)
        assert(c.output[i] == 0);
    assert(!send(&c, HM_RESET));
    step(&s, fault, true, true);
    assert(!s.run);
    step(&s, NONE, true, true); /* fault gone, button still held */
    assert(!s.run);
    step(&s, NONE, false, true);
    if (!s.power) {
        step(&s, NONE, true, true);
        assert(s.power && !s.run);
        step(&s, NONE, false, true);
    }
    step(&s, NONE, true, true);
    assert(s.run);
    sample(&c, s);
    assert(!c.enable && !send(&c, HM_ARM) && !send(&c, HM_RUN));
    assert(send(&c, HM_RESET));
    sample(&c, s);
    assert(!c.enable && !send(&c, HM_RUN));
    assert(send(&c, HM_ARM) && send(&c, HM_RUN));
    sample(&c, s);
    assert(c.enable);
}

int main(void) {
    for (int i = LOOP_OPEN; i < NONE; ++i)
        scenario(i);
    puts("PASS: 12 independent fault injections with HM-H743 control.c, manual reset and re-arm");
    return 0;
}
