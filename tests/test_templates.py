"""Prompt values were generated with expander() in web/data/templates.js."""

import importlib.util
import json
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("studio_templates", Path(__file__).parents[1] / "templates.py")
templates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(templates)
expand = templates.expand_prompts


class TemplateTest(unittest.TestCase):
    def test_studio_fixed_seed_and_shared_picks(self):
        lists = json.dumps({"pets": "cat\ndog\nfox", "weather": "sunny\nrainy", "season": "summer\nwinter"})
        for seed, expected in [
            (0, ("red, cat, dog, summer", "fox")),
            (100, ("red, cat, fox, rainy", "dog")),
            (4294967298, ("blue, cat, dog, winter", "fox")),
            (9007199254740991, ("red, fox, cat, rainy", "dog")),
        ]:
            with self.subTest(seed=seed):
                self.assertEqual(expand("{red|blue}, {pets}, {pets}, {{season|weather}}", "{pets}",
                                        lists, seed, 0), expected)

    def test_sections_comments_order_and_implicit_list(self):
        lists = "sky\n[Color  name]\n# comment\n\nred\nblue\n[動物]\nきつね"
        self.assertEqual(expand("{list} {>color NAME} {動物}", "{ > Color name }",
                                lists, 82, 3), ("sky blue きつね", "blue"))

    def test_unknown_names_and_recursion(self):
        lists = "[first]\n{second}\n[second]\n{first}"
        self.assertEqual(expand("{missing} {a|a}", "{first}", lists, 0, 0), ("{missing} a", "{first}"))

    def test_lists_are_text(self):
        with self.assertRaisesRegex(ValueError, "Studio lists"):
            expand("x", "", '{"bad": 9}', 5, 0)


if __name__ == "__main__":
    unittest.main()
