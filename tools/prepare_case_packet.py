"""Generate an offline draft packet. Never overwrite an existing archive."""
import argparse
import json
import os
from pathlib import Path
import sys


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def main():
    parser = argparse.ArgumentParser(description="本地核对工资与补发记录，生成获选文件的草稿包。")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from baylabor.review_session import local_packet
    from baylabor.service_reports import Request

    try:
        if args.output.suffix.lower() != ".zip" or args.source.stat().st_size > 2000000:
            raise ValueError("invalid path")
        record = json.loads(args.source.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        if not isinstance(record, dict) or set(record) != {"task","events","kinds"}:
            raise ValueError("unexpected input")
        result = local_packet(Request.model_validate(record["task"]),record["events"],record["kinds"])
        with args.output.open("xb") as stream:
            stream.write(result["archive"])
    except FileExistsError:
        parser.error("目标文件已存在，请选用新文件名。")
    except (ValueError, KeyError, OSError, TypeError, ArithmeticError, AttributeError):
        parser.error("无法生成草稿。请核对月份、金额、证据、文件清单及路径。")
    print("已在本机生成第", result["version"], "版草稿。未提交或外发。")


if __name__ == "__main__":
    main()
