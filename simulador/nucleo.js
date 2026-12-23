// Núcleo compartilhado pela interface e por verificar.js.
const TS=0.009333, N=11;
async function makeBench(bytes,D){
  const {instance}=await WebAssembly.instantiate(bytes,{}); const x=instance.exports; x._initialize();
  const enc=new TextEncoder(),dec=new TextDecoder();
  const b={x,
    cmd(s){const m=new Uint8Array(x.memory.buffer),p=x.in_ptr(),e=enc.encode(s);m.set(e,p);m[p+e.length]=0;const ok=!!x.command();
      const o=x.out_ptr(),h=new Uint8Array(x.memory.buffer);let q=o;while(h[q])q++;return {ok,text:dec.decode(h.slice(o,q)).trim()};},
    step(n){const c=x.step(n),f=new Float64Array(x.memory.buffer,x.buf_ptr(),c*N),r=[];
      for(let i=0;i<c;i++){const o=i*N;r.push({k:f[o],t:f[o+1],r:f[o+2],y:f[o+3],u:f[o+4],sat:f[o+5],count:f[o+6],period:f[o+7],uc:f[o+8],d:f[o+9],startup:f[o+10]});}return r;},
    run(sec){let r=[],n=Math.ceil(sec/TS);while(n>0){const q=Math.min(n,1000);r=r.concat(b.step(q));n-=q;}return r;},
    startDuty(ref){const v=(ref-D.off)/D.scale,f=c=>{const p=[...c].sort((a,b)=>a[1]-b[1]||a[0]-b[0]);if(v>=p[p.length-1][1])return p[p.length-1][0];
      for(let i=p.length-1;i>0;i--)if(v>=p[i-1][1])return p[i-1][0]+(p[i][0]-p[i-1][0])*(v-p[i-1][1])/(p[i][1]-p[i-1][1]);return p[0][0];};
      return Math.max(D.start,Math.min(f(D.curves.up),f(D.curves.down)));},
    setup(){return ['GET_INFO','SET_PPR 2','SET_SAMPLING 0.00933327','SET_LIMITS 0 1'].map(b.cmd);},
    start(ref){const a=[b.cmd('STOP'),b.cmd(`CONFIG_CONTROLLER 1 1 ${D.num[0]} ${D.num[1]} -1`),b.cmd(`SET_STARTUP ${b.startDuty(ref)} 0.5`),b.cmd(`START_CLOSED_LOOP ${ref}`)];return a.find(z=>!z.ok)||a[3];}};
  return b;}
function metrics(s,target){const t0=s[0].t,amp=Math.abs(target-s[0].y),dir=target>=s[0].y?1:-1;let mx=-1e9,pk=0,last=-1;
  s.forEach((q,i)=>{const v=dir*(q.y-target);if(v>mx){mx=v;pk=i;}if(Math.abs(q.y-target)>.02*Math.max(Math.abs(target),1))last=i;});
  const n=Math.max(1,Math.floor(s.length/10)),m=s.slice(-n).reduce((a,q)=>a+q.y,0)/n;
  return {overshoot:Math.max(0,mx)/Math.max(amp,1)*100,Tp:s[pk].t-t0,Tacom:last<0?0:last+1<s.length?s[last+1].t-t0:null,steady_error:target-m,peak:Math.max(...s.map(q=>Math.abs(q.y-target)))};}
// Mesmo critério usado no projeto para validar o modelo da planta.
function agreement(sim,real){const n=Math.min(sim.length,real.length),r=real.slice(0,n),m=r.reduce((a,v)=>a+v,0)/n;let e=0,s=0;
  r.forEach((v,i)=>{e+=(v-sim[i])**2;s+=(v-m)**2;});const rmse=Math.sqrt(e/n);return {fit:100*(1-Math.sqrt(e/s)),rmse,percent:100*rmse/(Math.max(...r)-Math.min(...r))};}
function trial(b,D,kind,phase,asym){b.x.bench_init(phase,asym);b.setup();
  if(kind==='partida'){b.start(D.ref);const s=b.run(6);return {rows:s,m:metrics(s,D.ref)};}
  b.start(D.ref);const a=b.run(2.044);b.cmd(`SET_SETPOINT ${D.ref2}`);const c=b.run(2.072);b.cmd('SET_DISTURBANCE -0.05 1');const d=b.run(6);
  let l=-1;d.forEach((q,i)=>{if(Math.abs(q.d)>1e-5)l=i;});return {rows:[...a,...c,...d],step:c,m:metrics(c,D.ref2),md:metrics(d.slice(l+1),D.ref2)};}
if(typeof module!=='undefined')module.exports={TS,makeBench,metrics,agreement,trial};
