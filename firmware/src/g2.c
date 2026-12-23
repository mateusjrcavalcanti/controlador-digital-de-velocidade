#include "g2.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

static void reset_states(G2 *g) {
    memset(g->errors, 0, sizeof(g->errors));
    memset(g->outputs, 0, sizeof(g->outputs));
}
void g2_stop(G2 *g) {
    g->board.apply(0, false);
    g->duty = 0; g->mode = G2_IDLE; g->startup_active=false; g->disturbance_active=false; reset_states(g);
    g->fault_reason = G2_FAULT_NONE;
}
static void fault(G2 *g, G2Fault reason) {
    if (g->mode == G2_FAULT) return;
    g2_stop(g);
    g->configured = false;
    g->mode = G2_FAULT;
    g->fault_reason = reason;
}
static const char *fault_name(G2Fault reason) {
    switch (reason) {
    case G2_FAULT_HEARTBEAT: return "heartbeat_timeout";
    case G2_FAULT_SENSOR: return "sensor_timeout";
    case G2_FAULT_STARTUP: return "startup_timeout";
    case G2_FAULT_NONFINITE: return "nonfinite_output";
    case G2_FAULT_COMMAND: return "invalid_command";
    default: return "none";
    }
}
void g2_init(G2 *g, G2Board board) {
    memset(g, 0, sizeof(*g));
    atomic_init(&g->head, 0); atomic_init(&g->tail, 0);
    g->board = board; g->Ts = .02f;
    g->min_pulse_us = 50; g->sensor_timeout_us = 1000000;
    g2_stop(g);
}
void g2_capture(G2 *g, uint32_t now_us) {
    uint32_t elapsed = now_us - g->edge_us; /* unsigned subtraction handles timer wrap */
    if (g->have_edge && elapsed < g->min_pulse_us) return;
    if (g->have_edge && elapsed < g->sensor_timeout_us) {
        g->period_us = elapsed; g->have_period = true;
    } else {
        g->period_us = 0; g->have_period = false;
    }
    g->edge_us = now_us; g->have_edge = true; g->count++;
}
void g2_tick(G2 *g, uint32_t now_us) {
    if (g->have_tick) g->t+=(double)(uint32_t)(now_us-g->last_tick_us)*1e-6;
    else { g->t=(double)now_us*1e-6; g->have_tick=true; }
    g->last_tick_us=now_us;
    float y = 0;
    uint32_t age=now_us-g->edge_us;
    bool measured=g->ppr>0 && g->have_period && g->period_us>0 && age<g->sensor_timeout_us;
    if (measured) y=60000000.0f/(g->ppr*(float)g->period_us);
    bool active=g->mode==G2_OPEN_LOOP || g->mode==G2_CLOSED_LOOP;
    if (active && now_us-g->heartbeat_us>1000000u) {
        fault(g, G2_FAULT_HEARTBEAT); active=false;
    } else if (g->mode==G2_CLOSED_LOOP && g->duty>g->low+.01f && now_us-g->started_us>2000000u &&
               (!g->have_edge || age>g->sensor_timeout_us)) {
        fault(g, G2_FAULT_SENSOR); active=false;
    }
    if (g->startup_active && measured && g->count-g->startup_count>=2u) {
        g->startup_active=false; reset_states(g); g->outputs[0]=g->startup_duty; g->errors[0]=g->reference-y;
    }
    if (g->startup_active && now_us-g->started_us>g->startup_timeout_us) { fault(g, G2_FAULT_STARTUP); active=false; }
    if (g->disturbance_active && now_us-g->disturbance_started_us>=g->disturbance_duration_us)
        g->disturbance_active=false;
    float raw=0, command=0, applied=0, e=g->reference-y;
    if (g->mode==G2_OPEN_LOOP) raw=g->duty;
    if (g->mode==G2_CLOSED_LOOP) {
        if (g->startup_active) raw=g->startup_duty;
        else {
            raw=g->b[0]*e;
            for (unsigned i=1;i<=g->m;++i) raw+=g->b[i]*g->errors[i-1];
            for (unsigned j=1;j<=g->n;++j) raw-=g->a[j]*g->outputs[j-1];
        }
    }
    if (!isfinite(raw)) { fault(g, G2_FAULT_NONFINITE); active=false; raw=0; }
    float bias=g->disturbance_active ? g->disturbance_bias : 0;
    if (active) {
        command=fminf(g->high,fmaxf(g->low,raw));
        applied=fminf(g->high,fmaxf(g->low,command+bias));
    }
    g->board.apply(applied,active);
    if (g->mode==G2_CLOSED_LOOP && !g->startup_active) {
        for (unsigned i=G2_ORDER;i>0;--i) { g->errors[i]=g->errors[i-1]; g->outputs[i]=g->outputs[i-1]; }
        g->errors[0]=e;
        /* Track controller output without accumulating an external bias every tick. */
        g->outputs[0]=applied-bias;
    }
    g->duty=applied;
    unsigned head=atomic_load_explicit(&g->head,memory_order_relaxed);
    unsigned next=(head+1)%G2_QUEUE;
    if (next==atomic_load_explicit(&g->tail,memory_order_acquire)) g->dropped++;
    else {
        g->queue[head]=(G2Sample){.k=g->k,.count=g->count,.t=g->t,.r=g->reference,
            .y=y,.u=applied,.period=(float)g->period_us*1e-6f,
            .sat=active && (raw!=command || applied!=command+bias),
            .u_controller=command,.disturbance=applied-command,.startup=g->startup_active};
        atomic_store_explicit(&g->head,next,memory_order_release);
    }
    g->k++;
}
bool g2_pop(G2 *g, G2Sample *sample) {
    unsigned tail = atomic_load_explicit(&g->tail, memory_order_relaxed);
    if (tail == atomic_load_explicit(&g->head, memory_order_acquire)) return false;
    *sample = g->queue[tail];
    atomic_store_explicit(&g->tail, (tail+1)%G2_QUEUE, memory_order_release);
    return true;
}

