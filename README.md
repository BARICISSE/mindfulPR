# MindfulPR

MindfulPR is a GitHub Action that estimates pull request cognitive load and posts a review-ready summary comment.

## Why This Exists

MindfulPR maps pull request structure to cognitive science concepts:

- Working memory limits: too many active variables increase review burden.
- Cognitive load theory: deep nesting and high branch count add extraneous load.
- Metacognition: feedback helps authors understand how code may feel to first-time readers.

## Current MVP Scope

- Python file analysis in pull requests.
- Function-level metrics:
  - Variables in scope
  - Nesting depth
  - Cyclomatic complexity
  - Function length (LOC)
- Pull request summary comment with per-function risk flags.

## Repository Structure

```text
mindfulpr/
├── action.yml
├── requirements.txt
├── src/
│   ├── action.py
│   ├── github_client.py
│   ├── metrics.py
│   ├── parser.py
│   └── suggestions.py
├── tests/
└── docs/
```

## Usage

Add the workflow below in `.github/workflows/mindfulpr.yml`:

```yaml
name: MindfulPR

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write
  issues: write

jobs:
  mindfulpr:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run MindfulPR
        uses: ./
        with:
          github-token: ${{ secrets.GITHUB_TOKEN }}
```

## Local Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -p "test_*.py"
```

## Testing

### 1. Unit Tests

Run the parser and scoring tests locally:

```bash
python -m unittest discover -s tests -p "test_*.py"
```

### 2. End-to-End Test on GitHub

MindfulPR runs only on `pull_request` events and currently analyzes only Python files.

To test the full GitHub Action:

1. Create a new branch from `main`.
2. Modify or add a Python file with an intentionally complex function.
3. Push the branch to the same repository.
4. Open a pull request into `main`.
5. Go to the Actions tab and confirm the `MindfulPR` workflow ran successfully.
6. Check the PR conversation tab for a comment titled `MindfulPR Cognitive Load Summary`.

Example test function:

```python
def hard_to_review(a, b, c, d, e, f, g, h):
    total = 0
    if a > 0:
        for item in [b, c, d, e]:
            if item > 2:
                if f > 3:
                    total += item
    return total
```

Expected result:

- The workflow posts or updates one PR summary comment.
- The function above should score higher than a simple one-line function.
- The comment should list the function in the `Highest Load Functions` table.

### 3. Local Dry Run Against a Real PR

The action entry point requires these environment variables:

- `GITHUB_TOKEN`
- `GITHUB_REPOSITORY`
- `GITHUB_EVENT_PATH`

Create a minimal event file such as:

```json
{
  "number": 1,
  "pull_request": {
    "number": 1,
    "head": {
      "sha": "YOUR_PR_HEAD_SHA"
    }
  }
}
```

Then run:

```bash
export GITHUB_TOKEN=YOUR_GITHUB_TOKEN
export GITHUB_REPOSITORY=BARICISSE/mindfulPR
export GITHUB_EVENT_PATH=$PWD/test-event.json
python -m src.action
```

This will call the GitHub API, analyze the PR files at the given head SHA, and post or update the summary comment.

### 4. Common Failure Cases

- No comment posted: make sure the PR includes changed `.py` files.
- `403` from GitHub API: verify Actions permissions allow comment writes.
- `RuntimeError` for missing env vars: confirm `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, and `GITHUB_EVENT_PATH` are set.
- Empty analysis: confirm the PR head SHA in the event file matches the open PR.

## Notes

- The LLM refactoring path is scaffolded in `src/suggestions.py` and can be activated in Phase 2.
- `docs/metrics-explanation.md` contains the cognitive science rationale used in comments.
