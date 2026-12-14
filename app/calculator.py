"""Exact, bounded arithmetic shared by chat and agent tools."""

import ast
import operator
import re
from decimal import Decimal, localcontext
from fractions import Fraction


_OPERATIONS = {
    ast.Add: ("+", operator.add), ast.Sub: ("-", operator.sub),
    ast.Mult: ("×", operator.mul), ast.Div: ("÷", operator.truediv),
    ast.Pow: ("^", operator.pow),
}


def format_number(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    # Keep recurring or very long decimals as exact fractions.
    if 10**16 % value.denominator:
        return str(value)
    with localcontext() as ctx:
        ctx.prec = len(str(abs(value.numerator))) + 18
        return format(Decimal(value.numerator) / value.denominator, "f")


def calculate(expression: str) -> tuple[str, list[str]]:
    """Parse arithmetic only. Never execute supplied code or approximate decimals."""
    if len(expression) > 256:
        raise ValueError("Expression exceeds 256 characters.")
    source = expression.strip().replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    if not re.fullmatch(r"[0-9.+*/() \t-]+", source):
        raise ValueError("Use only numbers, parentheses and arithmetic operators.")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Check the parentheses and operators.") from exc
    if sum(1 for _ in ast.walk(tree)) > 100:
        raise ValueError("Too many operations in one expression.")
    steps = []

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Fraction(ast.get_source_segment(source, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if not isinstance(node, ast.BinOp) or type(node.op) not in _OPERATIONS:
            raise ValueError("Unsupported arithmetic operation.")
        left, right = visit(node.left), visit(node.right)
        symbol, operation = _OPERATIONS[type(node.op)]
        if symbol == "^" and (right.denominator != 1 or abs(right) > 64):
            raise ValueError("Use a whole-number exponent from -64 to 64.")
        if (symbol == "÷" and not right) or (symbol == "^" and not left and right < 0):
            raise ValueError("Division by zero is undefined.")
        result = operation(left, right)
        if max(result.numerator.bit_length(), result.denominator.bit_length()) > 1024:
            raise ValueError("Result exceeds the calculation limit.")
        def operand(value):
            text = format_number(value)
            return f"({text})" if value < 0 or "/" in text else text
        steps.append(f"{operand(left)} {symbol} {operand(right)} = {format_number(result)}")
        return result

    return format_number(visit(tree.body)), steps


def direct_expression(question: str) -> str | None:
    text = question.lower().strip().rstrip("?. ")
    text = re.sub(r"^(?:what is|calculate|evaluate|solve|compute)\s*:?\s*", "", text)
    text = re.sub(r"[.,?; ]+(?:show (?:your |the |all )?steps|step by step|"
                  r"(?:answer (?:with )?)?(?:only (?:the )?number|number only|answer only))$", "", text)
    text = text.replace(" times ", "*").replace(" divided by ", "/").replace(" plus ", "+").replace(" minus ", "-")
    percent = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%\s+of\s+(\d+(?:\.\d+)?)", text)
    if percent:
        return f"{percent[1]}/100*{percent[2]}"
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return None
    if re.fullmatch(r"[0-9.+*/()×÷−^ \t-]+", text) and re.search(r"\d", text) and re.search(r"[+*/×÷−^-]", text):
        return text
    return None


def math_reply(expression: str, question: str, unit: str = "") -> str:
    value, steps = calculate(expression)
    if re.search(r"\b(?:only (?:the )?(?:final )?(?:answer|number|result)|(?:answer|number|result) only|just the (?:number|answer))\b", question, re.I):
        return value
    answer = f"{value} {unit}".strip()
    if steps and re.search(r"\b(?:steps?|explain|working|show your work)\b", question, re.I):
        work = "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))
        return f"{work}\n\n**Answer:** {answer}"
    return answer


def is_word_problem(question: str) -> bool:
    if len(question) > 1500 or not re.search(r"\d", question):
        return False
    return bool(re.search(
        r"\b(how many|how much|total cost|remaining|percent of|average of|sum of|"
        r"calculate|discount|number of .{1,35} (?:left|now)|what is the total)\b", question, re.I
    ))
