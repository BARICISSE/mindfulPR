"""JavaScript/TypeScript parser using tree-sitter for function-level cognitive load metrics."""
from __future__ import annotations

from .parser import FunctionMetrics

try:
    import tree_sitter as ts
    import tree_sitter_javascript as tsjs

    _JS_LANGUAGE = ts.Language(tsjs.language())
    _JS_AVAILABLE = True
except (ImportError, Exception):
    _JS_AVAILABLE = False


FUNCTION_NODE_TYPES = {
    "function_declaration",
    "method_definition",
    "arrow_function",
    "function",   # function expression
}

CONTROL_FLOW_TYPES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "switch_statement",
    "try_statement",
    "with_statement",
}

BRANCH_TYPES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "catch_clause",
    "ternary_expression",
}


def is_js_available() -> bool:
    return _JS_AVAILABLE


def parse_js_functions(source_code: str, file_path: str) -> list[FunctionMetrics]:
    """Parse JavaScript source and return function-level metrics."""
    if not _JS_AVAILABLE:
        return []

    parser = ts.Parser(_JS_LANGUAGE)
    tree = parser.parse(source_code.encode("utf-8"))
    functions: list[FunctionMetrics] = []
    _collect_functions(tree.root_node, file_path, functions, scope=[])
    return functions


def _collect_functions(
    node: ts.Node,
    file_path: str,
    results: list[FunctionMetrics],
    scope: list[str],
) -> None:
    """Walk tree-sitter AST and collect function nodes with metrics."""
    if node.type in FUNCTION_NODE_TYPES:
        name = _function_name(node, scope)
        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        loc = max(1, end_line - start_line + 1)

        body = _find_child_by_type(node, "statement_block")
        if body is None:
            # Arrow function with expression body
            body = node

        variable_count = _count_variables(node)
        max_nesting = _max_nesting_depth(body)
        complexity = _cyclomatic_complexity(body)

        results.append(
            FunctionMetrics(
                file_path=file_path,
                qualified_name=name,
                start_line=start_line,
                end_line=end_line,
                loc=loc,
                variable_count=variable_count,
                max_nesting_depth=max_nesting,
                cyclomatic_complexity=complexity,
            )
        )

        # Descend into body for nested functions only, not the function node itself
        new_scope = scope + [name.split(".")[-1]]
        if body is not node:
            _collect_functions(body, file_path, results, new_scope)
        return

    # Handle class declarations for scoping
    if node.type == "class_declaration":
        class_name = ""
        for child in node.children:
            if child.type == "identifier":
                class_name = child.text.decode("utf-8")
                break
        new_scope = scope + [class_name] if class_name else scope
        for child in node.children:
            _collect_functions(child, file_path, results, new_scope)
        return

    for child in node.children:
        _collect_functions(child, file_path, results, scope)


def _function_name(node: ts.Node, scope: list[str]) -> str:
    """Extract function name from node."""
    name = "<anonymous>"

    # function_declaration / function: look for identifier child
    for child in node.children:
        if child.type == "identifier":
            name = child.text.decode("utf-8")
            break
        if child.type == "property_identifier":
            name = child.text.decode("utf-8")
            break

    # method_definition: first property_identifier child
    if node.type == "method_definition":
        for child in node.children:
            if child.type == "property_identifier":
                name = child.text.decode("utf-8")
                break

    # Arrow function assigned to variable: check parent
    if name == "<anonymous>" and node.type == "arrow_function":
        parent = node.parent
        if parent and parent.type == "variable_declarator":
            for child in parent.children:
                if child.type == "identifier":
                    name = child.text.decode("utf-8")
                    break

    if scope:
        return ".".join(scope + [name])
    return name


def _find_child_by_type(node: ts.Node, type_name: str) -> ts.Node | None:
    for child in node.children:
        if child.type == type_name:
            return child
    return None


def _count_variables(func_node: ts.Node) -> int:
    """Count unique variable/parameter names in a function."""
    names: set[str] = set()

    # Collect parameters
    params = _find_child_by_type(func_node, "formal_parameters")
    if params:
        _collect_param_names(params, names)

    # Collect variable declarations and assignments in body
    body = _find_child_by_type(func_node, "statement_block") or func_node
    _collect_variable_names(body, names)

    return len(names)


def _collect_param_names(node: ts.Node, names: set[str]) -> None:
    """Recursively collect parameter names including destructured ones."""
    for child in node.children:
        if child.type == "identifier":
            names.add(child.text.decode("utf-8"))
        elif child.type in ("object_pattern", "array_pattern", "assignment_pattern"):
            _collect_param_names(child, names)
        else:
            _collect_param_names(child, names)


def _collect_variable_names(node: ts.Node, names: set[str]) -> None:
    """Collect variable names from declarations and assignments."""
    if node.type in ("variable_declarator", "assignment_expression"):
        for child in node.children:
            if child.type == "identifier" and child == node.children[0]:
                names.add(child.text.decode("utf-8"))
            elif child.type in ("object_pattern", "array_pattern"):
                _collect_param_names(child, names)

    # Don't descend into nested function bodies
    if node.type in FUNCTION_NODE_TYPES:
        return

    for child in node.children:
        _collect_variable_names(child, names)


def _max_nesting_depth(node: ts.Node, current_depth: int = 0) -> int:
    """Calculate maximum nesting depth of control flow structures."""
    max_depth = current_depth
    for child in node.children:
        child_depth = current_depth + 1 if child.type in CONTROL_FLOW_TYPES else current_depth
        max_depth = max(max_depth, _max_nesting_depth(child, child_depth))
    return max_depth


def _cyclomatic_complexity(node: ts.Node) -> int:
    """Calculate cyclomatic complexity."""
    complexity = 1
    _walk_complexity(node, complexity_ref=[complexity])
    return _walk_complexity.result if hasattr(_walk_complexity, "result") else complexity


def _cyclomatic_complexity(node: ts.Node) -> int:
    """Calculate cyclomatic complexity by walking the tree."""
    complexity = [1]

    def _walk(n: ts.Node) -> None:
        if n.type in BRANCH_TYPES:
            complexity[0] += 1
        elif n.type == "switch_case":
            complexity[0] += 1
        elif n.type == "binary_expression":
            op = None
            for child in n.children:
                if child.type in ("&&", "||", "??"):
                    complexity[0] += 1
        # Don't descend into nested functions
        if n.type in FUNCTION_NODE_TYPES:
            return
        for child in n.children:
            _walk(child)

    _walk(node)
    return complexity[0]
