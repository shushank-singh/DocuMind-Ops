import unittest

from app.response_modes import choose_mode, use_calculator


class ModeTests(unittest.TestCase):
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
