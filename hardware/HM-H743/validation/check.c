/* Host target for the embedded control core. Tests do not require STM32 headers. */
#include "control.h"
#include "wire.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const uint8_t cmd[HM_COMMAND_LEN] = {0x48, 0x37, 0x01, 0x04, 0x65, 0x00, 0x00, 0x00,
                                            0x2c, 0x01, 0x00, 0x00, 0x6a, 0xff, 0xfa, 0x00,
                                            0xe0, 0xa5, 0x01, 0x00, 0xce, 0x22};
static const uint8_t expected[HM_TELEMETRY_LEN] = {
    0x37, 0x48, 0x01, 0x03, 0x65, 0x00, 0x00, 0x00, 0x2e, 0x01, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0xe1, 0x10, 0x00, 0x00, 0x1f, 0xef, 0xff, 0xff,
    0x87, 0x3f, 0x00, 0x00, 0x87, 0x3f, 0x00, 0x00, 0xd8, 0x4d, 0x02, 0x00, 0xd0, 0x72,
    0x03, 0x00, 0x28, 0x23, 0x00, 0x00, 0x28, 0x23, 0x00, 0x00, 0xa6, 0x20};

static void protocol_test(void) {
    hm_rx rx = {0};
    hm_command c = {0};
    assert(hm_crc((const uint8_t *)"123456789", 9) == 0x29b1);
    for (unsigned bit = 0; bit < 8 * HM_COMMAND_LEN; ++bit) {
        rx.size = 0;
        for (unsigned i = 0; i < sizeof cmd; i++) {
            uint8_t b = cmd[i];
            if (i == bit / 8)
                b ^= (uint8_t)(1u << (bit % 8));
            assert(!hm_byte(&rx, b, &c));
        }
        for (unsigned i = 0; i < sizeof cmd; i++)
            assert(hm_byte(&rx, cmd[i], &c) == (i + 1 == sizeof cmd));
    }
    assert(c.op == HM_RUN && c.seq == 101 && c.echo_tick == 300);
    assert(c.velocity_mm_s == -150 && c.yaw_mrad_s == 250 && c.gap_um == 108000);
    hm_controller s = {.seq = 101,
                       .tick = 302,
                       .mode = HM_READY,
                       .flags = 1,
                       .counts = {4321, -4321, 16263, 16263},
                       .speed = {151, 226},
                       .grip = {9, 9}};
    uint8_t packet[HM_TELEMETRY_LEN];
    hm_report(&s, packet);
    assert(memcmp(packet, expected, sizeof expected) == 0);
}

static bool request(hm_controller *s, uint8_t op, int velocity, int gap) {
    hm_command c = {.seq = s->seq + 1,
                    .op = op,
                    .echo_tick = s->tick,
                    .velocity_mm_s = (int16_t)velocity,
                    .gap_um = (uint32_t)gap};
    return hm_accept(s, &c);
}

static void fault_tests(void) {
    hm_inputs in = {.drive_ok = true};
    hm_controller c = {.tick = 0xfffffffeu, .seq = 0xffffffffu};
    hm_step(&c, in);
    hm_command old = {.op = HM_ARM, .seq = 0, .echo_tick = c.tick - 21u};
    assert(!hm_accept(&c, &old));
    assert(request(&c, HM_ARM, 0, 0));
    assert(c.seq == 0);
    assert(request(&c, HM_RUN, -250, 0));
    hm_step(&c, in);
    assert(c.tick == 0 && c.enable && c.output[0] < 0);
    in.driver_fault = true;
    hm_step(&c, in);
    assert(!c.enable && c.faults == HM_DRIVE);
    assert(!request(&c, HM_RESET, 0, 0));
    in.driver_fault = false;
    hm_step(&c, in);
    assert(request(&c, HM_RESET, 0, 0));
    assert(request(&c, HM_ARM, 0, 0));
    in.delta[0] = 101;
    hm_step(&c, in);
    assert(!c.enable && c.faults == HM_ENCODER);
    in.delta[0] = 0;
    assert(request(&c, HM_RESET, 0, 0));
    assert(request(&c, HM_ARM, 0, 0));
    assert(request(&c, HM_HOME, 0, 0));
    in.home[0] = in.end[0] = true;
    hm_step(&c, in);
    assert(!c.enable && c.faults == HM_TRAVEL);
    in.home[0] = in.end[0] = false;
    assert(request(&c, HM_RESET, 0, 0));
    assert(request(&c, HM_ARM, 0, 0));
    assert(request(&c, HM_HOME, 0, 0));
    c.home_start = c.tick - 3600u;
    hm_step(&c, in);
    assert(!c.enable && c.faults == HM_HOME_TIMEOUT);
    assert(request(&c, HM_RESET, 0, 0));
    assert(request(&c, HM_ARM, 0, 0));
    assert(request(&c, HM_HOME, 0, 0));
    in.home[0] = in.home[1] = true;
    for (int i = 0; i < 5; ++i)
        hm_step(&c, in);
    in.home[0] = in.home[1] = false;
    assert(c.mode == HM_READY);
    c.grip[0] = 1.01f;
    assert(request(&c, HM_RUN, 0, 110000));
    for (int i = 0; i < 19; ++i)
        hm_step(&c, in);
    assert(c.mode == HM_READY);
    hm_step(&c, in);
    assert(!c.enable && c.faults == HM_SKEW);
    assert(request(&c, HM_STOP, 0, 0));
    assert(c.mode == HM_FAULT && c.faults == HM_SKEW);
    puts("OK: sequence and tick wrap, stale data, reverse, drive fault, encoder, limits, homing "
         "timeout, skew latch");
}

