"""Manual market identification. Unknown values remain unknown."""
from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class MarketContext:
    instrument: str = ''
    market: str = 'desconocido'
    product: str = ''
    timeframe: str = ''
    horizon_seconds: int = 30
    provenance: str = 'manual sin verificar'

    def __post_init__(self):
        if self.market not in ('OTC', 'convencional', 'desconocido'):
            raise ValueError('Modalidad inválida')
        if self.horizon_seconds not in (30, 60):
            raise ValueError('Horizonte inválido')
        if any(len(x)>100 for x in (self.instrument,self.product,self.timeframe)):
            raise ValueError('Campo demasiado largo')

    def to_dict(self): return asdict(self)
