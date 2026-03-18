import unittest

from src.parser import parse_python_functions


SAMPLE_CODE = """
def small(x):
    return x + 1


def complex_fn(a, b, c, d, e, f, g, h):
    total = 0
    if a > 0:
        for item in [b, c, d]:
            if item > 1:
                total += item
    return total
"""


class ParserTests(unittest.TestCase):
    def test_collects_functions(self) -> None:
        functions = parse_python_functions(SAMPLE_CODE, "example.py")

        self.assertEqual(2, len(functions))
        self.assertEqual("small", functions[0].qualified_name)
        self.assertEqual("complex_fn", functions[1].qualified_name)

    def test_extracts_metrics(self) -> None:
        functions = parse_python_functions(SAMPLE_CODE, "example.py")
        complex_fn = functions[1]

        self.assertGreaterEqual(complex_fn.variable_count, 8)
        self.assertGreaterEqual(complex_fn.max_nesting_depth, 3)
        self.assertGreaterEqual(complex_fn.cyclomatic_complexity, 4)


if __name__ == "__main__":
    unittest.main()
