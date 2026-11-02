import unittest

from src.tools.product_tools import _product_relevance


class ProductSearchTest(unittest.TestCase):
    def test_paddle_name_ranks_above_accessory_description(self):
        paddle = {
            "name": "Vợt Pickleball Joola Hyperion",
            "brand": "JOOLA",
            "description": "Vợt thi đấu",
        }
        bag = {
            "name": "Balo Pickleball Joola Tour Elite",
            "brand": "JOOLA",
            "description": "Balo đựng vợt Joola",
        }

        self.assertGreater(
            _product_relevance(paddle, "vợt joola"),
            _product_relevance(bag, "vợt joola"),
        )

    def test_ranking_is_diacritic_insensitive(self):
        product = {"name": "Vợt Pickleball", "brand": "", "description": ""}

        self.assertEqual(
            _product_relevance(product, "vot"),
            _product_relevance(product, "vợt"),
        )


if __name__ == "__main__":
    unittest.main()
