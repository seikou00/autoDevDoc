"""Source-only Java and JavaScript measurements on a shared syntax tree."""

from review_parsers import parser_for
from structure import COMMENTS, FUNCTIONS, TRYS, child, enters_control, field, line, method_record, text

LIMITS = {"effective_lines": 40, "max_parameters": 5, "if_depth": 2, "loop_depth": 2,
          "boolean_operators": 3, "cyclomatic": 10, "lambda_lines": 15}
LOOPS = {"for_statement", "for_in_statement", "enhanced_for_statement", "while_statement", "do_statement"}
DECISIONS = LOOPS | {"if_statement", "catch_clause", "ternary_expression", "conditional_expression", "switch_case"}
LAMBDAS = {"lambda_expression", "arrow_function"}


def scripts(root, errors):
    """Keep the original SFC line and byte coordinates, including inline script blocks."""
    for node in root.named_children:
        if node.type != "script_element":
            continue
        tag = child(node, {"start_tag"})
        if not tag:
            errors.add(line(node))
            continue
        attrs = {text(child(a, {"attribute_name"})): text(a).partition("=")[2].strip(" '\"").lower()
                 for a in tag.named_children if a.type == "attribute"}
        if "src" in attrs or attrs.get("lang", "js") not in ("js", "javascript", "jsx"):
            errors.add(line(node))
            continue
        body = child(node, {"raw_text"})
        if body:
            row, column = body.start_point
            yield parser_for("javascript").parse(b"\n" * row + b" " * column + body.text).root_node


def is_logic(node):
    if node.type != "binary_expression":
        return False
    op = field(node, "operator")
    return op is not None and op.type in ("&&", "||")


def java_hint(node):
    """Cover PMD's two source-only blind spots without inferring expression types."""
    if node.type == "method_invocation" and text(field(node, "name")) == "printStackTrace":
        args = field(node, "arguments")
        if args and any(a.type not in COMMENTS for a in args.named_children):
            return "stack_trace_overload"
    if node.type == "binary_expression" and text(field(node, "operator")) in ("==", "!="):
        operands = {c.type for c in node.named_children}
        if {"method_invocation", "string_literal"} <= operands:
            return "string_result_comparison"
    return None


def metric_row(node):
    """Measure only this callable's body. Other callables have independent rows."""
    body = field(node, "body") or child(node, {"constructor_body"})
    row = method_record(node)
    if body is None:
        # Interfaces and abstract methods still own their signature and contract.
        return row
    row.update(effective_lines=0, if_depth=0, loop_depth=0, boolean_operators=0, cyclomatic=1)
    code_lines = set()
    stack = [(body, (), (), 0, 0, None)]
    while stack:
        n, controls, tries, if_depth, loop_depth, expression = stack.pop()
        kind = n.type
        if kind in COMMENTS or kind in FUNCTIONS or kind in ("class_declaration", "class_body"):
            continue
        if not n.child_count:
            if kind not in ("{", "}", ";") and not n.is_missing and n.text.strip():
                code_lines.update(range(line(n), n.end_point[0] + 2))
            continue
        if enters_control(n):
            controls += ((kind, line(n)),)
            if_depth += kind == "if_statement"
            loop_depth += kind in LOOPS
            if kind in TRYS:
                tries += (line(n),)
            row["if_depth"] = max(row["if_depth"], if_depth)
            row["loop_depth"] = max(row["loop_depth"], loop_depth)
            if len(controls) > row["depth"]:
                row["depth"] = len(controls)
                row["depth_path"] = list(controls)
            if len(tries) > row["try_depth"]:
                row.update(try_depth=len(tries), try_path=list(tries))
        if kind in DECISIONS or (kind == "switch_label" and n.children[0].type != "default"):
            row["cyclomatic"] += 1
        if is_logic(n):
            # Siblings in a single logical expression share a counter across parentheses.
            if expression is None:
                expression = [0]
            expression[0] += 1
            row["boolean_operators"] = max(row["boolean_operators"], expression[0])
            row["cyclomatic"] += 1
        elif kind not in ("parenthesized_expression", "unary_expression"):
            expression = None
        stack.extend((c, controls, tries, if_depth, loop_depth, expression) for c in reversed(n.children))
    row["effective_lines"] = len(code_lines)
    return row


def analyze(path, source, language, limits):
    data = source.encode("utf-8")
    root = parser_for(language).parse(data).root_node
    errors, methods, findings = set(), [], []
    if language == "vue":
        if root.has_error:
            errors.add(line(root))
        roots = list(scripts(root, errors))
    else:
        roots = [root]
    for tree in roots:
        stack = [tree]
        while stack:
            node = stack.pop()
            if node.is_error or node.is_missing:
                errors.add(line(node))
            stack.extend(reversed(node.named_children))
            if language == "java" and not node.has_error:
                hint = java_hint(node)
                if hint:
                    # PMD reports UTF-16 columns, Tree-sitter uses byte offsets.
                    start = node.start_byte
                    prefix = data[start - node.start_point[1]:start].decode("utf-8")
                    findings.append({"check": hint, "level": "Review", "file": path,
                                     "line": line(node), "column": len(prefix.encode("utf-16-le")) // 2 + 1})
            if node.type not in FUNCTIONS:
                continue
            row = metric_row(node)
            methods.append(row)
            if node.has_error:
                continue
            values = {"max_parameters": row["parameters"]}
            if "effective_lines" in row:
                length = "lambda_lines" if node.type in LAMBDAS else "effective_lines"
                values[length] = row["effective_lines"]
                values.update({k: row[k] for k in ("if_depth", "loop_depth", "boolean_operators", "cyclomatic")})
            excess = {k: v for k, v in values.items() if v > limits[k]}
            if excess:
                findings.append({"check": "complexity", "level": "Review", "file": path,
                                 "line": row["line"], "column": row["column"], "method": row["name"],
                                 "exceeded": excess})
        if tree.has_error and not errors:
            errors.add(line(tree))
    checks = list(LIMITS)
    if language == "java":
        checks.extend(["string_result_comparison", "stack_trace_overload"])
    return {"file": path, "language": language, "checks": checks, "methods": methods,
            "parse_errors": sorted(errors)}, findings, []
