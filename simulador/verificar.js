// Compara a bancada virtual com os ensaios reais em 20 posições iniciais do disco.
const fs=require('fs'),path=require('path'),{TS,makeBench,agreement,trial}=require('./nucleo.js');
const page=fs.readFileSync(path.join(__dirname,'bancada-virtual-g2.html'),'utf8');
const [,json,wasm]=page.match(/^const D=(\{.*\}),W="([^"]+)";$/m),D=JSON.parse(json);
const failures=[],check=(ok,text)=>{if(!ok)failures.push(text);};
const range=(v,n=1)=>`${Math.min(...v).toFixed(n)} a ${Math.max(...v).toFixed(n)}`;
const y=rows=>rows.map(q=>q.y),real=rows=>rows.map(q=>q[2]);
const good=q=>q.fit>=70&&q.percent<10;
const meets=m=>m.overshoot<=D.req.overshoot&&m.Tacom!==null&&m.Tacom<=D.req.Tacom&&Math.abs(m.steady_error)<=D.req.steady_error;
(async()=>{
  const bench=await makeBench(Buffer.from(wasm,'base64'),D),phases=[...Array(20).keys()].map(i=>i/20);
  check(D.num.every(Number.isFinite),'coeficientes do PI ausentes');
  const start=phases.map(p=>trial(bench,D,'partida',p,D.asym)),step=phases.map(p=>trial(bench,D,'degrau',p,D.asym));
  const groups={
    'Partida':start.map(t=>agreement(y(t.rows),real(D.r19))),
    'Mudança de referência':step.map(t=>agreement(y(t.step),real(D.r20.slice(D.iSp,D.iD0)))),
    'Ensaio completo':step.map(t=>agreement(y(t.rows),real(D.r20)))};
  for(const [name,q] of Object.entries(groups)){
    console.log(`${name}: FIT ${range(q.map(v=>v.fit))}% · RMSE ${range(q.map(v=>v.rmse))} RPM · ${q.filter(good).length}/20 posições no critério`);
    check(q.every(v=>v.percent<10),`${name}: RMSE acima de 10% da excursão`);
    // A posição do disco na partida real não foi registrada e desloca a curva no tempo.
    check(name==='Partida'?q.some(good):q.every(good),`${name}: FIT abaixo de 70%`);
  }
  for(const [name,m] of [['Partida',start.map(t=>t.m)],['Mudança de referência',step.map(t=>t.m)]]){
    console.log(`${name}: sobressinal ${range(m.map(v=>v.overshoot),2)}% · acomodação ${range(m.map(v=>v.Tacom??Infinity),3)} s · erro ${range(m.map(v=>v.steady_error),2)} RPM`);
    check(m.every(meets),`${name}: requisito de desempenho não atendido`);
  }
  for(const [name,links,reason] of [['PC sem comunicação',[0,1],1],['Sensor sem pulsos',[1,0],2]]){
    bench.x.bench_init(.05,D.asym);bench.setup();bench.start(D.ref);bench.run(3);bench.x.set_links(...links);
    let n=0;while(bench.x.mode()!==4&&n<300){bench.step(1);n++;}
    const last=bench.step(1)[0];console.log(`${name}: motor cortado em ${(n*TS).toFixed(2)} s`);
    check(bench.x.mode()===4&&bench.x.fault_reason()===reason&&last.u===0,`${name}: proteção não atuou`);
  }
  if(failures.length){console.error('REPROVADO\n- '+failures.join('\n- '));process.exit(1);}console.log('APROVADO');
})().catch(e=>{console.error(e);process.exit(1);});
