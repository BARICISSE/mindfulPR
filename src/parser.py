from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Iterable


CONTROL_FLOW_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)


@dataclass(frozen=True)
class FunctionMetrics:
    file_path: str
    qualified_name: str
    start_line: int
    end_line: int
    loc: int
    variable_count: int
    max_nesting_depth: int
    cyclomatic_complexity: int


def parse_python_functions(source_code: str, file_path: str) -> list[FunctionMetrics]:
    """Parse Python source and return function-level metrics inputs."""
    tree = ast.parse(source_code)
    collector = _FunctionCollector(file_path=file_path)
    collector.visit(tree)
    return collector.functions


class _FunctionCollector(ast.NodeVisitor):
    def __init__(self, file_path: str) -> None:
        self.file_path = file_path
        self.scope_stack: list[str] = []
        self.functions: list[FunctionMetrics] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.scope_stack.append(node.name)
        self.generic_visit(node)
        self.scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._collect_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._collect_function(node)

    def _collect_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        function_scope = self.scope_stack + [node.name]
        qualified_name = ".".join(function_scope)

        start_line = node.lineno
        end_line = getattr(node, "end_lineno", node.lineno)
        loc = max(1, end_line - start_line + 1)

        variable_count = _count_variables(node)
        max_nesting_depth = _max_nesting_depth(node)
        cyclomatic_complexity = _cyclomatic_complexity(node)

        self.functions.append(
            FunctionMetrics(
                file_path=self.file_path,
                qualified_name=qualified_name,
                start_line=start_line,
                end_line=end_line,
                loc=loc,
                variable_count=variable_count,
                max_nesting_depth=max_nesting_depth,
                cyclomatic_complexity=cyclomatic_complexity,
            )
        )

        self.scope_stack.append(node.name)
        self.generic_visit(node)
        self.scope_stack.pop()


class _VariableCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.names: set[str] = set()

    def visit_arg(self, node: ast.arg) -> None:
        self.names.add(node.arg)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Store):
            self.names.add(node.id)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if isinstance(node.name, str):
            self.names.add(node.name)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        for target_name in _iter_target_names(node.target):
            self.names.add(target_name)
        self.generic_visit(node)


def _count_variables(function_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    collector = _VariableCollector()
    collector.visit(function_node)
    return len(collector.names)


def _iter_target_names(target: ast.AST) -> Iterable[str]:
    if isinstance(target, ast.Name):
        yield target.id
        return

    if isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from _iter_target_names(element)


def _max_nesting_depth(node: ast.AST, current_depth: int = 0) -> int:
    max_depth = current_depth
    for child in ast.iter_child_nodes(node):
        child_depth = current_depth + 1 if isinstance(child, CONTROL_FLOW_NODES) else current_depth
        max_depth = max(max_depth, _max_nesting_depth(child, child_depth))
    return max_depth


def _cyclomatic_complexity(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
        elif isinstance(child, ast.Match):
            complexity += max(0, len(child.cases) - 1)
        elif isinstance(child, ast.comprehension):
            complexity += len(child.ifs)
    return complexity
