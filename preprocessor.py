import re

NAME = r"[A-Za-z_][A-Za-z_0-9]*"


def strip_comment(line: str) -> str:
    quote = ""
    escaped = False
    for i, char in enumerate(line):
        if escaped:
            escaped = False
        elif quote and char == "\\":
            escaped = True
        elif quote and char == quote:
            quote = ""
        elif not quote and char in ('"', "'"):
            quote = char
        elif not quote and char == ";":
            return line[:i]
    return line


def preprocess(source: str) -> list[str]:
    constants: dict[str, int] = {}
    macros: dict[str, tuple[list[str], list[str]]] = {}
    lines = [strip_comment(s).strip() for s in source.splitlines()]
    result: list[str] = []
    serial = 0

    def expand(lines: list[str], depth: int = 0) -> None:
        nonlocal serial
        if depth > 32:
            raise ValueError("macro recursion limit")
        conditions: list[tuple[bool, bool, bool]] = []
        active = True
        i = 0
        while i < len(lines):
            line = lines[i]
            i += 1
            if not line:
                continue
            parts = line.split(None, 1)
            op, args = parts[0], parts[1] if len(parts) == 2 else ""
            if op in (".if", ".ifdef", ".ifndef"):
                test = False
                if active:
                    if op == ".if":
                        test = bool(
                            constants[args] if args in constants else int(args, 0)
                        )
                    else:
                        test = (args in constants) == (op == ".ifdef")
                conditions.append((active, test, False))
                active = active and test
            elif op == ".else":
                if not conditions or conditions[-1][2] or args:
                    raise ValueError("unexpected .else")
                parent, test, _ = conditions[-1]
                conditions[-1] = parent, test, True
                active = parent and not test
            elif op == ".endif":
                if not conditions or args:
                    raise ValueError("unexpected .endif")
                active = conditions.pop()[0]
            elif op == ".macro":
                body: list[str] = []
                while i < len(lines) and lines[i] != ".endm":
                    body.append(lines[i])
                    i += 1
                if i == len(lines):
                    raise ValueError("missing .endm")
                i += 1
                if active:
                    name, *tail = args.split(None, 1)
                    params = [p.strip() for p in tail[0].split(",")] if tail else []
                    if (
                        name in macros
                        or not all(re.fullmatch(NAME, p) for p in [name, *params])
                        or len(set(params)) != len(params)
                    ):
                        raise ValueError("invalid macro declaration")
                    macros[name] = params, body
            elif not active:
                continue
            elif op == ".equ":
                name, value = map(str.strip, args.split(","))
                if name in constants or not re.fullmatch(NAME, name):
                    raise ValueError("invalid constant")
                constants[name] = (
                    constants[value] if value in constants else int(value, 0)
                )
                result.append(f".equ {name}, {constants[name]}")
            elif op in macros:
                params, body = macros[op]
                values = [v.strip() for v in args.split(",")] if args else []
                if len(params) != len(values) or not all(values):
                    raise ValueError("macro argument count")
                bindings = dict(zip(params, values))
                serial += 1
                prefix = f"__macro_{serial}_"

                def substitute(match: re.Match[str]) -> str:
                    return bindings[match.group(1)]

                def local_label(match: re.Match[str]) -> str:
                    return prefix + match.group(1)

                expanded = [
                    re.sub(
                        r"%%(" + NAME + r")",
                        local_label,
                        re.sub(r"\\(" + NAME + r")", substitute, text),
                    )
                    for text in body
                ]
                expand(expanded, depth + 1)
            elif op == ".endm":
                raise ValueError("unexpected .endm")
            else:
                result.append(line)
        if conditions:
            raise ValueError("missing .endif")

    expand(lines)
    return result
