from pathlib import Path
import subprocess,sys,json


def test_review_local(tmp_path):
    exe=Path(__file__).resolve().parents[1]/"tools"/"review_settlement.py"
    text=tmp_path/"a.txt"
    out=tmp_path/"b.json"
    text.write_text("前薪=18000，后薪=18000，前月=12，后月=6，M=4000，N=150，A=200，P=350。\nN=10。\n",encoding="utf8")
    cmd=[sys.executable,"-B","-I",str(exe),str(text),str(out)]
    subprocess.run(cmd,capture_output=True,check=True)
    before=out.read_bytes()
    a,b=json.loads(before)["rows"]
    assert a["result"]==["12000.00","6000.00","4000.00","14000.00"]
    assert b["status"]=="pending"
    assert subprocess.run(cmd,capture_output=True).returncode!=0 and before==out.read_bytes()
