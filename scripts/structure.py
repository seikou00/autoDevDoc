"""Syntax-aware review signals. A match is a candidate for a human decision."""

import re

from review_parsers import parser_for

FUNCTIONS = {
    "method_declaration", "constructor_declaration", "compact_constructor_declaration",
    "lambda_expression", "function_definition", "lambda", "method_definition",
    "function_declaration", "function_expression", "arrow_function",
    "generator_function", "generator_function_declaration",
}
TRYS = {"try_statement", "try_with_resources_statement"}
CONTROL = TRYS | {
    "if_statement", "while_statement", "for_statement", "for_in_statement",
    "enhanced_for_statement", "do_statement", "switch_statement", "switch_expression",
    "synchronized_statement", "ternary_expression", "conditional_expression",
    "with_statement", "match_statement",
}
COMMENTS = {"comment", "line_comment", "block_comment"}
NUMBER = {"integer", "float", "number", "decimal_integer_literal", "hex_integer_literal",
          "octal_integer_literal", "binary_integer_literal", "decimal_floating_point_literal",
          "hex_floating_point_literal"}
IMPORTS = {"import_declaration", "import_statement", "import_from_statement", "future_import_statement"}
IDENTIFIERS = {"identifier", "type_identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"}
QUALIFIED = re.compile(r"(?:java|javax|org|com|cn|net)(?:\.[a-z_]\w*)+\.[A-Z]\w*")


def line(node):
    return node.start_point[0] + 1


def text(node):
    return node.text.decode("utf-8") if node else ""


def field(node, name):
    return node.child_by_field_name(name)


def child(node, types):
    return next((c for c in node.named_children if c.type in types), None)


def parents(node):
    node = node.parent
    while node:
        yield node
        node = node.parent


def name_of(node):
    name = field(node, "name")
    if not name and node.parent:
        parent = node.parent
        if parent.type in {"variable_declarator", "pair", "assignment"}:
            name = field(parent, "name") or field(parent, "key") or field(parent, "left")
    return text(name) or f"<{node.type}@{line(node)}>"


def method_span(node):
    owners = [name_of(p) for p in parents(node) if p.type in FUNCTIONS or p.type in {
        "class_declaration", "record_declaration", "interface_declaration", "class_definition",
        "enum_declaration"}]
    return {"name": ".".join([*reversed(owners), name_of(node)]),
            "line": line(node), "column": node.start_point[1] + 1, "end": node.end_point[0] + 1}


def vue_scripts(root, errors):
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


def index_source(path, source, language):
    """Locate review units only. The native linters own all rule diagnostics."""
    root = parser_for(language).parse(source.encode("utf-8")).root_node
    errors = set()
    methods = []
    if language == "vue" and root.has_error:
        errors.add(line(root))
    for tree in vue_scripts(root, errors) if language == "vue" else [root]:
        stack = [tree]
        while stack:
            node = stack.pop()
            if node.is_error or node.is_missing:
                errors.add(line(node))
            if node.type in FUNCTIONS:
                methods.append(method_span(node))
            stack.extend(reversed(node.named_children))
        if tree.has_error and not errors:
            errors.add(line(tree))
    return {"file": path, "language": language, "checks": [], "methods": methods,
            "parse_errors": sorted(errors)}


def method_record(node):
    params = field(node, "parameters")
    if node.type == "compact_constructor_declaration":
        record = next((p for p in parents(node) if p.type == "record_declaration"), None)
        params = field(record, "parameters") if record else None
    if not params:
        count = int(bool(field(node, "parameter")))
    elif params.type == "identifier":
        count = 1
    else:
        skip = COMMENTS | {"positional_separator", "keyword_separator", "receiver_parameter"}
        count = sum(p.type not in skip for p in params.named_children)
    span = method_span(node)
    return dict(span, lines=span["end"] - span["line"] + 1, parameters=count,
                depth=0, try_depth=0, depth_path=[], try_path=[])


def enters_control(node):
    if node.type not in CONTROL:
        return False
    if node.type == "if_statement":
        parent = node.parent
        if parent.type == "else_clause" and parent.parent.type == "if_statement":
            return False
        if parent.type == "if_statement" and field(parent, "alternative") == node:
            return False
    return True


def bindings(node, language):
    """Return local names, skipping wildcard and side-effect imports."""
    if language == "java":
        if not child(node, {"asterisk"}):
            target = child(node, {"identifier", "scoped_identifier"})
            if target:
                yield text(field(target, "name") or target), line(node)
    elif language == "python":
        if text(field(node, "module_name")) == "__future__":
            return
        for item in node.children_by_field_name("name"):
            alias = field(item, "alias")
            yield text(alias or item).split(".")[0], line(item)
    else:
        clause = child(node, {"import_clause"})
        if not clause:
            return
        for item in clause.named_children:
            if item.type == "identifier":
                yield text(item), line(item)
            elif item.type == "namespace_import":
                yield text(child(item, {"identifier"})), line(item)
            elif item.type == "named_imports":
                for spec in item.named_children:
                    if spec.type == "import_specifier":
                        yield text(field(spec, "alias") or field(spec, "name")), line(spec)


