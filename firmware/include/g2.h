#ifndef G2_H
#define G2_H
#include <stdbool.h>
#include <stdint.h>
#include <stdatomic.h>
#define G2_ORDER 8
#define G2_QUEUE 128

typedef enum { G2_IDLE, G2_CALIBRATION, G2_OPEN_LOOP, G2_CLOSED_LOOP, G2_FAULT } G2Mode;
typedef enum {
    G2_FAULT_NONE, G2_FAULT_HEARTBEAT, G2_FAULT_SENSOR,
    G2_FAULT_STARTUP, G2_FAULT_NONFINITE, G2_FAULT_COMMAND
} G2Fault;
typedef struct {
    uint32_t k, count;
    double t;
    float r, y, u, period, u_controller, disturbance;
    bool sat, startup;
} G2Sample;
typedef struct {
    /* Nonblocking, bounded hardware callbacks. Set Ts only while IDLE. */
    void (*apply)(float duty, bool enable);
    bool (*sampling)(float seconds);
} G2Board;
typedef struct {
    G2Board board;
    G2Mode mode;
    G2Fault fault_reason;
    float Ts, ppr, low, high, reference, duty;
    float b[G2_ORDER+1], a[G2_ORDER+1];
    float errors[G2_ORDER+1], outputs[G2_ORDER+1];
    unsigned m, n;
    bool have_tick;
    uint32_t last_tick_us;
    bool configured, have_edge, have_period, startup_active, disturbance_active;
    float startup_duty, disturbance_bias;
    uint32_t startup_timeout_us, startup_count, disturbance_started_us, disturbance_duration_us;
    uint32_t edge_us, period_us, count, min_pulse_us, sensor_timeout_us;
    uint32_t heartbeat_us, started_us, k;
    double t;
    G2Sample queue[G2_QUEUE];
    atomic_uint head, tail;
    uint32_t dropped;
} G2;
void g2_init(G2 *g, G2Board board);
void g2_capture(G2 *g, uint32_t now_us);
void g2_tick(G2 *g, uint32_t now_us);
void g2_stop(G2 *g);
bool g2_pop(G2 *g, G2Sample *sample);
/* Call outside ISR, with control/capture IRQ exclusion during this bounded call.
 * Response output is sent by the BSP after IRQs are restored. */
void g2_command(G2 *g, const char *line, uint32_t now_us, char *response, unsigned capacity);
#endif
