import unittest

from PIL import Image, ImageDraw

from src.chart_analysis import analyze_chart, draw_analysis_overlay


def synthetic_chart(directions, centers):
    image = Image.new("RGB", (800, 450), (24, 33, 43))
    draw = ImageDraw.Draw(image)
    for index, (direction, center) in enumerate(zip(directions, centers)):
        x = 140 + index * 48
        color = (15, 190, 105) if direction == "alcista" else (220, 75, 60)
        draw.line((x + 5, center - 28, x + 5, center + 28), fill=color, width=2)
        draw.rectangle((x, center - 11, x + 10, center + 11), fill=color)
    return image


class ChartAnalysisTests(unittest.TestCase):
    def test_detects_candle_shapes_and_describes_visible_upward_movement(self):
        image = synthetic_chart(
            ["alcista", "alcista", "bajista", "alcista", "alcista", "alcista"],
            [300, 280, 275, 250, 220, 210],
        )
        result = analyze_chart(image)
        self.assertTrue(result["recognized"])
        self.assertEqual(len(result["candles"]), 6)
        self.assertEqual(result["trend"], "Alcista visual")
        self.assertEqual(result["momentum"], "Alcista observado")
        self.assertIn("no es una señal", result["scenario"])
        overlay = draw_analysis_overlay(image, result)
        self.assertEqual(overlay.size, image.size)

    def test_reports_wait_when_image_has_no_candles(self):
        result = analyze_chart(Image.new("RGB", (800, 450), (24, 33, 43)))
        self.assertFalse(result["recognized"])
        self.assertEqual(result["trend"], "Sin evidencia suficiente")
        self.assertTrue(result["scenario"].startswith("ESPERAR:"))
        self.assertEqual(result["candles"], [])

    def test_detects_downward_movement_without_probabilities(self):
        image = synthetic_chart(
            ["bajista"] * 5,
            [170, 195, 220, 245, 270],
        )
        result = analyze_chart(image)
        self.assertTrue(result["recognized"])
        self.assertEqual(result["trend"], "Bajista visual")
        self.assertEqual(result["momentum"], "Bajista observado")
        self.assertNotIn("%", result["scenario"])

    def test_ignores_black_bars_and_unrelated_ui_shapes(self):
        image = synthetic_chart(["alcista", "bajista", "alcista", "bajista", "alcista"],
                                [250, 240, 220, 210, 190])
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 150, 799, 165), fill=(0, 0, 0))
        draw.rectangle((30, 190, 85, 260), fill=(0, 180, 80))
        draw.rectangle((740, 185, 795, 255), fill=(210, 60, 50))
        result = analyze_chart(image)
        self.assertTrue(result["recognized"])
        self.assertLessEqual(len(result["candles"]), 5)
        self.assertTrue(all(c["width"] <= 28 for c in result["all_candles"]))


if __name__ == "__main__":
    unittest.main()
