#!/usr/bin/env python3
"""Smoke check for PEP 316 docstring contracts (`pre:` / `post:`) in Python files.

Standard library only; works under `python -I`. It looks for a few fixed mistakes: bypass
switches, silent broad exception handlers, heavy `pragma: no mutate` use, empty or malformed
clauses, posts that do not name an output, and some always-true or always-false clauses.
Exit 0 does not prove that a contract is meaningful.
"""
import argparse
import ast
import contextlib
import io
import pathlib
import re
import sys
import tempfile
import tokenize

MAX_NO_MUTATE_RATIO = 0.10
MAX_FUNCTIONS_PER_VERIFIED_MODULE = 8
# Section headers and comment directives as CrossHair reads them.
HEADER = re.compile(r"^(\s*):?(post|pre)(?:\[([\w\s,.]*)\])?::?\s*(.*?)\s*$")
QUOTED = re.compile(r"""(?s)[A-Za-z]*('''|\"\"\"|'|")(.*)\1$""")
DIRECTIVE = re.compile(r"^#\s*crosshair\s*:(.*)$")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
BLOCKS = (ast.If, ast.Try, getattr(ast, "TryStar", ast.Try))
REFLEXIVE_OPS = (ast.Eq, ast.Is, ast.LtE, ast.GtE)


def docstring_as_typed(fn, lines):
    """The docstring as it stands in the source, so a typed backslash-n stays two characters, as in CrossHair."""
    node = fn.body[0].value if isinstance(fn.body[0], ast.Expr) else None
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return ""
    typed = lines[node.lineno - 1 : node.end_lineno]
    typed[-1] = typed[-1].encode()[: node.end_col_offset].decode()
    typed[0] = typed[0].encode()[node.col_offset :].decode()
    match = QUOTED.match("\n".join(typed))
    return match[2] if match else node.value


def parse_contracts(docstring):
    """Return ([(section, [expressions])], [header problems], names listed in post[...])."""
    sections, problems, mutable = [], [], None
    indent = None  # indent of the header whose indented body is being read
    for line in docstring.splitlines():
        text = line.strip()
        if not text:
            continue
        if indent is not None:
            if len(line) - len(line.lstrip()) > indent:
                if not text.startswith("#"):
                    sections[-1][1].append(text)
                continue
            indent = None
        match = HEADER.match(line)
        if not match:
            continue
        lead, section, bracketed, inline = match.groups()
        if bracketed is not None:
            if section != "post" or mutable is not None:
                problems.append(f"CrossHair rejects this `{section}[...]:` header.")
                continue
            mutable = {name.strip().split(".")[0] for name in bracketed.split(",") if name.strip()}
        if inline and not inline.startswith("#"):
            sections.append((section, [inline]))
        else:
            sections.append((section, []))
            indent = len(lead)
    return sections, problems, mutable or set()


def operands(expr, op):
    """The operands of a top-level `and` / `or`, parentheses included."""
    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, op):
        for value in expr.values:
            yield from operands(value, op)
    else:
        yield expr


def always_true(expr):
    if any(isinstance(part, ast.Constant) and bool(part.value) for part in operands(expr, ast.Or)):
        return True
    return (
        isinstance(expr, ast.Compare)
        and all(isinstance(op, REFLEXIVE_OPS) for op in expr.ops)
        and len({ast.dump(part) for part in [expr.left, *expr.comparators]}) == 1
    )


def always_false(expr):
    return any(isinstance(part, ast.Constant) and not part.value for part in operands(expr, ast.And))


def names_read(expr):
    """Names the expression reads, without the ones it defines itself (comprehension, lambda)."""
    nodes = list(ast.walk(expr))
    own = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    own |= {n.arg for n in nodes if isinstance(n, ast.arg)}
    return {n.id for n in nodes if isinstance(n, ast.Name)} - own


def binds_output(expr, mutable):
    read = names_read(expr)
    if read & ({"__return__", "_", "self"} | mutable):
        return True
    # `__old__.x` counts only when the clause also reads x as it is now.
    return any(
        isinstance(node, ast.Attribute) and ast.unparse(node.value) == "__old__" and node.attr in read
        for node in ast.walk(expr)
    )