int main(void) {
    fault_tests();
    protocol_test();
    hm_controller s = {0};
    hm_inputs in = {.drive_ok = true};
    hm_step(&s, in);
    assert(!s.enable && !request(&s, HM_RUN, 200, 0));
    hm_command delayed = {.op = HM_ARM, .seq = 2, .echo_tick = s.tick};
    hm_command stop = {.op = HM_STOP, .seq = 3, .echo_tick = s.tick};
    assert(hm_accept(&s, &stop));
    assert(!hm_accept(&s, &delayed));
    assert(request(&s, HM_ARM, 0, 0));
    assert(request(&s, HM_RUN, 250, 0));
    hm_step(&s, in);
    assert(s.enable);
    assert(request(&s, HM_RUN, 0, 0));
    hm_step(&s, in);
    assert(!s.enable && s.output[0] == 0 && s.output[1] == 0);
    assert(request(&s, HM_STOP, 0, 0));
    assert(request(&s, HM_ARM, 0, 0));
    assert(!request(&s, HM_RUN, 0, 118000)); /* no reference */
    assert(request(&s, HM_HOME, 0, 0));
    in.home[0] = true;
    hm_step(&s, in);
    assert(s.output[2] == 0 && s.output[3] < 0);
    in.home[1] = true;
    for (int i = 0; i < 5; i++)
        hm_step(&s, in);
    assert(s.mode == HM_READY);
    in.home[0] = in.home[1] = false;
    assert(!request(&s, HM_RUN, 351, 110000));
    assert(!request(&s, HM_RUN, 0, 83000));
    assert(request(&s, HM_RUN, 300, 108000));
    hm_step(&s, in);
    assert(s.enable && s.output[0] > 0 && s.output[1] > 0);
    assert(!request(&s, HM_ARM, 0, 0));
    hm_command duplicate = s.request;
    while (s.tick - s.last_rx < 30) {
        assert(!hm_accept(&s, &duplicate));
        hm_step(&s, in);
    }
    assert(!s.enable && (s.faults & HM_TIMEOUT));
    assert(!request(&s, HM_RUN, 300, 0));
    assert(request(&s, HM_RESET, 0, 0));
    assert(s.mode == HM_IDLE && !s.enable);
    assert(request(&s, HM_ARM, 0, 0));
    in.drive_ok = false;
    hm_step(&s, in);
    assert(s.mode == HM_FAULT && (s.faults & HM_INTERLOCK) && !s.enable);
    assert(!request(&s, HM_RESET, 0, 0));
    in.drive_ok = true;
    hm_step(&s, in);
    assert(request(&s, HM_RESET, 0, 0));
    assert(request(&s, HM_ARM, 0, 0));
    for (int i = 0; i < 80 && s.mode != HM_FAULT; i++) {
        if (i % 4 == 0)
            assert(request(&s, HM_RUN, 300, 0));
        hm_step(&s, in);
    }
    assert(s.mode == HM_FAULT && (s.faults & HM_STALL) && !s.enable);
    puts("OK: wire format, corrupted frames, homing, watchdog, interlock, stall");
    return 0;
}
