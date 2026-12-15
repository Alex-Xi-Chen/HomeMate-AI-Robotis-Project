#ifndef HOMEMATE_H743_CONTROL_H
#define HOMEMATE_H743_CONTROL_H
#include <stdint.h>
#include <stdbool.h>
enum { HM_IDLE, HM_ARMED, HM_HOMING, HM_READY, HM_FAULT };
enum { HM_STOP, HM_RESET, HM_ARM, HM_HOME, HM_RUN };
enum {
    HM_TIMEOUT = 1,
    HM_INTERLOCK = 2,
    HM_DRIVE = 4,
    HM_ENCODER = 8,
    HM_STALL = 16,
    HM_SKEW = 32,
    HM_TRAVEL = 64,
    HM_HOME_TIMEOUT = 128,
    HM_TIMING = 256,
    HM_UART = 512
};
typedef struct {
    uint32_t seq, echo_tick;
    int16_t velocity_mm_s, yaw_mrad_s;
    uint32_t gap_um;
    uint8_t op;
} hm_command;
typedef struct {
    int32_t delta[4]; /* normalized quadrature ticks in 5 ms */
    bool drive_ok, driver_fault, home[2], end[2];
} hm_inputs;
typedef struct {
    uint32_t tick, last_rx, seq, faults, flags, home_start;
    uint8_t mode, home_hits[2], skew_hits, stalled[4];
    bool enable;
    hm_command request;
    int32_t counts[4];
    float grip[2], speed[4], integral[4], output[4], ramp;
} hm_controller;
/* Zero initialize hm_controller. Call step exactly once per 5 ms period.
 * Only the control task may touch its state. Clear power-stage outputs
 * asynchronously on hardware loss of DRIVE_OK. */
void hm_fault(hm_controller *s, uint32_t why);
bool hm_accept(hm_controller *s, const hm_command *cmd);
void hm_step(hm_controller *s, hm_inputs inputs);
#endif
