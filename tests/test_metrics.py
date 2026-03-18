import unittest

from src.metrics import score_function
from src.parser import FunctionMetrics


class MetricsTests(unittest.TestCase):
    def test_low_risk_scoring(self) -> None:
        metrics = FunctionMetrics(
            file_path="file.py",
            qualified_name="safe",
            start_line=1,
            end_line=10,
            loc=10,
            variable_count=3,
            max_nesting_depth=1,
            cyclomatic_complexity=3,
        )

        score = score_function(metrics)
        self.assertEqual("LOW", score.band)
        self.assertLessEqual(score.score, 33)

    def test_high_risk_scoring(self) -> None:
        metrics = FunctionMetrics(
            file_path="file.py",
            qualified_name="risky",
            start_line=1,
            end_line=100,
            loc=100,
            variable_count=12,
            max_nesting_depth=6,
            cyclomatic_complexity=18,
        )

        score = score_function(metrics)
        self.assertEqual("HIGH", score.band)
        self.assertGreaterEqual(score.score, 67)


if __name__ == "__main__":
    unittest.main()