void g2_command(G2 *g, const char *line, uint32_t now, char *out, unsigned capacity) {
    unsigned long id = 0; char command[40] = {0}; float args[2*G2_ORDER+5]; unsigned argc = 0;
    char input[512]; bool valid = false;
    if (!line || strlen(line) >= sizeof(input)) goto reply;
    strcpy(input, line);
    char *p = input, *end;
    errno = 0; id = strtoul(p, &end, 10);
    if (errno || end==p || id>2147483647UL || *end!=' ') goto reply;
    p = end+1;
    unsigned len = 0;
    while (*p && *p!=' ' && *p!='\n' && *p!='\r') {
        if (len+1 >= sizeof(command)) goto reply;
        command[len++] = *p++;
    }
    while (*p) {
        while (*p==' ' || *p=='\n' || *p=='\r') ++p;
        if (!*p) break;
        if (argc >= sizeof(args)/sizeof(*args)) goto reply;
        errno = 0; float value = strtof(p, &end);
        if (errno || end==p || !isfinite(value) || (*end && *end!=' ' && *end!='\n' && *end!='\r')) goto reply;
        args[argc++] = value; p = end;
    }
#define CMD(name, count) (strcmp(command, name)==0 && argc==(count))
    if (CMD("GET_INFO", 0)) {
        g->heartbeat_us=now;
        snprintf(out, capacity, "{\"id\":%lu,\"ok\":true,\"firmware\":\"Controle Digital G2\",\"version\":\"1.3.2\",\"protocol\":2,\"startup_ff\":true,\"startup_bumpless\":true,\"actuator_disturbance\":true,\"clock\":\"tim2_us\"}\n", id); return;
    }
    if (CMD("GET_STATUS", 0)) {
        g->heartbeat_us=now;
        snprintf(out, capacity, "{\"id\":%lu,\"ok\":true,\"mode\":%d,\"dropped\":%lu,\"fault_reason\":\"%s\"}\n",
                 id, g->mode, (unsigned long)g->dropped, fault_name(g->fault_reason)); return;
    }
    if (CMD("STOP", 0)) { g2_stop(g); valid=true; }
    else if (CMD("RESET_COUNTER", 0) && g->mode==G2_IDLE) { g->count=0; valid=true; }
    else if (CMD("START_SENSOR_CAL", 0) && g->mode==G2_IDLE) {
        g2_stop(g); g->mode=G2_CALIBRATION; valid=true;
    }
    else if (CMD("STOP_SENSOR_CAL", 0) && g->mode==G2_CALIBRATION) {
        g2_stop(g); g->heartbeat_us=now;
        snprintf(out, capacity, "{\"id\":%lu,\"ok\":true,\"count\":%lu}\n", id, (unsigned long)g->count); return;
    }
    else if (CMD("SET_PPR", 1) && g->mode==G2_IDLE && args[0]>0 && args[0]<=100000) {
        g->ppr=args[0]; valid=true;
    }
    else if (CMD("SET_SAMPLING", 1) && g->mode==G2_IDLE && args[0]>=.001f && args[0]<=1 && g->board.sampling(args[0])) {
        g->Ts=args[0]; g->configured=false; reset_states(g); valid=true;
    }
    else if (CMD("SET_LIMITS", 2) && g->mode==G2_IDLE && args[0]>=0 && args[1]>args[0] && args[1]<=1) {
        g->low=args[0]; g->high=args[1]; valid=true;
    }
    else if (strcmp(command,"CONFIG_CONTROLLER")==0 && g->mode==G2_IDLE && argc>=3) {
        if (args[0]<0 || args[0]>G2_ORDER || args[1]<0 || args[1]>G2_ORDER) goto reply;
        int m=(int)args[0], n=(int)args[1];
        if (args[0]==m && args[1]==n && m>=0 && m<=G2_ORDER && n>=0 && n<=G2_ORDER && argc==(unsigned)(3+m+n)) {
            bool bounded=true;
            for (unsigned i=2; i<argc; ++i) if (fabsf(args[i])>10000) bounded=false;
            if (bounded) {
                g->m=(unsigned)m; g->n=(unsigned)n; g->a[0]=1;
                for (int i=0; i<=m; ++i) g->b[i]=args[2+i];
                for (int j=1; j<=n; ++j) g->a[j]=args[2+m+j];
                reset_states(g); g->configured=true; g->startup_timeout_us=0; valid=true;
            }
        }
    }
    else if (CMD("SET_STARTUP",2) && g->mode==G2_IDLE && g->configured && g->m==1 && g->n==1 && g->a[1]==-1 && args[0]>=g->low && args[0]<=g->high && args[1]>=.05f && args[1]<=1) {
        g->startup_duty=args[0];g->startup_timeout_us=(uint32_t)lroundf(args[1]*1e6f);valid=true;
    }
    else if (CMD("SET_DISTURBANCE",2) && g->mode==G2_CLOSED_LOOP && !g->startup_active && fabsf(args[0])<=.2f && args[1]>=.1f && args[1]<=2) {
        g->disturbance_bias=args[0];g->disturbance_started_us=now;
        g->disturbance_duration_us=(uint32_t)lroundf(args[1]*1e6f);g->disturbance_active=true;valid=true;
    }
    else if (CMD("RESET_CONTROLLER", 0) && g->mode==G2_IDLE) { reset_states(g); valid=true; }
    else if (CMD("START_OPEN_LOOP", 1) && (g->mode==G2_IDLE || g->mode==G2_OPEN_LOOP) && g->ppr>0 && g->high>0 && args[0]>=g->low && args[0]<=g->high) {
        if (g->mode==G2_IDLE) g->started_us=now;
        g->mode=G2_OPEN_LOOP; g->duty=args[0]; valid=true;
    }
    else if (CMD("START_CLOSED_LOOP", 1) && g->mode==G2_IDLE && g->configured && g->ppr>0 && g->high>0 && args[0]>=0 && args[0]<=100000) {
        reset_states(g); g->reference=args[0]; g->started_us=now; g->mode=G2_CLOSED_LOOP;
        g->startup_active=g->startup_timeout_us>0;g->startup_count=g->count;valid=true;
    }
    else if (CMD("SET_SETPOINT", 1) && g->mode==G2_CLOSED_LOOP && args[0]>=0 && args[0]<=100000) {
        g->reference=args[0]; valid=true;
    }
    else if (CMD("MARK_DISTURBANCE", 0) && g->mode==G2_CLOSED_LOOP) valid=true;
reply:
    if (valid) g->heartbeat_us=now;
    else {
        fault(g, G2_FAULT_COMMAND);
        snprintf(out, capacity, "{\"id\":%lu,\"ok\":false,\"error\":\"invalid command or state\",\"fault_reason\":\"%s\"}\n",
                 id, fault_name(g->fault_reason));
        return;
    }
    if (valid && (strcmp(command,"START_OPEN_LOOP")==0 || strcmp(command,"START_CLOSED_LOOP")==0 || strcmp(command,"SET_SETPOINT")==0 || strcmp(command,"SET_DISTURBANCE")==0)) {
        snprintf(out, capacity, "{\"id\":%lu,\"ok\":true,\"start_k\":%lu}\n", id, (unsigned long)g->k);
        return;
    }
    snprintf(out, capacity, "{\"id\":%lu,\"ok\":true,\"error\":\"\"}\n", id);
#undef CMD
}
