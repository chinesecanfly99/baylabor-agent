"""Local UTF-8 JSON in and out. No logs of input, output, names or file paths."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from baylabor.annual_audit import audit


LIMIT = 2 * 1024 * 1024


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def _invalid_number(_token):
    raise ValueError("invalid number")


def convert(raw):
    if not raw or len(raw) > LIMIT:
        raise ValueError("input size")
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object,
                      parse_constant=_invalid_number)
    return (json.dumps(audit(data), ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _read(source):
    if source == "-":
        return sys.stdin.buffer.read(LIMIT + 1)
    path = Path(source)
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("invalid file")
    with path.open("rb") as stream:
        return stream.read(LIMIT + 1)


def main(args):
    if len(args) not in (1, 2) or any(name.startswith(("//", "\\\\")) for name in args):
        print("usage: annual_audit.py SOURCE|- [OUTPUT|-]", file=sys.stderr)
        return 2
    try:
        result = convert(_read(args[0]))
    except (ValueError, OSError, RecursionError, OverflowError):
        print("invalid or unreadable payroll input", file=sys.stderr)
        return 2
    try:
        if len(args) == 1 or args[1] == "-":
            sys.stdout.buffer.write(result)
            sys.stdout.buffer.flush()
        else:
            with Path(args[1]).open("xb") as stream:
                stream.write(result)
    except (ValueError, OSError):
        print("unable to create audit output", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
