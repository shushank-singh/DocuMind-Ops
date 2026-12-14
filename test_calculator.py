import unittest
from unittest.mock import patch

from app.agent_service import run_agent, run_tool
from app.calculator import calculate, direct_expression
from app.llm_service import LLMService


def response(reply):
    return {"reply": reply, "input_tokens": 1, "output_tokens": 2}


class CalculatorTests(unittest.TestCase):
    def setUp(self):
        self.service = LLMService()
        self.model = self.enterContext(patch.object(self.service, "_generate"))

    def ask(self, question):
        return self.service.generate_reply([{"role": "user", "content": question}])

    def test_exact_arithmetic(self):
        for expression, expected in [
            ("0.1 + 0.2", "0.3"), ("1/3 + 1/6", "0.5"), ("1/3", "1/3"),
            ("-2^2", "-4"), ("2^-3", "0.125"), ("6 ÷ (2 × 3)", "1"),
            ("What is 15% of 200?", "30"), ("What is 6 times 7? Answer with only the number.", "42"),
        ]:
            with self.subTest(expression=expression):
                self.assertEqual(self.ask(expression)["reply"], expected)
        self.model.assert_not_called()

    def test_steps(self):
        reply = self.ask("Calculate 7 * (8 + 4) step by step")["reply"]
        self.assertLess(reply.index("8 + 4 = 12"), reply.index("7 × 12 = 84"))

    def test_invalid_and_expensive(self):
        for expr in ("1/0", "2^999", "2^2^20", "2^0.5", "9"*257, "1+"*70+"1",
                     "(2+3", "1//2", "int(3)", "0^-2", "2**(64**64)"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                calculate(expr)
        self.assertIn("undefined", self.ask("3 / 0")["reply"])

    def test_word_problem(self):
        self.model.return_value = response('{"expression":"24-24/4+2","unit":"books"}')
        result = self.ask("A library has 24 books. It lends out a quarter and gets two back. "
                          "Answer with only the number of books now present.")
        self.assertEqual(result["reply"], "20")
        self.assertTrue(self.model.call_args.kwargs["math_plan"])

    def test_bad_plan_falls_back(self):
        self.model.side_effect = [response('{"expression":"unknown(42)"}'), response("Need more details")]
        result = self.ask("How many items for 42 dollars?")
        self.assertEqual(result["reply"], "Need more details")
        self.assertEqual(result["output_tokens"], 4)

    def test_normal_and_document_questions(self):
        self.model.return_value = response("normal")
        for text in ["Explain a derivative", "Use this context to answer:\nHow many of 7?", "5!"]:
            self.assertEqual(self.ask(text)["reply"], "normal")
        self.assertEqual(self.model.call_count, 3)

    def test_agent_calculator(self):
        self.assertEqual(run_tool("calculate", "3*4", None, None), "12")
        with patch("app.agent_service.llm_service", self.service):
            self.model.return_value = response('{"tool":"calculate","arg":"7*9"}')
            result = run_agent("Multiply seven by nine", db=None, chat=None, history=[])
            self.assertEqual(result["reply"], "63")
            self.model.assert_called_once()
