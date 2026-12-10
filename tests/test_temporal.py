import unittest
from datetime import datetime,timezone,timedelta
from src.temporal import select_reference

class TemporalTests(unittest.TestCase):
    def test_selects_nearest_verified_same_session_and_blocks_future(self):
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        def row(offset,**kw):
            return dict(session_id=kw.get('session_id','s'), instrument='EUR/USD OTC', verification=kw.get('verification','verificado'),status='aceptado',clock_source='captura_utc_verificada',timestamp=(t+timedelta(seconds=offset)).isoformat())
        rows=[row(.2,session_id='otra'),row(.3,verification='sin verificar'),row(.6),row(-.8)]
        result=select_reference(rows,t,'s','EUR/USD OTC',1,available_at=t)
        self.assertEqual(result['status'],'disponible'); self.assertEqual(result['difference_seconds'],.8)
        self.assertEqual(select_reference(rows,t,'s','OTRO',1)['status'],'indeterminado')
    def test_unverified_never_selected(self):
        self.assertEqual(select_reference([],datetime.now(timezone.utc),'s','X')['status'],'indeterminado')
if __name__=='__main__': unittest.main()
