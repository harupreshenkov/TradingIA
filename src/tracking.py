"""Conservative matching of consecutive visual candle detections."""
from statistics import median
from uuid import uuid4

class CandleTracker:
    def __init__(self):
        self.previous = []
        self.title = None
        self.size = None
        self.region = None

    def update(self, result, title):
        current = [dict(c) for c in result.get('all_candles', [])]
        size = tuple(result.get('image_size', ()))
        region = result.get('region')
        reason = None
        if not result.get('recognized') or not region or len(current) < 4:
            self.previous = []
            for candle in current:
                candle['id'] = uuid4().hex
                candle['closure'] = 'desconocido'
                candle['tracking'] = 'indeterminado'
            return {'status': 'indeterminado', 'reason': 'Detección insuficiente', 'candles': current}
        if self.title is not None and title != self.title:
            reason = 'Cambio de pestaña o instrumento posible'
        elif self.size and self.size != size:
            reason = 'Cambio de resolución o zoom posible'
        elif self.region and tuple(self.region) != tuple(region) and result.get('region_mode') == 'manual':
            reason = 'Región modificada'
        previous = [] if reason else self.previous
        shift = None
        if len(previous) >= 4:
            shifts = [b['x']-a['x'] for a in previous for b in current
                      if a['direction'] == b['direction'] and abs(a['width']-b['width']) <= 2
                      and abs(a['body_top']-b['body_top']) <= 3 and abs(a['body_bottom']-b['body_bottom']) <= 3]
            clusters = [(v, sum(abs(x-v) <= 2 for x in shifts)) for v in shifts]
            clusters.sort(key=lambda x: x[1], reverse=True)
            if clusters and clusters[0][1] >= 3:
                shift = clusters[0][0]
                rivals = [n for v,n in clusters if abs(v-shift) > 4]
                if rivals and max(rivals) >= clusters[0][1]: shift = None
        matched = set()
        for candle in current:
            candle['closure'] = 'desconocido'
            candle['tracking'] = 'indeterminado'
            if shift is None: continue
            choices = [a for a in previous if a['id'] not in matched and abs((a['x']+shift)-candle['x']) <= 2
                       and abs(a['width']-candle['width']) <= 2]
            if len(choices) == 1:
                old = choices[0]
                candle['id'] = old['id']
                matched.add(old['id'])
                candle['tracking'] = 'correspondencia posible'
                candle['changes'] = {k: candle[k]-old[k] for k in ('body_top','body_bottom','high','low')}
        for candle in current:
            candle.setdefault('id', uuid4().hex)
        if current:
            current[-1]['closure'] = 'posiblemente en formación'
        self.previous, self.title, self.size, self.region = current, title, size, region
        return {'status': 'seguimiento posible' if shift is not None else 'indeterminado',
                'reason': reason or ('Desplazamiento estimado en píxeles, sin precios' if shift is not None else 'Sin alineación visual inequívoca'),
                'shift_px': shift, 'candles': current}
