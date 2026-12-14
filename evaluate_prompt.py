"""Run with python evaluate_prompt.py (offline) or --cloud (uses configured API)."""

import argparse
import os
import re

from app.llm_service import LLMService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", action="store_true")
    args = parser.parse_args()
    if args.cloud:
        if not (os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY")):
            parser.error("Cloud evaluation requires an API key")
    else:
        os.environ["HF_HUB_OFFLINE"] = "1"
        for key in ("GROQ_API_KEY", "OPENAI_API_KEY"):
            os.environ.pop(key, None)

    service = LLMService()
    cases = [
        ("Is Python a programming language? Answer yes or no only.",
         lambda text: text.lower().rstrip(".!") == "yes"),
        ("What is 6 times 7? Answer with only the number.", lambda text: text == "42"),
        ("Explain recursion to a beginner in under 80 words with one example.",
         lambda text: 0 < len(text.split()) < 80 and "recurs" in text.lower()),
    ]
    failures = 0
    for question, check in cases:
        reply = service.generate_reply(
            [{"role": "user", "content": question}], temperature=0, max_new_tokens=180
        )["reply"].strip()
        passed = check(reply) and not re.search(r"(?i)quiz|follow.up|[?]", reply)
        print("PASS" if passed else "FAIL", question, reply, sep="\n")
        failures += not passed
    print("Review the explanation manually for accuracy and example quality.")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
