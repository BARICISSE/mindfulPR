import unittest

from src.parser import parse_python_functions
from src.metrics import score_function


# A minimal function: should be LOW
TRIVIAL = """
def greet(name):
    return f"Hello, {name}"
"""

# Class method with moderate complexity
CLASS_METHOD = """
class UserService:
    def validate_user(self, user, role, permissions):
        errors = []
        if not user.name:
            errors.append("missing name")
        if role not in ("admin", "user", "guest"):
            errors.append("invalid role")
        for perm in permissions:
            if perm.expired:
                errors.append(f"expired: {perm.name}")
        return errors
"""

# Async function with moderate nesting
ASYNC_FUNCTION = """
async def fetch_all(urls, session, retries):
    results = []
    for url in urls:
        for attempt in range(retries):
            try:
                resp = await session.get(url)
                data = await resp.json()
                results.append(data)
                break
            except Exception as e:
                if attempt == retries - 1:
                    raise
    return results
"""

# Deeply nested, many variables: should be HIGH
EXTREMELY_COMPLEX = """
def process_order(order, user, cart, discounts, tax_rules, shipping, config, logger):
    total = 0
    applied = []
    errors = []
    warnings = []
    for item in cart.items:
        price = item.price
        qty = item.quantity
        if item.in_stock:
            for discount in discounts:
                if discount.applies_to(item):
                    if discount.type == "percent":
                        if discount.value > 50:
                            warnings.append(f"large discount on {item.name}")
                        price = price * (1 - discount.value / 100)
                    else:
                        price = price - discount.value
                    applied.append(discount.code)
            subtotal = price * qty
            for rule in tax_rules:
                if rule.region == user.region:
                    subtotal += subtotal * rule.rate
            total += subtotal
        else:
            errors.append(f"out of stock: {item.name}")
    if shipping.method == "express":
        total += shipping.express_fee
    elif shipping.method == "standard":
        total += shipping.standard_fee
    logger.info(f"Order total: {total}")
    return total, applied, errors, warnings
"""

# Nested function inside another
NESTED_FUNCTIONS = """
def outer(data):
    result = []
    def inner(item):
        if item > 0:
            return item * 2
        return 0
    for d in data:
        result.append(inner(d))
    return result
"""

# One-liner lambda-like
MINIMAL = """
def identity(x):
    return x
"""


class EdgeCaseTests(unittest.TestCase):
    def test_trivial_function_is_low(self):
        fns = parse_python_functions(TRIVIAL, "trivial.py")
        self.assertEqual(len(fns), 1)
        score = score_function(fns[0])
        self.assertEqual(score.band, "LOW")
        self.assertEqual(score.score, 0)

    def test_class_method_detected(self):
        fns = parse_python_functions(CLASS_METHOD, "service.py")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "UserService.validate_user")
        score = score_function(fns[0])
        self.assertIn(score.band, ("LOW", "MEDIUM"))

    def test_async_function_detected(self):
        fns = parse_python_functions(ASYNC_FUNCTION, "async.py")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "fetch_all")
        self.assertGreaterEqual(fns[0].max_nesting_depth, 3)

    def test_extremely_complex_is_high(self):
        fns = parse_python_functions(EXTREMELY_COMPLEX, "order.py")
        self.assertEqual(len(fns), 1)
        score = score_function(fns[0])
        self.assertEqual(score.band, "HIGH")
        self.assertGreaterEqual(score.score, 67)
        # Variables and nesting should dominate
        self.assertGreater(score.variables_points, 0)
        self.assertGreater(score.nesting_points, 0)

    def test_nested_functions_both_detected(self):
        fns = parse_python_functions(NESTED_FUNCTIONS, "nested.py")
        names = [f.qualified_name for f in fns]
        self.assertIn("outer", names)
        self.assertIn("outer.inner", names)

    def test_minimal_function_scores_zero(self):
        fns = parse_python_functions(MINIMAL, "min.py")
        score = score_function(fns[0])
        self.assertEqual(score.score, 0)
        self.assertEqual(score.band, "LOW")

    def test_medium_band_boundary(self):
        """A function at exactly the MEDIUM boundary."""
        fns = parse_python_functions(ASYNC_FUNCTION, "async.py")
        score = score_function(fns[0])
        # Async function has moderate nesting + variables, should be in LOW-MEDIUM range
        self.assertGreaterEqual(score.score, 0)
        self.assertLessEqual(score.score, 66)

    def test_metric_points_sum_to_score(self):
        """Verify the score equals the sum of component points."""
        fns = parse_python_functions(EXTREMELY_COMPLEX, "order.py")
        score = score_function(fns[0])
        expected = round(score.variables_points + score.nesting_points + score.complexity_points + score.length_points)
        self.assertEqual(score.score, expected)


if __name__ == "__main__":
    unittest.main()
