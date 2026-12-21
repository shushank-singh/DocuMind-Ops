import json
import unittest
from unittest.mock import patch

from app.agent_service import run_agent


def completion(*calls):
    return {"reply": "Done", "input_tokens": 1, "output_tokens": 2, "tool_calls": [
        {"id": str(i), "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        for i, (name, args) in enumerate(calls)
    ]}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.model = self.enterContext(patch("app.agent_service.llm_service.generate_reply"))

    def ask(self):
        return run_agent("Calculate several totals", None, chat=None, history=[])

    def test_batch_budget(self):
        actions = [("calculate", {"expression": f"{i}+1"}) for i in range(4)]
        self.model.side_effect = [completion(*actions), completion(("calculate", {"expression": "7+1"}))]
        result = self.ask()
        self.assertIn("limit reached", result["reply"])
        self.assertEqual(len(result["tools"]), 4)
        self.assertEqual(self.model.call_args.kwargs["tools"], [])
        observations = [m for m in self.model.call_args.kwargs["history"] if m["role"] == "tool"]
        self.assertEqual([m["content"] for m in observations], ["1", "2", "3", "4"])

    def test_repeated_action(self):
        self.model.return_value = completion(("calculate", {"expression": "1+1"}))
        self.assertIn("repeated", self.ask()["reply"])
        self.assertEqual(self.model.call_count, 2)

    @patch("app.agent_service.run_tool")
    def test_invalid_batch_never_runs(self, tool):
        for action in [("create_ticket", {}), ("search_docs", {"query": "x", "chat_id": 5}),
                       ("calculate", {"expression": ["1+1"]}), ("list_documents", {"session": "other"})]:
            self.model.return_value = completion(("query_chat_stats", {}), action)
            self.assertIn("validate", self.ask()["reply"])
        tool.assert_not_called()

    def test_interrupted_after_tool(self):
        self.model.side_effect = [completion(("calculate", {"expression": "1/0"})),
                                  RuntimeError("Cloud API 429: private details")]
        result = self.ask()
        self.assertIn("Calculation error", self.model.call_args.kwargs["history"][-1]["content"])
        self.assertIn("rate limit", result["reply"])
        self.assertNotIn("private", result["reply"])
        self.assertEqual(result["output_tokens"], 2)