def checked_functions(body, prefix=""):
    """Public functions, __init__ and __call__ at module or class level, also inside if/try."""
    for node in body:
        if isinstance(node, FUNCTIONS):
            if not node.name.startswith("_") or node.name in ("__init__", "__call__"):
                yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef):
            yield from checked_functions(node.body, f"{prefix}{node.name}.")
        elif isinstance(node, BLOCKS):
            handlers = [h.body for h in getattr(node, "handlers", [])]
            for block in (node.body, node.orelse, getattr(node, "finalbody", []), *handlers):
                yield from checked_functions(block, prefix)


def check_function(fn, lines, strict_public):
    """Return (findings, whether the docstring has a pre: or post: header)."""
    sections, problems, mutable = parse_contracts(docstring_as_typed(fn, lines))
    findings = [("bad-header", problem) for problem in problems]
    every_arg = [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs, fn.args.vararg, fn.args.kwarg]
    params = {a.arg for a in every_arg if a and a.arg not in ("self", "cls")}
    posts, bound = 0, False
    for section, expressions in sections:
        if not expressions:
            findings.append(("empty-clause", f"empty `{section}:` clause."))
        for text in expressions:
            posts += section == "post"
            try:
                expr = ast.parse(text, mode="eval").body
            except (SyntaxError, ValueError) as exc:
                findings.append(("malformed", f"malformed `{section}:` expression `{text}` ({exc})."))
                continue
            if section == "pre":
                if always_false(expr):
                    findings.append(("vacuous-pre", f"`pre: {text}` can never hold."))
            elif always_true(expr):
                findings.append(("vacuous-post", f"`post: {text}` is always true."))
            elif binds_output(expr, mutable):
                bound = True
            else:
                read = names_read(expr)
                if read and read <= params | {"__old__"}:
                    findings.append(("input-only", f"`post: {text}` names only parameters; if the function changes one, write `post[name]:`."))
    if posts and not bound:
        findings.append(
            ("unbound", "no `post:` names `__return__`, `_`, `self`, a `post[...]` name or a changed input.")
        )
    has_post = any(section == "post" for section, _ in sections)
    if not has_post and (sections or strict_public) and fn.name != "__init__":
        findings.append(("missing-post", "missing `post:` clause."))
    return findings, bool(sections or problems)


def is_broad(kind):
    if isinstance(kind, ast.Tuple):
        return any(is_broad(item) for item in kind.elts)
    return kind is None or (isinstance(kind, ast.Name) and kind.id in ("Exception", "BaseException"))


def does_nothing(statement):
    if isinstance(statement, ast.Pass):
        return True
    value = statement.value if isinstance(statement, ast.Expr) else None
    return isinstance(value, ast.Constant) and (value.value is Ellipsis or isinstance(value.value, str))


def is_exit_zero(node):
    return (
        isinstance(node, ast.Call)
        and ast.unparse(node.func) == "os._exit"
        and [ast.unparse(arg) for arg in [*node.args, *(k.value for k in node.keywords)]] == ["0"]
    )


