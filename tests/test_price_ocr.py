import unittest
from src.price_ocr import interpret

class PriceOCRTests(unittest.TestCase):
    def test_positive_is_unverified(self):
        self.assertEqual(interpret([([[0,0],[1,1]], '1.23456', .97)])['state'], 'observado_no_verificado')
    def test_ambiguous_or_multiple_are_rejected(self):
        self.assertEqual(interpret([([], '1.23', .4)])['state'], 'indeterminado')
        self.assertEqual(interpret([([], '1.23', .99), ([], '1.24', .99)])['state'], 'indeterminado')
        self.assertEqual(interpret([([], '1.O3', .99)])['state'], 'indeterminado')
        self.assertEqual(interpret(None)['state'], 'indeterminado')
if __name__=='__main__': unittest.main()
