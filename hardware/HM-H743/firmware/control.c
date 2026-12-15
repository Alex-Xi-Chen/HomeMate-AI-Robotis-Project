#include "control.h"

static const float dt = 0.005f;
static const float mm_tick[4] = {0.098174770425f, 0.098174770425f, 1.f / 1806.96f, 1.f / 1806.96f};
static const float free_speed[4] = {1026.2536f, 1026.2536f, 3.6666667f, 3.6666667f};

static float clip(float x, float limit) { return x > limit ? limit : x < -limit ? -limit : x; }
static float absf(float x) { return x < 0 ? -x : x; }

static void inhibit(hm_controller *s) {
    s->enable = false;
    for (unsigned i = 0; i < 4; ++i) {
        s->output[i] = 0;
        s->integral[i] = 0;
        s->stalled[i] = 0;
    }
    s->request = (hm_command){0};
    s->ramp = 0;
    s->skew_hits = 0;
    s->home_hits[0] = s->home_hits[1] = 0;
    s->mode = s->faults ? HM_FAULT : HM_IDLE;
}
void hm_fault(hm_controller *s, uint32_t why) {
    s->faults |= why;
    inhibit(s);
}

bool hm_accept(hm_controller *s, const hm_command *c) {

    /* Command must echo a recent 200 Hz device tick. Invalid or repeated
       packets do not refresh the watchdog. Stop is always honored. */
    uint32_t delta = c->seq - s->seq;
    bool fresh = s->tick - c->echo_tick <= 20u && delta != 0 && delta < 0x80000000u;
    if (c->op == HM_STOP) {
        if (fresh)
            s->seq = c->seq; /* do not replay older queued ARM after STOP */
        inhibit(s);
        return true;
    }
    if (!fresh)
        return false;
    if (c->op > HM_RUN || c->velocity_mm_s > 350 || c->velocity_mm_s < -350 ||
        c->yaw_mrad_s > 1400 || c->yaw_mrad_s < -1400 ||
        (c->gap_um && (c->gap_um < 84000 || c->gap_um > 126000)))
        return false;
    if (c->op != HM_RUN && (c->velocity_mm_s || c->yaw_mrad_s || c->gap_um))
        return false;
    if (c->op == HM_RESET) {
        if ((s->mode != HM_IDLE && s->mode != HM_FAULT) || (s->flags & 3u) != 1u)
            return false;
        s->faults = 0;
        inhibit(s);
    } else if (c->op == HM_ARM) {
        if (s->mode != HM_IDLE || (s->flags & 3u) != 1u || s->faults)
            return false;
        s->mode = HM_ARMED;
    } else if (c->op == HM_HOME) {
        if (s->mode == HM_ARMED) {
            if (absf(s->speed[0]) > 3 || absf(s->speed[1]) > 3)
                return false;
            s->mode = HM_HOMING;
            s->home_start = s->tick;
            for (unsigned i = 0; i < 4; ++i)
                s->integral[i] = 0;
        } else if (s->mode != HM_HOMING && s->mode != HM_READY)
            return false;
    } else if (c->op == HM_RUN) {
        if (s->mode != HM_ARMED && s->mode != HM_READY)
            return false;
        if (s->mode != HM_READY && c->gap_um)
            return false;
    } else
        return false;
    s->seq = c->seq;
    s->request = *c;
    s->last_rx = s->tick;
    return true;
}

