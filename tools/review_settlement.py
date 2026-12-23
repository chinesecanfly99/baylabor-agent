"""Read a local, confirmed HK itemized worksheet. Never upload, save inputs or overwrite."""
import argparse
from pathlib import Path
import sys
import json
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
os.environ["PYTHON_DOTENV_DISABLED"]="1"
from baylabor.settlement_review import read_itemized_line,evaluate


def review(lines):
    rows=[]
    for number,line in enumerate(lines,1):
        if not line.strip():
            continue
        try:
            result=evaluate(read_itemized_line(line.strip()))
        except ValueError:
            result={"status":"pending","reason":"请核对标签、重复项和数值格式"}
        rows.append({"line":number,**result})
    if not rows:
        raise ValueError("没有明细行")
    return {"unit":"HKD","columns":["前段毛额","后段毛额","已抵扣","余额"],
            "scope":"已核定的单项遣散费或长期服务金，按等价整月测算。请复核资格、工龄与抵扣。","rows":rows}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path,help="UTF-8，逐行使用前薪、后薪、前月、后月、M、N、A、P 共八个标签，值缺失写待核。")
    cli.add_argument("output",type=Path,help="新建本地 JSON 文件")
    opt=cli.parse_args()
    with opt.source.open(encoding="utf-8-sig") as stream:
        report=review(stream)
    with opt.output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2)
    print("rows",len(report["rows"]),"pending",sum(r["status"]=="pending" for r in report["rows"]))


if __name__=="__main__":
    main()
