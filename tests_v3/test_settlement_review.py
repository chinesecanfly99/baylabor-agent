import pytest
from baylabor.settlement_review import evaluate,read_itemized_line,compare_itemized_line
ROW="前薪=22500，后薪=35000，前月=308，后月=13，N=4000，P=旧值5，书面终版更正为11000，M=422000，A=1000"


def test_ceiling_with_offset():
    v=compare_itemized_line(ROW,["stray model output"])
    assert v["basis"]=="local_only"
    assert v["result"]==["385000.00","5000.00","385000.00","-1000.00"]
    assert v["overpayment"]
    assert v["reduction"]=="11250.00"


def test_model_agreement_and_missing():
    clean=read_itemized_line(ROW)
    assert compare_itemized_line(ROW,clean)["basis"]=="matched"
    clean[4]="6300.00"
    assert compare_itemized_line(ROW,clean)["missing"]==["M"]
    a=read_itemized_line(ROW.replace("前薪=22500","前薪=待核"))
    assert evaluate(a)=={"status":"pending","missing":["前薪"]}


@pytest.mark.parametrize("text",[ROW+"，后薪=19000",ROW.replace("后月=13","后月=4.8"),ROW.replace("N=4000","N=-4000"),ROW.replace("M=422000","")])
def test_reject_ambiguous(text):
    with pytest.raises(ValueError):
        read_itemized_line(text)


@pytest.mark.parametrize("v",[True,-10,"1.005","NaN", "Infinity"])
def test_malformed_cash(v):
    r=read_itemized_line(ROW)
    r[0]=v
    with pytest.raises(ValueError):
        evaluate(r)
