import unittest

from app.response_modes import choose_mode, generation_options, use_calculator


class ModeTests(unittest.TestCase):
    def test_adaptive_generation(self):
        for mode, heat, budget in [
            ("math", 0, 1024), ("coding", .2, 4096), ("creative", .8, 4096),
            ("learning", .3, 2048), ("general", .6, 2048), ("rag", .1, 2048),
        ]:
            options = generation_options(mode, "Hello")
            self.assertEqual((options["temperature"], options["max_new_tokens"]), (heat, budget))
        short = {"answer_length": "short"}
        self.assertEqual(generation_options("general", "Hello", profile=short)["max_new_tokens"], 512)
        self.assertEqual(generation_options("learning", "Explain in detail", profile=short)["max_new_tokens"], 4096)
        self.assertEqual(generation_options("creative", "Briefly", 0, .7, 800),
                         dict(temperature=0, top_p=.7, max_new_tokens=800))

    def test_auto(self):
        for question, expected in [
            ("Hello", "general"), ("Teach me about stars", "learning"),
            ("Debug this Python function", "coding"), ("15% of 200", "math"),
            ("Write a poem about Python", "creative"), ("Research electric cars", "research"),
            ("Mock coding interview", "interview"), ("What is the total cost of 3 pens?", "math"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(choose_mode(question), expected)

    def test_follow_up_and_override(self):
        self.assertEqual(choose_mode("Next", previous="interview"), "interview")
        self.assertEqual(choose_mode("End the interview", previous="interview"), "general")
        self.assertEqual(choose_mode("Explain Python", "learning"), "learning")
        self.assertFalse(use_calculator("Write Python to calculate 15% of 200", "coding"))
