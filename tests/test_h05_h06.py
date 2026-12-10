import unittest
from src.market_context import MarketContext
from src.calibration import calibrate

class H05H06Tests(unittest.TestCase):
    def test_context_unknown_and_manual_validation(self):
        self.assertEqual(MarketContext().market, 'desconocido')
        with self.assertRaises(ValueError): MarketContext(market='inventado')
        with self.assertRaises(ValueError): MarketContext(horizon_seconds=1)
        self.assertEqual(MarketContext(instrument='EUR/USD',market='OTC').provenance, 'manual sin verificar')

    def test_calibration_rejects_insufficient_or_inconsistent_points(self):
        self.assertEqual(calibrate([(10,2),(20,1)],.01)['status'],'indeterminado')
        self.assertEqual(calibrate([(10,2),(20,1),(30,2)],.01)['status'],'indeterminado')
        self.assertEqual(calibrate([(10,2),(20,1),(30,.5)],.01,scale='log')['status'],'indeterminado')

    def test_calibration_matches_synthetic_axis(self):
        result=calibrate([(10,1.3),(20,1.2),(30,1.1)],.0001)
        self.assertEqual(result['status'],'experimental')
        self.assertAlmostEqual(result['slope'], -.01)
        self.assertAlmostEqual(result['max_error'],0)

if __name__=='__main__': unittest.main()
