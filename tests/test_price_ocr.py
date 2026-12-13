import unittest
import numpy as np
from src.price_ocr import interpret

class PriceOCRTests(unittest.TestCase):
    def test_positive_is_unverified(self):
        self.assertEqual(interpret([([[0,0],[1,1]], '1.23456', .97)])['state'], 'observado_no_verificado')
    def test_ambiguous_or_multiple_are_rejected(self):
        self.assertEqual(interpret([([], '1.23', .4)])['state'], 'indeterminado')
        self.assertEqual(interpret([([], '1.23', .99), ([], '1.24', .99)])['state'], 'indeterminado')
        self.assertEqual(interpret([([], '1.O3', .99)])['state'], 'indeterminado')
        self.assertEqual(interpret(None)['state'], 'indeterminado')

    def test_confidence_types_and_invalid_engine_results(self):
        for score in (.95, '0.95'):
            with self.subTest(score=score):
                reading = interpret([([], '1.2345', score)])
                self.assertEqual(reading['state'], 'observado_no_verificado')
                self.assertEqual(reading['value'], 1.2345)
        for score in ('bad', None, float('nan'), float('inf'), '-inf', -0.1, 1.1, True, np.bool_(True)):
            with self.subTest(score=score):
                self.assertEqual(interpret([([], '1.2345', score)])['state'], 'indeterminado')
        for output in (42, 'unexpected', [[1]], np.array([1, 2])):
            with self.subTest(output=type(output)):
                self.assertEqual(interpret(output)['state'], 'indeterminado')
if __name__=='__main__': unittest.main()
