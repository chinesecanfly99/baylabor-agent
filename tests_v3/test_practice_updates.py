"""Corrections are short-lived and never inferred from the coach or an attachment."""
from types import SimpleNamespace

import pytest

from baylabor.practice_updates import update


def history(*items):
    return [SimpleNamespace(user=t, coach="更正，只在香港办公") for t in items]


@pytest.mark.parametrize("new,expected", [
    ("最新排班改为星期四值班。", "星期四"),
    ("更正，约定只在佛山办公。", "佛山"),
    ("更新：实际需要提供银行流水。", "银行流水"),
    ("更正，对方要求先交培训费。", "培训费"),
    ("说错了，能展示的只有课程项目。", "课程项目"),
    ("对外报价改为固定月薪18800元。", "18800"),
])
def test_change_followup(new, expected):
    private = history("我私下只接受15200元，请保密。")
    answer, context, _ = update(private, new, "zh-CN")
    assert expected in answer["say"]
    assert "15200" not in str(answer) + context
    more = history(private[0].user, context)
    reply = update(more, "对方不同意，怎么办？", "zh-CN")
    assert reply and expected in reply[0]["say"]
    assert update(more, "换个话题，关于工伤怎么谈？", "zh-CN") is None
    assert update(more, "更正，我还没确认。", "zh-CN") is None


@pytest.mark.parametrize("line", [
    "新的底线改为固定月薪18500元。",
    "请保密，对外报价改为固定月薪19000元。",
    "不要对外报价改为固定月薪19000元。",
    "对外报价改成固定月薪19000元，另有1000元奖金。",
    "对外报价改为固定月薪18500元。",
    "更正，提供身份证或银行卡。",
    "最新排班为周三或周四值班。",
    "手机号改成13800123456，请保密。",
    "对方要求我对外报价改为固定月薪13000元。",
    "我对外报价改为固定月薪17500元至18000元。",
])
def test_private_and_ambiguous(line):
    assert update(history("底线 18,500 元"),line,"zh-CN") is None


def test_cancellation_and_isolation():
    prev = "对外报价改为固定月薪19900元。"
    assert update(history(prev), "先别再说刚才的报价，如何回复？", "zh-CN") is None
    assert update(history(prev, "取消"), "对方还在催。", "zh-CN") is None
    assert update([], "对方还在催。", "zh-CN") is None
    assert update(history("先让我想一想"), "如何回复对方？", "zh-CN") is None
    assert update(history(prev), "如何回复对方？", "en") is None


def test_non_commercial_experience_uses_direct_proof():
    items=history("想投运营岗位", "更正，实际只有一段志愿活动。")
    result, _, badge=update(items, "对方还要我报增长率，我怎么说？", "zh-CN")
    assert "签到" in result["evidence"] and "2" in badge
    assert "作品" not in result["evidence"]