def named_constant(node):
    value = node.parent
    if value.type == "unary_expression" or value.type == "unary_operator":
        value = value.parent
    if value.type == "assignment":
        return text(field(value, "left")).isupper()
    if value.type != "variable_declarator":
        return False
    declaration = value.parent
    modifiers = child(declaration, {"modifiers"})
    return (text(field(value, "name")).isupper()
            or "final" in text(modifiers).split()
            or text(field(declaration, "kind")) == "const")


def magic_number(node):
    raw = text(node)
    token = raw.replace("_", "").lower()
    if token.startswith("0x"):
        token = token.rstrip("ln")
    else:
        token = token.rstrip("dfln")
    try:
        value = int(token, 0)
    except ValueError:
        try:
            value = float(token)
        except ValueError:
            value = None
    if value in (0, 1) or named_constant(node):
        return None
    if node.parent.type in {"unary_operator", "unary_expression"} and text(node.parent).startswith("-"):
        return "-" + raw
    return raw


def empty_handler(node):
    body = field(node, "body") or child(node, {"block"})
    return body and all(c.type in COMMENTS | {"pass_statement", "empty_statement"}
                        for c in body.named_children)


def string_literal(node, language):
    if language == "python":
        if any(c.type == "interpolation" for c in node.named_children):
            return ""
        if node.parent.type == "expression_statement":
            return ""
        raw = text(node).lstrip("rRuUbB")
    else:
        raw = text(node)
        if node.type == "template_string" and child(node, {"template_substitution"}):
            return ""
    width = 3 if raw.startswith(('"""', "'" * 3)) else 1
    return raw[width:-width]


def analyze(path, source, language, limits):
    tree = parser_for(language).parse(source.encode("utf-8"))
    methods, findings, literals, imports = [], [], [], []
    used, errors = set(), set()
    checks = ["lines", "parameters", "depth", "try_depth", "magic_number",
              "repeated_string", "unused_import", "empty_handler", "todo"]
    if language == "java":
        checks.append("qualified_name")
    # Keep the control path local to each callable. Sibling branches inherit the same parent.
    stack = [(tree.root_node, None, (), ())]
    while stack:
        node, method, controls, tries = stack.pop()
        kind = node.type
        if node.is_error or node.is_missing:
            errors.add(line(node))
        if not node.is_named:
            continue
        if kind in FUNCTIONS:
            method = method_record(node)
            methods.append(method)
            controls = tries = ()
        location = {"file": path, "line": line(node), "column": node.start_point[1] + 1}
        if method:
            location["method"] = method["name"]

        if kind in IMPORTS:
            imports.extend(bindings(node, language))
            if node.has_error:
                errors.add(line(node))
            continue
        if kind == "package_declaration":
            continue
        if kind in IDENTIFIERS:
            used.add(text(node))
        if kind in COMMENTS:
            for offset, row in enumerate(text(node).splitlines()):
                marker = re.search(r"\b(?:TODO|FIXME|XXX)\b|待确认|占位", row)
                if marker:
                    findings.append({"check": "todo", "file": path, "line": line(node) + offset,
                                     "value": marker.group()})
            continue
        if kind in {"string", "string_literal", "template_string"}:
            literal = string_literal(node, language)
            if len(literal.strip()) >= limits["string_length"]:
                literals.append((literal, location))
            if language == "python" and any(p.type == "assignment"
                                            and text(field(p, "left")) == "__all__" for p in parents(node)):
                used.add(literal)
        if kind in NUMBER:
            number = magic_number(node)
            if number:
                findings.append({"check": "magic_number", **location, "value": number})
        if kind in {"catch_clause", "except_clause"} and empty_handler(node):
            findings.append({"check": "empty_handler", **location})
        if language == "java" and kind in {"scoped_type_identifier", "field_access", "scoped_identifier"}:
            if QUALIFIED.fullmatch(text(node)):
                findings.append({"check": "qualified_name", **location, "value": text(node)})
        if enters_control(node):
            controls += ((kind, line(node)),)
            if kind in TRYS:
                tries += (line(node),)
            if method:
                if len(controls) > method["depth"]:
                    method.update(depth=len(controls), depth_path=controls)
                if len(tries) > method["try_depth"]:
                    method.update(try_depth=len(tries), try_path=tries)
            for key, depth, chain in (("depth", len(controls), controls),
                                      ("try_depth", len(tries), tries)):
                if depth >= limits[key] and (key != "try_depth" or kind in TRYS):
                    findings.append({"check": key, **location, "value": depth, "path": chain})
        stack.extend((c, method, controls, tries) for c in reversed(node.children))

    for method in methods:
        for key in ("lines", "parameters"):
            if method[key] >= limits[key]:
                findings.append({"check": key, "file": path, "line": method["line"],
                                 "method": method["name"], "value": method[key]})
    for name, start in imports:
        if name and name not in used:
            findings.append({"check": "unused_import", "file": path, "line": start, "value": name})
    if tree.root_node.has_error and not errors:
        errors.add(line(tree.root_node))
    findings.sort(key=lambda item: item["line"])
    record = {"file": path, "language": language, "checks": checks, "methods": methods,
              "parse_errors": sorted(errors)}
    return record, findings, literals
