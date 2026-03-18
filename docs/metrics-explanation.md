# MindfulPR Metrics and Cognitive Science Mapping

MindfulPR estimates review burden using four code-structure signals.

## 1) Variables in Scope

- Proxy for working memory load while reading a function.
- Baseline threshold: more than 7 active variables is likely high load.
- Source concept: working memory limits.

## 2) Nesting Depth

- Proxy for context-stack burden while tracking control flow.
- Deeper nesting increases the amount of state a reviewer must maintain.
- Source concept: cognitive load and attention management.

## 3) Cyclomatic Complexity

- Proxy for decision-path tracking burden.
- More branches increase mental simulation paths during review.
- Source concept: extraneous cognitive load.

## 4) Function Length

- Proxy for chunking pressure and sustained attention demand.
- Long functions are harder to parse into meaningful conceptual units.
- Source concept: chunking and comprehension constraints.

## Risk Bands

- LOW: 0-33
- MEDIUM: 34-66
- HIGH: 67-100

Scores are intentionally interpretable. Metric-level contributions are exposed so reviewers and authors can see why a function was flagged.