void hm_step(hm_controller *s, hm_inputs in) {
    ++s->tick;
    s->flags = (uint32_t)in.drive_ok | ((uint32_t)in.driver_fault << 1) |
               ((uint32_t)in.home[0] << 2) | ((uint32_t)in.home[1] << 3) |
               ((uint32_t)in.end[0] << 4) | ((uint32_t)in.end[1] << 5);
    for (unsigned i = 0; i < 4; i++) {
        int32_t n = in.delta[i], lim = i < 2 ? 100 : 70;
        if (n > lim || n < -lim) {
            hm_fault(s, HM_ENCODER);
            return;
        }
        s->counts[i] = (int32_t)((uint32_t)s->counts[i] + (uint32_t)n);
        float dx = (float)n * mm_tick[i];
        s->speed[i] += 0.25f * (dx / dt - s->speed[i]);
        if (i >= 2)
            s->grip[i - 2] += dx;
    }
    if (s->mode == HM_IDLE || s->mode == HM_FAULT) {
        inhibit(s);
        return;
    }
    if (!in.drive_ok)
        hm_fault(s, HM_INTERLOCK);
    if (in.driver_fault)
        hm_fault(s, HM_DRIVE);
    if (s->tick - s->last_rx >= 30u)
        hm_fault(s, HM_TIMEOUT);
    if (s->mode == HM_FAULT)
        return;

    float v = 0, yaw = 0;
    if (s->request.op == HM_RUN) {
        v = s->request.velocity_mm_s;
        yaw = s->request.yaw_mrad_s * 0.001f;
    }
    float demand[4] = {v - 154 * yaw, v + 154 * yaw, 0, 0};
    float max = absf(demand[0]) > absf(demand[1]) ? absf(demand[0]) : absf(demand[1]);
    if (max > 480) {
        demand[0] *= 480 / max;
        demand[1] *= 480 / max;
    }
    /* Zero requests must not leave an integral bias on a parked wheel. */
    bool active[4] = {demand[0] != 0, demand[1] != 0, false, false};
    for (unsigned j = 0; j < 2; j++) {
        if (in.home[j] && in.end[j]) {
            hm_fault(s, HM_TRAVEL);
            return;
        }
    }
    if (s->mode == HM_HOMING) {
        if (s->tick - s->home_start > 3600u) {
            hm_fault(s, HM_HOME_TIMEOUT);
            return;
        }
        for (unsigned j = 0; j < 2; j++) {
            if (in.home[j]) {
                if (s->home_hits[j] < 5)
                    ++s->home_hits[j];
                s->grip[j] = 0;
            } else {
                s->home_hits[j] = 0;
                active[2 + j] = true;
                demand[2 + j] = -1.6f;
            }
        }
        if (s->home_hits[0] == 5 && s->home_hits[1] == 5)
            s->mode = HM_READY;
    } else if (s->mode == HM_READY) {
        float skew = s->grip[0] - s->grip[1];
        s->skew_hits = absf(skew) > 1 ? s->skew_hits + 1 : 0;
        if (s->skew_hits >= 20) {
            hm_fault(s, HM_SKEW);
            return;
        }
        if (s->request.op == HM_RUN && s->request.gap_um) {
            float target = (126.0f - 0.001f * s->request.gap_um) * 0.5f;
            s->ramp += clip(target - s->ramp, 2.2f * dt);
            for (unsigned j = 0; j < 2; j++) {
                float x = s->grip[j];
                if (x < -.25f || x > 21.25f || in.end[j] || (in.home[j] && x > .5f)) {
                    hm_fault(s, HM_TRAVEL);
                    return;
                }
                demand[2 + j] = clip(8 * (s->ramp - x) + (j == 0 ? -5 : 5) * skew, 2.55f);
                active[2 + j] = !(in.home[j] && demand[2 + j] < 0);
            }
        } else
            s->ramp = clip((s->grip[0] + s->grip[1]) * .5f, 21);
    }

    s->enable = false;
    for (unsigned i = 0; i < 4; i++) {
        if (!active[i]) {
            s->output[i] = s->integral[i] = 0;
            s->stalled[i] = 0;
            continue;
        }
        float e = (demand[i] - s->speed[i]) / free_speed[i];
        float raw = demand[i] / free_speed[i] + .65f * e + s->integral[i];
        float cmd = clip(raw, .90f);
        if ((raw - cmd) * e <= 0)
            s->integral[i] = clip(s->integral[i] + 5 * dt * e, .45f);
        if (i >= 2 && in.home[i - 2] && cmd < 0) {
            cmd = 0;
            s->integral[i] = 0;
        }
        s->stalled[i] =
            (absf(cmd) > .25f && absf(s->speed[i]) < free_speed[i] * .012f) ? s->stalled[i] + 1 : 0;
        if (s->stalled[i] >= 60) {
            hm_fault(s, HM_STALL);
            return;
        }
        s->output[i] = cmd;
        if (absf(cmd) > .0001f)
            s->enable = true;
    }
}
