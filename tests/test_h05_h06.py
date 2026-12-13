import unittest
from src.market_context import MarketContext
from src.calibration import calibrate, estimate_price, estimate_position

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

    def test_normalized_axis_accepts_three_consistent_points(self):
        result = calibrate([(0, 3), (.5, 2), (1, 1)], .001, coordinate_space='normalized')
        self.assertEqual(result['status'], 'experimental')
        self.assertAlmostEqual(result['slope'], -2)
        self.assertAlmostEqual(result['intercept'], 3)
        boundary = calibrate([(.2, 2.6), (.205, 2.59), (.21, 2.58)], .001, coordinate_space='normalized')
        self.assertEqual(boundary['status'], 'experimental')

    def test_normalized_axis_rejects_invalid_geometry_and_scale(self):
        cases = [
            ([(0, 3), (.5, 2)], .01, 'linear'),
            ([(0, 3), (0, 3), (1, 1)], .01, 'linear'),
            ([(0, 3), (.0001, 2.9998), (1, 1)], .01, 'linear'),
            ([(0, 3), (.004, 2.992), (.008, 2.984)], .01, 'linear'),
            ([(0, 1), (.5, 2), (1, 3)], .01, 'linear'),
            ([(0, 3), (.5, 1), (1, 2)], 10, 'linear'),
            ([(0, 3), (.5, 2.2), (1, 1)], .01, 'linear'),
            ([(0, 3), (.5, 2), (1, 1)], .01, 'log'),
            ([(0, 3), (.5, float('nan')), (1, 1)], .01, 'linear'),
            ([(0, 3), (float('inf'), 2), (1, 1)], .01, 'linear'),
            ([(0, 3), (.5, 2), (1, 1)], float('nan'), 'linear'),
            ([(-.1, 3), (.5, 2), (1, 1)], .01, 'linear'),
        ]
        for labels, tolerance, scale in cases:
            with self.subTest(labels=labels, tolerance=tolerance, scale=scale):
                self.assertEqual(calibrate(labels, tolerance, scale, 'normalized')['status'], 'indeterminado')

    def test_conversion_roundtrip_and_legacy_pixels(self):
        result = calibrate([(0, 3), (.25, 2.5), (.5, 2), (1, 1)], .001, coordinate_space='normalized')
        self.assertEqual(result['coordinate_space'], 'normalized')
        reading = estimate_price(result, .25)
        self.assertEqual(reading['price_type'], 'estimado')
        self.assertAlmostEqual(reading['value'], 2.5)
        self.assertAlmostEqual(estimate_position(result, reading['value'])['value'], .25)
        self.assertEqual(estimate_price(result, 1.1)['status'], 'indeterminado')
        self.assertEqual(estimate_position(result, float('nan'))['status'], 'indeterminado')
        self.assertEqual(estimate_position(result, 10)['status'], 'indeterminado')
        pixels = calibrate([(10, 3), (20, 2), (30, 1)], .001)
        self.assertEqual(pixels['coordinate_space'], 'pixels')
        self.assertAlmostEqual(estimate_price(pixels, 20)['value'], 2)
        self.assertAlmostEqual(estimate_position(pixels, 2)['value'], 20)

if __name__=='__main__': unittest.main()
