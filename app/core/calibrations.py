"""Reusable measured sensor calibrations, with immutable run provenance."""
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from app.control.analysis import calibrate
from app.core.persistence import write_json


class CalibrationStore:
    def __init__(self, root):
        self.root=Path(root)
        self.directory=self.root/'calibrations'

    @staticmethod
    def signature(hardware):
        # GPIO/board IDs do not identify a physical motor or sensor. Reuse is
        # explicitly adopted by the operator for the same mechanical assembly.
        if not isinstance(hardware,dict): raise ValueError('Identificação do hardware inválida.')
        return {key:hardware.get(key) for key in ('board','plant','motor','sensor')}

    @staticmethod
    def validated_result(result):
        counts=result['counts']; revolutions=result['revolutions']; ppr=result['PPR']
        if (not isinstance(counts,list) or len(counts)!=3
                or any(isinstance(count,bool) or not isinstance(count,int) or count<=0 for count in counts)
                or isinstance(revolutions,bool) or not isinstance(revolutions,int) or revolutions<=0
                or isinstance(ppr,bool) or not isinstance(ppr,(int,float)) or not math.isfinite(ppr)):
            raise ValueError('A calibração salva não contém três contagens válidas.')
        computed=calibrate(counts,revolutions)
        if not math.isclose(ppr,computed['PPR'],rel_tol=1e-9,abs_tol=1e-9):
            raise ValueError('O PPR salvo não corresponde às contagens de origem.')
        return computed

    def save(self, ctx, result, calibrated_at=None):
        if ctx.mode!='real' or result.get('origin','measured')!='measured':
            raise ValueError('Somente uma calibração aferida pode gerar um novo registro.')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',ctx.run_id):
            raise ValueError('Execução de origem inválida.')
        result=self.validated_result(result)
        calibrated_at=calibrated_at or datetime.now(timezone.utc).isoformat()
        if datetime.fromisoformat(calibrated_at).tzinfo is None:
            raise ValueError('Data da calibração sem fuso horário.')
        record={'id':'cal_'+uuid.uuid4().hex,'source_run_id':ctx.run_id,'mode':'real',
                'calibrated_at':calibrated_at,
                'hardware':dict(ctx.hardware),'result':result}
        write_json(self.directory/f'{record["id"]}.json',record)
        return record

    def load(self, identifier, ctx):
        if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',identifier):
            raise ValueError('Identificador de calibração inválido.')
        try:
            record=json.loads((self.directory/f'{identifier}.json').read_text(encoding='utf-8'))
            if (record['id']!=identifier or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',record['source_run_id']) or record['mode']!='real'
                    or self.signature(record['hardware'])!=self.signature(ctx.hardware)):
                raise ValueError('A calibração pertence a outro conjunto de hardware.')
            timestamp=datetime.fromisoformat(record['calibrated_at'])
            if timestamp.tzinfo is None: raise ValueError('Data da calibração sem fuso horário.')
            record['result']=self.validated_result(record['result'])
            return record
        except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:
            raise ValueError('Não foi possível validar a calibração salva.') from exc

    def latest(self, ctx):
        records=[]
        for path in self.directory.glob('*.json'):
            try: records.append(self.load(path.stem,ctx))
            except ValueError: continue
        if not records:
            # Adopt accepted results from versions predating the calibration
            # registry. Never infer a calibration from a bare parameter value.
            from app.core.experiment_context import ExperimentContext
            for path in (self.root/'runs').glob('*/session.json'):
                try:
                    data=json.loads(path.read_text(encoding='utf-8'))
                    if not isinstance(data,dict) or not isinstance(data.get('results'),dict) or not isinstance(data.get('steps'),dict): continue
                    result=data['results'].get('3',{})
                    if not isinstance(result,dict): continue
                    if (data.get('mode')!='real' or data.get('steps',{}).get('3')!='done'
                            or result.get('origin','measured')!='measured'
                            or self.signature(data.get('hardware',{}))!=self.signature(ctx.hardware)):
                        continue
                    source=ExperimentContext(**data)
                    self.validated_result(result)
                    measured=next((event['time'] for event in reversed(source.events)
                                   if event.get('text')=='Etapa 3 concluída'),None)
                    if measured is None:
                        measured=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat()
                    record=self.save(source,result,measured)
                    records.append(self.load(record['id'],ctx))
                except (OSError,ValueError,KeyError,TypeError,AttributeError): continue
        return max(records,key=lambda record:datetime.fromisoformat(record['calibrated_at']).timestamp()) if records else None
