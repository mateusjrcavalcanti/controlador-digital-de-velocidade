"""Fit physical lag using pulse integrals, independently of the held RPM output."""
import numpy as np
from scipy.optimize import least_squares


def fit_physical_dynamics(samples, Ts, ppr, characterization, split):
    t=np.asarray([r['t']-samples[0]['t'] for r in samples])
    u=np.asarray([r['u'] for r in samples]);y=np.asarray([r['y'] for r in samples])
    count=np.asarray([r['raw_sensor'] for r in samples]);period=np.asarray([r['period'] for r in samples])
    increments=np.diff(count);events=np.flatnonzero(increments>0)+1
    if len(events)<20 or np.any(increments[increments>0]!=1):
        raise ValueError('Pulsos insuficientes ou múltiplos entre amostras para identificar a dinâmica física.')
    if np.any(period[events[1:]]<=0):raise ValueError('Períodos de pulsos inválidos durante identificação.')
    changes=np.r_[0,np.flatnonzero(np.abs(np.diff(u))>.005)+1]
    train_changes=changes[changes<split]
    if len(train_changes)!=2:raise ValueError('O primeiro ciclo deve conter dois patamares.')
    curve=sorted((p['duty'],p['rpm']) for p in characterization['points'] if p['direction']=='down')
    duties,speeds=zip(*curve);measured=[];static=[]
    for i,start in enumerate(train_changes):
        end=train_changes[i+1] if i+1<len(train_changes) else split
        measured.append(float(np.mean(y[max(start,end-max(10,int(1/Ts))):end])))
        static.append(float(np.interp(u[start],duties,speeds)))
    if static[1]-static[0]<10:raise ValueError('Excitação insuficiente na curva estática.')
    scale=(measured[1]-measured[0])/(static[1]-static[0]);offset=measured[0]-scale*static[0]
    if not .5<=scale<=2 or abs(offset)>.2*characterization['rpm_max']:
        raise ValueError('Curva estática e ensaio de identificação incompatíveis.')
    starts=t[changes];targets=np.maximum(0,scale*np.interp(u[changes],duties,speeds)+offset)
    anchor=t[events[0]];edges=np.r_[anchor,anchor+np.cumsum(period[events[1:]])]
    train=edges[1:]<t[split]
    # Each captured edge lies between two observed timer samples.
    cumulative=edges-anchor;slack=max(5e-6,Ts*.03)
    lo=max(-Ts,float(np.max(t[events-1]-anchor-cumulative))-slack)
    hi=min(0.,float(np.min(t[events]-anchor-cumulative))+slack)
    if lo>=hi:raise ValueError('Períodos e timestamps dos pulsos não são coerentes.')
    def integral(query,tau):
        values=np.zeros_like(query);speed=0.;area=0.
        for j,begin in enumerate(starts):
            end=starts[j+1] if j+1<len(starts) else t[-1]+1
            mask=(query>=begin)&(query<end);dt=query[mask]-begin
            values[mask]=area+targets[j]*dt+(speed-targets[j])*tau*(-np.expm1(-dt/tau))
            duration=end-begin;area+=targets[j]*duration+(speed-targets[j])*tau*(-np.expm1(-duration/tau))
            speed=targets[j]+(speed-targets[j])*np.exp(-duration/tau)
        return values
    weights=np.full(len(edges)-1,.2)
    for begin in starts[:2]:weights[(edges[1:]>=begin)&(edges[1:]<begin+.6)]=1
    pulse_area=60/ppr
    def residual(parameters):
        areas=np.diff(integral(edges+parameters[1],parameters[0]))
        return (((areas-pulse_area)/pulse_area)*weights)[train]
    fit=least_squares(residual,[.05,(lo+hi)/2],bounds=([.002,lo],[1.,hi]),loss='soft_l1',f_scale=.03)
    tau,time_offset=map(float,fit.x)
    intervals=np.diff(edges);predicted=np.diff(integral(edges+time_offset,tau))/intervals
    observed=pulse_area/intervals;error=observed[~train]-predicted[~train]
    rmse=float(np.sqrt(np.mean(error**2)))
    fit_percent=float(100*(1-np.linalg.norm(error)/max(np.linalg.norm(observed[~train]-np.mean(observed[~train])),1e-9)))
    accepted=bool(fit.success and fit_percent>=70 and rmse<.1*np.ptp(observed[~train]))
    return {'tau':tau,'static_scale':scale,'static_offset':offset,'edge_time_offset':time_offset,
            'rmse':rmse,'fit_percent':fit_percent,'accepted':accepted,
            'training_pulse_intervals':int(sum(train)),'validation_pulse_intervals':int(sum(~train)),
            'method':'Integral de RPM entre bordas = 60/PPR; ajuste no primeiro ciclo, validação no segundo',
            'assumptions':'Dinâmica física de primeira ordem, curva estática corrigida pelos patamares de treino; RPM média por intervalo de pulso.'}
