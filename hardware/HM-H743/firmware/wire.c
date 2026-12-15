#include "wire.h"
uint16_t hm_crc(const uint8_t *p, unsigned n) {
    uint16_t crc = 0xffffu;
    for (unsigned i = 0; i < n; ++i) {
        crc ^= (uint16_t)p[i] << 8;
        for (unsigned j = 0; j < 8; ++j)
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0));
    }
    return crc;
}
static uint16_t u16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }
static uint32_t u32(const uint8_t *p) { return (uint32_t)u16(p) | ((uint32_t)u16(p + 2) << 16); }
static void wr32(uint8_t *p, uint32_t v) {
    for (unsigned i = 0; i < 4; i++)
        p[i] = (uint8_t)(v >> (8 * i));
}
bool hm_byte(hm_rx *rx, uint8_t byte, hm_command *request) {
    uint8_t *p = rx->data;
    if (rx->size == 0 && byte != 0x48)
        return false;
    p[rx->size++] = byte;
    if (rx->size < HM_COMMAND_LEN)
        return false;
    if (p[0] != 0x48 || p[1] != 0x37 || p[2] != 1 || hm_crc(p, 20) != u16(p + 20)) {
        unsigned i = 1;
        while (i < HM_COMMAND_LEN && p[i] != 0x48)
            ++i;
        rx->size = HM_COMMAND_LEN - i;
        for (unsigned j = 0; j < rx->size; j++)
            p[j] = p[i + j];
        return false;
    }
    *request = (hm_command){.seq = u32(p + 4),
                            .echo_tick = u32(p + 8),
                            .op = p[3],
                            .velocity_mm_s = (int16_t)u16(p + 12),
                            .yaw_mrad_s = (int16_t)u16(p + 14),
                            .gap_um = u32(p + 16)};
    rx->size = 0;
    return true;
}
void hm_report(const hm_controller *s, uint8_t p[HM_TELEMETRY_LEN]) {
    p[0] = 0x37;
    p[1] = 0x48;
    p[2] = 1;
    p[3] = s->mode;
    wr32(p + 4, s->seq);
    wr32(p + 8, s->tick);
    wr32(p + 12, s->faults);
    wr32(p + 16, s->flags);
    for (unsigned i = 0; i < 4; i++)
        wr32(p + 20 + i * 4, (uint32_t)s->counts[i]);
    for (unsigned i = 0; i < 2; i++) {
        wr32(p + 36 + i * 4, (uint32_t)(int32_t)(1000 * s->speed[i]));
        float x = s->mode == HM_READY ? s->grip[i] : 0;
        wr32(p + 44 + i * 4, (uint32_t)(int32_t)(1000 * x));
    }
    uint16_t crc = hm_crc(p, 52);
    p[52] = (uint8_t)crc;
    p[53] = (uint8_t)(crc >> 8);
}
