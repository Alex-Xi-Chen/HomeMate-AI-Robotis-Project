#ifndef HM_H743_WIRE_H
#define HM_H743_WIRE_H
#include "control.h"
enum { HM_COMMAND_LEN = 22, HM_TELEMETRY_LEN = 54 };
typedef struct {
    uint8_t data[HM_COMMAND_LEN];
    unsigned size;
} hm_rx;
uint16_t hm_crc(const uint8_t *p, unsigned n);
bool hm_byte(hm_rx *rx, uint8_t byte, hm_command *request);
void hm_report(const hm_controller *s, uint8_t pkt[HM_TELEMETRY_LEN]);
#endif
