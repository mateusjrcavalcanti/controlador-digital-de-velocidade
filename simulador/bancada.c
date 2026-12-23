/* Bancada virtual: liga o g2.c original ao modelo do motor de app/control/simulation.py.
 * params.h é gerado por gerar.py a partir da sessão da bancada. */
#include "g2.h"
#include <string.h>
#include <stdio.h>
#include <math.h>
#include "params.h"
#define EXP(n) __attribute__((export_name(#n)))
static double U; static G2 g; static double speed,pos,now,asym_,nexthb; static unsigned mark; static int id,hb=1,sensor=1; static double angle;
static char in[256],out[512]; static double buf[4096*11];
static void apply_(float d,bool e){U=e?d:0;}
static bool sampling_(float s){return s>0;}
static uint32_t us(double t){return (uint32_t)(uint64_t)t;}
static double interp(double x,const double*a,const double*b,int n){if(x<=a[0])return b[0];for(int i=1;i<n;i++)if(x<=a[i])return b[i-1]+(b[i]-b[i-1])*(x-a[i-1])/(a[i]-a[i-1]);return b[n-1];}
EXP(in_ptr) char*in_ptr(void){return in;}
EXP(out_ptr) char*out_ptr(void){return out;}
EXP(buf_ptr) double*buf_ptr(void){return buf;}
EXP(command) int command(void){char l[300];snprintf(l,sizeof l,"%d %s\n",++id,in);g2_command(&g,l,us(now),out,sizeof out);return strstr(out,"\"ok\":true")!=0;}
EXP(bench_init) void bench_init(double phase,double asym){U=0;speed=0;pos=phase;mark=0;now=5e6;nexthb=0;asym_=asym;id=0;hb=1;sensor=1;angle=0;g2_init(&g,(G2Board){apply_,sampling_});}
EXP(rest) void rest(double phase){speed=0;pos=phase;}
EXP(set_asym) void set_asym(double a){asym_=a;}
EXP(set_links) void set_links(int pc,int sens){hb=pc;sensor=sens;}
EXP(mode) int mode(void){return g.mode;}
EXP(fault_reason) int fault_reason(void){return g.fault_reason;}
EXP(true_speed) double true_speed(void){return speed;}
EXP(angle_rev) double angle_rev(void){return angle;}
static void plant(double T){int n=20;double dt=T*1e-6/n,dec=exp(-dt/P_TAU),ap=U;
  double up=interp(ap,UP_D,UP_R,UP_N),dn=interp(ap,DN_D,DN_R,DN_N);up=up>0?fmax(0,up*P_SCALE+P_OFF):0;dn=dn>0?fmax(0,dn*P_SCALE+P_OFF):0;
  for(int j=0;j<n;j++){int mv=speed>10;double eq=((!mv&&ap<P_START)||(mv&&ap<P_SUST))?0:(mv?dn:up);
    double nx=fmax(0,eq+(speed-eq)*dec),adv=(speed+nx)*.5*dt*2/60.,tot=pos+adv,lim;angle=fmod(angle+adv/2,1.);
    while(lim=1.0+((mark&1)?asym_:-asym_),tot>=lim){double f=adv>0?(lim-pos)/adv:0;if(sensor)g2_capture(&g,(uint32_t)(uint64_t)llround(now+(j+f)*dt*1e6));tot-=lim;pos-=lim;mark++;}
    pos=tot;speed=nx;}
  now+=T;}
/* Devolve o número de amostras, com 11 campos cada. */
EXP(step) int step(int ticks){int c=0;G2Sample s;for(int i=0;i<ticks&&c<4096;i++){
    if(hb&&now>=nexthb){char l[40],r[512];snprintf(l,sizeof l,"%d GET_STATUS\n",++id);g2_command(&g,l,us(now),r,sizeof r);nexthb=now+3e5;}
    g2_tick(&g,us(now));
    while(c<4096&&g2_pop(&g,&s)){double*b=buf+11*c++;b[0]=s.k;b[1]=s.t;b[2]=s.r;b[3]=s.y;b[4]=s.u;b[5]=s.sat;b[6]=s.count;b[7]=s.period;b[8]=s.u_controller;b[9]=s.disturbance;b[10]=s.startup;}
    plant(9333);}return c;}