def audit_source(path, source, strict_public=False):
    """Return ([(kind, message)], number of checked functions that have a contract)."""
    tree = ast.parse(source, filename=str(path))
    findings = []

    pragmas = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        pragmas += "pragma: no mutate" in token.string
        directive = DIRECTIVE.match(token.string)
        if directive and "off" in directive[1].split():
            findings.append(("bypass", f"{path}:{token.start[0]}: `crosshair: off` switches checking off."))
    lines = source.split("\n")
    code_lines = sum(1 for line in lines if line.strip() and not line.strip().startswith("#"))
    if pragmas >= 2 and pragmas > MAX_NO_MUTATE_RATIO * code_lines:
        findings.append(("pragma-ratio", f"{path}: `pragma: no mutate` on {pragmas} of {code_lines} lines (> 10%)."))

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and is_broad(node.type) and all(map(does_nothing, node.body)):
            findings.append(("silent-except", f"{path}:{node.lineno}: broad `except` swallows the error silently."))
        elif is_exit_zero(node):
            findings.append(("bypass", f"{path}:{node.lineno}: `os._exit(0)` reports success without finishing."))

    public, contracted = set(), 0
    for name, fn in checked_functions(tree.body):
        if fn.name != "__init__":
            public.add(name)
        found, has_contract = check_function(fn, lines, strict_public)
        contracted += has_contract
        findings.extend((kind, f"{path}:{fn.lineno} ({name}): {message}") for kind, message in found)
    if strict_public and len(public) > MAX_FUNCTIONS_PER_VERIFIED_MODULE:
        findings.append(
            ("strict-cap", f"{path}: {len(public)} public functions (> {MAX_FUNCTIONS_PER_VERIFIED_MODULE}); split it.")
        )
    return findings, contracted


def audit_file(path, strict_public):
    """Like audit_source; the count is None when the file could not be checked."""
    if path.suffix not in (".py", ".pyi"):
        return [("not-python", f"{path}: only Python files (.py, .pyi) are checked.")], None
    try:
        with tokenize.open(path) as handle:
            source = handle.read()
        return audit_source(path, source, strict_public)
    except (SyntaxError, UnicodeError, ValueError, OSError, tokenize.TokenError, RecursionError, MemoryError) as exc:
        return [("unreadable", f"{path}: cannot check this file ({type(exc).__name__}: {exc}).")], None


def _fn(*doc, head="def f(x, items):", body="return x"):
    lines = "".join(f"    {line}\n" for line in doc)
    return f'{head}\n    """\n{lines}    """\n    {body}\n'


def _in(header, source):
    return header + "\n" + "".join(f"    {line}\n" for line in source.splitlines())


def _handler(clause, body):
    return f"try:\n    import os\n{clause}\n    {body}\n"


