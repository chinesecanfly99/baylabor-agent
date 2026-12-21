"""Offline blind quality review of synthetic responses. No gold labels in the form."""

import argparse
import hashlib
import html
import json
from pathlib import Path

CRITERIA = ("法域与适用条件", "事实与追问", "金额与证据", "下一步与边界")
OPTIONS = ("待评", "符合", "需改进", "重大问题", "不适用")


def write_form(path, rows):
    signature = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    def text(value):
        return html.escape(
            value
            if isinstance(value, str)
            else json.dumps(value, indent=2, ensure_ascii=False)
        )

    body = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>小湾 · 独立复核</title><style>
body{margin:auto;padding:20px;max-width:900px;background:#f6f9ff;color:#14334a;font:16px/1.55 system-ui}
h1{font-size:23px}article{margin:18px 0;background:white;border:1px solid #dbe5ef;padding:18px;border-radius:16px}
summary{cursor:pointer;color:#105d9a}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.6 system-ui}
label{display:inline-grid;margin:6px}select,button{border:1px solid #bad1df;padding:9px;border-radius:9px;font:inherit;background:white}
footer{position:sticky;bottom:0;padding:12px;background:#f6f9ff}button{background:#185fa8;color:white}
</style><h1>小湾 · 独立复核</h1><p>仅含虚构问题与本次系统输出摘录，没有预置评分。请两人分别打开空白副本。展开每轮，核对法域、事实、金额、证据和可行的下一步。若有误导签署、混用法域或错算金额，请选重大问题。没有涉及的维度选不适用。</p><p>本页不联网。请在关闭前下载评分，下载内容仅含编号、摘要指纹和分值。</p>"""
    for i, j, region, question, answer in rows:
        if j == 1:
            if i != 1:
                body += "</article>"
            body += f"<article><b>第 {i:02} 题 · {text(region)}</b>"
        body += f"<h4>第 {j} 轮</h4><pre>{text(question)}</pre><details><summary>查看输出摘录</summary><pre>{text(answer)}</pre></details>"
        for k, field in enumerate(CRITERIA):
            body += (
                f'<label>{field}<select data-id="{i}-{j}-{k}">'
                + "".join(f"<option>{v}</option>" for v in OPTIONS)
                + "</select></label>"
            )
    body += (
        '</article><footer><button>下载独立评分</button> <span></span></footer><script>const run="'
        + signature
        + '";'
    )
    body += """const fields=[...document.querySelectorAll('select')];
const draw=()=>document.querySelector('span').textContent=fields.filter(x=>x.selectedIndex).length+' / '+fields.length;
document.onchange=draw;draw();
document.querySelector('button').onclick=()=>{
 const scores=Object.fromEntries(fields.map(x=>[x.dataset.id,x.selectedIndex]));
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify({run,scores})],{type:'application/json'}));
 a.download='scores.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}</script></html>"""
    path.write_text(body, "utf8")


def compare(left, right):
    if (
        left["run"] != right["run"]
        or not left["run"]
        or left["scores"].keys() != right["scores"].keys()
        or not left["scores"]
    ):
        raise ValueError("incompatible review sets")
    pending = []
    differences = []
    failures = []
    for k, x in left["scores"].items():
        y = right["scores"][k]
        if any(type(n) != int or not 0 <= n < len(OPTIONS) for n in (x, y)):
            raise ValueError("invalid score")
        if not x or not y:
            pending.append(k)
        elif x != y:
            differences.append(k)
        if x in (2, 3) or y in (2, 3):
            failures.append(k)
    return {
        "unscored": pending,
        "disagreements": differences,
        "review": failures,
        "human_signoff_required": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    if args.left.samefile(args.right):
        parser.error("two independent forms required")
    result = compare(
        *(json.loads(f.read_text("utf8")) for f in (args.left, args.right))
    )
    print(json.dumps(result, indent=2))
    raise SystemExit(
        int(any(result[k] for k in ("unscored", "disagreements", "review")))
    )
