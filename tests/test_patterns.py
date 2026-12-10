import unittest
from src.patterns import recognize


def candle(top, bottom, high, low, direction='alcista'):
    return dict(body_top=top, body_bottom=bottom, high=high, low=low,
                body_height=bottom-top, range_height=low-high,
                upper_wick=top-high, lower_wick=low-bottom, direction=direction)

class PatternTests(unittest.TestCase):
    def state(self, candles, name):
        return next(p['estado'] for p in recognize(candles, len(candles)-1) if p['id']==name)
    def test_doji_candidate_and_negative(self):
        self.assertEqual(self.state([candle(49,50,40,60)], 'doji'), 'candidato')
        self.assertEqual(self.state([candle(42,58,40,60)], 'doji'), 'no detectado')
    def test_missing_previous_is_indeterminate(self):
        self.assertEqual(self.state([candle(42,58,40,60)], 'envolvente_alcista'), 'indeterminado')
    def test_engulfing_with_missing_context_is_indeterminate(self):
        pair=[candle(46,54,44,56,'bajista'), candle(42,58,40,60)]
        self.assertEqual(self.state(pair, 'envolvente_alcista'), 'indeterminado')
    def test_all_sources_and_version_present(self):
        rules=recognize([candle(49,50,40,60)], 0)
        self.assertEqual(len(rules), 12)
        self.assertTrue(all(x['fuente'].startswith('atlas_v1:p') and x['version'] for x in rules))

if __name__ == '__main__': unittest.main()