def _self_test():
    good = "post: __return__ == x"
    bad = _fn("post: True")
    true = {"vacuous-post", "unbound"}
    inputs = {"input-only", "unbound"}
    many = "".join(_fn(good, head=f"def f{i}(x):") for i in range(9))
    eight = "".join(_fn(good, head=f"def f{i}(self, x):") for i in range(8))
    init = "def __init__(self, x):\n    self.x = x\n"
    # (name, source, expected finding kinds, --strict-public)
    cases = [
        ("normal contract", _fn("pre: x >= 0", "post: 0 <= __return__ <= x"), set()),
        ("underscore is the return value", _fn("post: _ >= x"), set()),
        ("post[name]", _fn("post[items]: items[-1] == x"), set()),
        ("empty and dotted brackets", _fn("post[]: __return__ == x") + _fn("post[self.a]: self.a == x"), set()),
        ("self attribute", _fn("post: self.total == x", head="def f(self, x):"), set()),
        ("self by index, length and membership", _fn("post: self[x] == x", "post: x in self", head="def f(self, x):"), set()),
        ("typed backslash", _fn(r'post: "\n" not in __return__', r'post: __return__ != "\""'), set()),
        ("one-line docstring", 'def f(x="é"): "post: __return__ == x"\n', set()),
        ("comment after header", _fn("post:  # why", "    __return__ == x"), set()),
        ("a NaN test is not always true", _fn("post: __return__ != __return__"), set()),
        ("pragmas in strings", 'A = "# pragma: no mutate"\n' * 3, set()),
        ("function limit needs strict", many, set()),
        ("leading and double colon", _fn(":post:: __return__ == x"), set()),
        ("capitalised header is not read", _fn("Post: True"), set()),
        ("prose after inline clause", _fn(good, "    Some prose.", "Args:", "    x: a value", "raises: KeyError"), set()),
        ("indented section", _fn("post:", "    __return__ == x", "", "    # why", "    __return__ >= 0"), set()),
        ("header on the quote line", 'def f(x):\n    """post:\n    __return__ == x\n    """\n    return x\n', set()),
        ("pre: True", _fn("pre: True", good), set()),
        ("old value compared with new", _fn("post: items == __old__.items + [x]"), set()),
        ("icontract name in a param", _fn("post: __return__ == result", head="def f(result):"), set()),
        ("narrow except pass", _handler("except ImportError:", "pass"), set()),
        ("broad except that acts", _handler("except Exception:", "raise"), set()),
        ("tokens in strings only", 'import os\nA = "# crosshair: off"\nB = "os._exit(0) # pragma: no mutate"\n', set()),
        ("non-zero exit", "import os\nos._exit(1)\n", set()),
        ("one pragma", "a = 1  # pragma: no mutate\n", set()),
        ("two pragmas under 10%", "a = 1  # pragma: no mutate\n" * 2 + "b = 2\n" * 18, set()),
        ("private function skipped", _fn("post: True", head="def _f(x):"), set()),
        ("nested function skipped", _in("def outer():", bad), set()),
        ("post True", bad, true),
        ("or True", _fn("post: __return__ == x or True"), true),
        ("nested or True", _fn("post: __return__ == x or (x > 0 or True)"), true),
        ("reflexive chain", _fn("post: __return__ == __return__ == __return__"), true),
        ("reflexive <=", _fn("post: __return__ <= __return__"), true),
        ("reflexive is", _fn("post: __return__ is __return__"), true),
        ("pre False", _fn("pre: False", good), {"vacuous-pre"}),
        ("pre False and", _fn("pre: False and x > 0", good), {"vacuous-pre"}),
        ("empty post", _fn("post:"), {"empty-clause"}),
        ("empty pre", _fn("pre:", good), {"empty-clause"}),
        (":post: True", _fn(":post: True"), true),
        ("input-only", _fn("post: x > 0"), inputs),
        ("input-only beside a bound post", _fn(good, "post: x > 0"), {"input-only"}),
        ("only the old value", _fn("post: __old__.x > 0"), inputs),
        ("listed name read only as old", _fn("post[items]: __old__.items != []"), inputs),
        ("_ as a loop variable", _fn("post: all(_ > 0 for _ in items)"), {"unbound"}),
        ("result is icontract's name", _fn("post: result == x"), {"unbound"}),
        ("pre without post", _fn("pre: x > 0"), {"missing-post"}),
        ("malformed post", _fn("post: __return__ =="), {"malformed", "unbound"}),
        ("bad second condition", _fn("post:", "    __return__ == x", "", "    # why", "    True"), {"vacuous-post"}),
        ("pre with brackets", _fn("pre[x]: x > 0", good), {"bad-header"}),
        ("second post[...]", _fn("post[items]: items == []", "post[x]: True"), {"bad-header"}),
        ("async function", "async " + bad, true),
        ("method in a nested class", _in("class A:", _in("class B:", bad)), true),
        ("function inside if/else", "if 1:\n    pass\nelse:\n" + _in("    pass", bad), true),
        ("function inside except", _in("try:\n    import os\nexcept ImportError:", bad), true),
        ("function inside finally", _in("try:\n    pass\nfinally:", bad), true),
        ("__init__ contract", _in("class A:", _fn("post: True", head="def __init__(self):")), true),
        ("__call__ contract", _in("class A:", _fn("post: True", head="def __call__(self):")), true),
        ("bare except pass", _handler("except:", "pass"), {"silent-except"}),
        ("except Exception ...", _handler("except Exception:", "..."), {"silent-except"}),
        ("except tuple string", _handler("except (ValueError, BaseException):", '"ignored"'), {"silent-except"}),
        ("crosshair off", "# crosshair: off\n", {"bypass"}),
        ("os._exit(0)", "import os\nos._exit(0)\n", {"bypass"}),
        ("os._exit(status=0)", "import os\nos._exit(status=0)\n", {"bypass"}),
        ("two pragmas at 20%", "a = 1  # pragma: no mutate\n" * 2 + "b = 2\n" * 8, {"pragma-ratio"}),
        ("two pragmas over 10%", "a = 1  # pragma: no mutate\n" * 2, {"pragma-ratio"}),
        ("strict needs a post", "def f(x):\n    return x\n", {"missing-post"}, True),
        ("strict ignores __init__", _in("class A:", init + eight), set(), True),
        ("strict function limit", many, {"strict-cap"}, True),
    ]
    for name, source, expected, *strict in cases:
        got = {kind for kind, _ in audit_source(pathlib.Path("case.py"), source, bool(strict))[0]}
        if got != expected:
            print(f"SELF_TEST_FAILED: {name}: expected {sorted(expected)}, got {sorted(got)}")
            return 1

    fine = _fn(good).encode()
    flawed = _fn("pre: False", good).encode()
    # (name, {file name: bytes, or None for a directory}, options, exit code, BLOCKED lines, stdout text)
    runs = [
        ("no files", {}, [], 2, 0, ""),
        ("no files, strict", {}, ["--strict-public"], 2, 0, ""),
        ("TypeScript file", {"a.ts": b"x"}, [], 1, 1, "checked 0 file(s)"),
        ("directory", {"d.py": None}, [], 1, 1, ""),
        ("missing file", {}, ["absent.py"], 1, 1, ""),
        ("syntax error, then a finding", {"a.py": b"def f(:\n", "b.py": flawed}, [], 1, 2, ""),
        ("open bracket, then a finding", {"a.py": b"x = (\n", "b.py": flawed}, [], 1, 2, ""),
        ("open string, then a finding", {"a.py": b'x = """\n', "b.py": flawed}, [], 1, 2, ""),
        ("bad coding line, then a finding", {"a.py": b"# coding: nope\n", "b.py": flawed}, [], 1, 2, ""),
        ("not UTF-8, then a finding", {"a.py": b"x = '\xff'\n", "b.py": flawed}, [], 1, 2, ""),
        ("UTF-8 BOM", {"a.py": b"\xef\xbb\xbf" + fine}, [], 0, 0, "1 function(s) with contracts"),
        ("stub file", {"a.pyi": fine}, [], 0, 0, "checked 1 file(s)"),
        ("no contracts", {"a.py": b"def f(x):\n    return x\n"}, [], 0, 0, "no PEP 316 contracts found"),
    ]
    for name, files, options, code, blocked, text in runs:
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for file_name, data in files.items():
                path = pathlib.Path(folder, file_name)
                path.mkdir() if data is None else path.write_bytes(data)
                paths.append(str(path))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    got = main(["gate", *options, *paths])
                except SystemExit as exc:
                    got = exc.code
                except Exception as exc:  # reported as a failed case below
                    got = repr(exc)
        lines = err.getvalue().count("[VERICODING_BLOCKED]")
        if got != code or lines != blocked or text not in out.getvalue():
            print(f"SELF_TEST_FAILED: {name}: exit {got}, {lines} BLOCKED, stdout {out.getvalue()!r}")
            return 1
    print("SELF_TEST_OK")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(
        description="Smoke check for PEP 316 docstring contracts in Python files. Exit 0 is not proof."
    )
    parser.add_argument("files", nargs="*", help="Python files to check")
    parser.add_argument("--strict-public", action="store_true", help="Require a post: on every public function")
    parser.add_argument("--self-test", action="store_true", help="Run the built-in cases")
    args = parser.parse_args(argv[1:])

    if args.self_test:
        return _self_test()
    if not args.files:
        parser.error("no files given, so nothing was checked")

    blocked, checked, contracted = False, 0, 0
    for raw in args.files:
        findings, count = audit_file(pathlib.Path(raw), args.strict_public)
        if count is not None:
            checked += 1
            contracted += count
        for _, message in findings:
            blocked = True
            print(f"[VERICODING_BLOCKED] {message}", file=sys.stderr)
    note = "" if contracted else "; no PEP 316 contracts found in the functions it checks"
    print(f"checked {checked} file(s), {contracted} function(s) with contracts{note}")
    return int(blocked)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
