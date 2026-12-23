"""Offline check of one case. Pass a UTF-8 JSON record and a new output file."""
import argparse
import json
import os
import sys
from decimal import Decimal
from pathlib import Path


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate field")
        result[k] = v
    return result


def main():
    parser = argparse.ArgumentParser(description="导出补发后逐月差额及需核对的工资表、催付函草稿。")
    parser.add_argument("record", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from baylabor import pay_revision, service_reports

    try:
        data = json.loads(args.record.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                          parse_float=Decimal)
        if not isinstance(data, dict):
            raise ValueError("record")
        mode = "events" if "events" in data else "confirmed"
        if set(data) != {"region", "currency", "wages", mode, "reported", "standard"}:
            raise ValueError("fields")
        if data["region"] not in ("PRC", "HK") or data["currency"] != ("HKD" if data["region"] == "HK" else "CNY"):
            raise ValueError("currency")
        if not isinstance(data[mode], list if mode == "events" else dict) or not isinstance(data["reported"], dict):
            raise ValueError("structure")
        if not all(isinstance(v, dict) for v in data["reported"].values()):
            raise ValueError("documents")
        q = service_reports.Request(region=data["region"], kind="bundle", wages=data["wages"], standard=data["standard"])
        review = pay_revision.review_payment_events if mode == "events" else pay_revision.review_revisions
        result = review(q, data[mode], data["reported"])
        output = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError):
        parser.error("无法核对，请检查月份、币种、金额、补发记录和两份文书是否完整。")
    try:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(output)
    except FileExistsError:
        parser.error("输出文件已存在。请另选文件名，原文件未改动。")
    print(f"共核对 {len(q.wages)} 个月。待核差额 {result['currency']} {result['outstanding']}，"
          f"多付单列 {result['excess']}，加班参考单列 {result['overtime']}。")
    for line in result["mismatches"]:
        label = "工资表" if line["document"] == "pay" else "催付函"
        print(f"{line['period']} {label}  原列 {line['shown']}  应为 {line['expected']}")
    print("需核对并更正文书，未对外发送。" if result["blocked"] else "两份文书的逐月差额通过核对。")


if __name__ == "__main__":
    main()
