"""Export the reviewed public questions as a read-only, searchable local HTML document."""

import argparse
import json
from pathlib import Path

if __package__:
    from . import engine as e
else:
    import engine as e

NAMES = {
    "wages": "工资与欠薪",
    "relationship": "劳动关系",
    "dismissal": "解除与补偿",
    "protected": "特殊保护",
    "contract": "劳动合同",
    "bonus": "奖金与双粮",
    "noncompete": "竞业限制",
    "social": "社会保险",
    "overtime": "加班与工时",
    "notice": "终止通知",
    "continuous": "连续性合约",
    "severance": "遣散与长服金",
    "maternity": "生育保障",
    "offset": "强积金对冲",
    "leave": "年假",
    "none": "暂不判断",
}
PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>小湾 · 公开案例目录</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f7;color:#122e38;font:15px/1.65 'Segoe UI','Microsoft YaHei UI',sans-serif}
header{background:#102f38;color:white;padding:40px 0 60px}main,header>div{width:min(1100px,92%);margin:auto}
b{color:#85e1cb;letter-spacing:1.5px;font-size:13px}h1{margin:8px 0 10px;font-size:clamp(28px,4vw,40px);font-weight:650}
header p{color:#d1e0e2;max-width:810px;margin:0}#score{display:flex;gap:12px;margin-top:-32px;flex-wrap:wrap}
.card{flex:1 1 140px;background:white;border:1px solid #dfe9ea;border-radius:14px;padding:16px 20px;color:#44636b;font-size:14px}
strong{display:block;color:#0a645c;font-weight:650;font-size:28px;font-variant-numeric:tabular-nums}
nav{display:flex;gap:10px;flex-wrap:wrap;padding:25px 0 12px}
select,input,button{font:inherit;padding:9px 12px;border-radius:9px;background:white;color:inherit;border:1px solid #cad9dc;min-width:0}
input{flex:1 1 220px}button{cursor:pointer;border:none;background:#086961;color:white}
#count,footer{font-size:14px;color:#547078;margin:0 0 16px}section{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(330px,100%),1fr));gap:12px}
article{background:white;border:1px solid #dfe9ea;padding:19px;border-radius:12px;display:flex;flex-direction:column}
small{font-size:13px;color:#48636c}span{color:#086961;background:#e3f5f0;border-radius:5px;padding:4px 7px;margin-right:8px}
article p{margin:15px 0;flex:1;font-size:16px}a{color:#066962;font-weight:600;text-decoration:none;font-size:14px;overflow-wrap:anywhere}a:hover{text-decoration:underline}
em{font-size:13px;color:#8c491e;background:#fff2df;border-radius:6px;padding:6px 8px;font-style:normal;margin-bottom:12px}
footer{padding:35px 0 20px} @media(max-width:540px){header{padding-top:20px}.card{padding:12px}nav>*{flex:1}article p{font-size:15px}}
</style>
<header><div><b>湾劳智核　/　小湾训练室</b><h1>公开案例目录</h1>
<p>按地区查找争议场景，点来源查看原始材料。每条问题均经改写，覆盖法院、仲裁、调解、政府检控通报及政策答疑。原文可能涉及多项争议，此处只标一个主要主题。</p></div></header>
<main><div id="score"></div><nav>
<input type="search" id="search" aria-label="搜索案例" placeholder="搜索 AI、加班、通知金…">
<select id="region" aria-label="地区"><option value="">全部地区</option></select>
<select id="topic" aria-label="主题"><option value="">全部主题</option></select>
<select id="split" aria-label="用途"><option value="">全部用途</option></select>
<select id="miss" aria-label="错题"><option value="">全部结果</option><option value="yes">只看错题</option></select><button id="clear">重置</button></nav>
<div id="count" role="status"></div><section id="results"></section>
<footer>训练用样本指导权重更新。检索用问题只在对应地区、主题和相似度满足条件时展示。独立评测题不进入训练或检索。题目命中表示主争议类型相符，不能用来衡量法律意见的正确性。历史材料供对照，需另行核实实际适用条件及现行规则。点击来源会在浏览器中打开外部网站。</footer></main>
<script>
const data=__DATA__, $=id=>document.getElementById(id), grouping=['region','topic','split'];
const add=(parent,tag,text)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n};
for(const [caption,val] of [['公开材料改写',data.length],['参与训练',data.filter(x=>x.split==='训练').length],['供小湾检索',data.filter(x=>x.split==='检索').length],['独立评测命中',data.filter(x=>x.split==='独立评测'&&!x.error).length+' / '+data.filter(x=>x.split==='独立评测').length]]){
 const box=add($('score'),'div',caption);box.className='card';add(box,'strong',val)
}
for(const k of grouping)for(const t of [...new Set(data.map(x=>x[k]))].sort((a,b)=>a.localeCompare(b,'zh')))add($(k),'option',t)
function draw(){
 const q=$('search').value.toLowerCase().trim(),cards=$('results');cards.replaceChildren()
 for(const row of data){
 if(grouping.some(k=>$(k).value&&$(k).value!==row[k])||($('miss').value&&!row.error)||!Object.values(row).join(' ').toLowerCase().replaceAll('人工智能','ai').includes(q.replaceAll('人工智能','ai')))continue;
 const box=add(cards,'article',''),top=add(box,'small','');add(top,'span',row.region);top.append(row.topic+'　·　'+row.split);
 add(box,'p',row.text);if(row.error)add(box,'em','本次识别为「'+row.error+'」，需要复核');
 const a=add(box,'a',new URL(row.url).hostname+'　↗');a.href=row.url;a.rel='noopener noreferrer';a.target='_blank'
 }
 $('count').textContent='显示 '+cards.childElementCount+' / '+data.length+' 条　·　每个主题按地区单独检索'
}
document.querySelector('nav').addEventListener('input',draw);$('clear').onclick=()=>{for(const k of [...grouping,'search','miss'])$(k).value='';draw()};draw()
</script></html>"""


def export(dest):
    result = []
    for region in e.kb.HOSTS:
        rows, _ = e.load(region)
        active = e.read(e.LIVE / (region + ".json"))
        if active["data_version"] != e.kb.digest(rows)[:16]:
            raise ValueError("请先核对当前启用的模型和数据")
        for row in rows:
            if row["origin"] != "official" or row["split"] not in ("train", "library", "audit"):
                continue
            error = ""
            if row["split"] == "audit":
                match = e.kb.predict(active, row["text"])["topic"] or "none"
                if match != row["topic"]:
                    error = NAMES.get(match, match)
            result.append(
                {
                    "region": row["city"] or ("香港" if region == "HK" else "内地通用"),
                    "text": row["text"],
                    "topic": NAMES.get(row["topic"], row["topic"]),
                    "split": {"train": "训练", "library": "检索", "audit": "独立评测"}[row["split"]],
                    "url": row["group"],
                    "error": error,
                }
            )
    data = json.dumps(result, ensure_ascii=False).replace("<", "\\u003c")
    e.dump(dest, PAGE.replace("__DATA__", data))
    print(len(result), "public examples", len({r["url"] for r in result}), "unique links")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    export(parser.parse_args().output)
