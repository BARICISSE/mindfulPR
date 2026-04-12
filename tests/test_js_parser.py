import unittest

from src.js_parser import is_js_available, parse_js_functions
from src.metrics import score_function


SIMPLE_FUNCTION = """
function greet(name) {
    return "Hello, " + name;
}
"""

COMPLEX_FUNCTION = """
function processOrder(order, cart, discounts, taxRules, config) {
    let total = 0;
    let applied = [];
    let errors = [];

    for (const item of cart.items) {
        let price = item.price;
        if (item.inStock) {
            for (const discount of discounts) {
                if (discount.appliesTo(item)) {
                    if (discount.type === "percent") {
                        if (discount.value > 50) {
                            errors.push("large discount");
                        }
                        price = price * (1 - discount.value / 100);
                    } else {
                        price = price - discount.value;
                    }
                    applied.push(discount.code);
                }
            }
            total += price * item.quantity;
        } else {
            errors.push("out of stock: " + item.name);
        }
    }
    return { total, applied, errors };
}
"""

ARROW_FUNCTION = """
const add = (a, b) => {
    return a + b;
};
"""

CLASS_METHOD = """
class UserService {
    validateUser(user, role, permissions) {
        const errors = [];
        if (!user.name) {
            errors.push("missing name");
        }
        if (role !== "admin" && role !== "user") {
            errors.push("invalid role");
        }
        for (const perm of permissions) {
            if (perm.expired) {
                errors.push("expired: " + perm.name);
            }
        }
        return errors;
    }
}
"""


@unittest.skipUnless(is_js_available(), "tree-sitter-javascript not installed")
class JSParserTests(unittest.TestCase):
    def test_simple_function(self):
        fns = parse_js_functions(SIMPLE_FUNCTION, "greet.js")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "greet")
        score = score_function(fns[0])
        self.assertEqual(score.band, "LOW")

    def test_complex_function_high_load(self):
        fns = parse_js_functions(COMPLEX_FUNCTION, "order.js")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "processOrder")
        self.assertGreaterEqual(fns[0].max_nesting_depth, 4)
        self.assertGreaterEqual(fns[0].variable_count, 5)
        score = score_function(fns[0])
        self.assertIn(score.band, ("MEDIUM", "HIGH"))

    def test_arrow_function(self):
        fns = parse_js_functions(ARROW_FUNCTION, "utils.js")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "add")

    def test_class_method(self):
        fns = parse_js_functions(CLASS_METHOD, "service.js")
        self.assertEqual(len(fns), 1)
        self.assertEqual(fns[0].qualified_name, "UserService.validateUser")
        self.assertGreaterEqual(fns[0].max_nesting_depth, 2)

    def test_empty_source(self):
        fns = parse_js_functions("", "empty.js")
        self.assertEqual(len(fns), 0)

    def test_no_functions(self):
        fns = parse_js_functions("const x = 42;", "const.js")
        self.assertEqual(len(fns), 0)


if __name__ == "__main__":
    unittest.main()
