from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import uuid
import platform
from importlib.metadata import version, PackageNotFoundError


def software_metadata():
    versions = {}
    for name in ('control', 'numpy', 'scipy', 'PySide6', 'matplotlib', 'pyserial'):
        try: versions[name] = version(name)
        except PackageNotFoundError: versions[name] = 'unavailable'
    return {'analysis_revision': 3, 'python': platform.python_version(), 'platform': platform.platform(), 'packages': versions,
            'units': {'t': 's', 'Ts': 's', 'r': 'RPM', 'y': 'RPM', 'u': 'duty [0,1]', 'period': 's'}}


@dataclass
class ExperimentContext:
    run_id: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:8])
    mode: str = 'real'
    hardware: dict = field(default_factory=lambda: {'board': 'WeAct STM32H723', 'plant': 'PICDEM', 'group': 'G2'})
    parameters: dict = field(default_factory=dict)
    results: dict = field(default_factory=dict)
    steps: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    official: bool = False
    metadata: dict = field(default_factory=software_metadata)

    def __post_init__(self):
        if self.mode != 'real':
            raise ValueError('Somente execuções de bancada real podem ser abertas.')

    def event(self, text):
        self.events.append({'time': datetime.now(timezone.utc).isoformat(), 'text': text})

    def to_dict(self):
        return asdict(self)
