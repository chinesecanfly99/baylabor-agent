from datetime import date

import pytest

from baylabor import policy_review, studio


def edition(region, city, topic, day, months=()):
    p = studio.Project(
        region=region,
        city=city,
        lang="en",
        goal="Review",
        topics=[topic],
        event_date=day,
        wages=[{"period": month, "due": 4000, "paid": 3000} for month in months],
    )
    return policy_review.check(p, [], date(2026, 12, 21))


@pytest.mark.parametrize(
    "day,rate",
    [
        ("2025-02-28", "2360 / 22.2"),
        ("2025-03-01", "2520 / 23.7"),
        ("2026-08-31", "2520 / 23.7"),
        ("2026-09-01", "2700 / 25.4"),
    ],
)
def test_local_dates(day, rate):
    data = edition("PRC", "深圳", "wages", day)
    assert data["comparisons"][1].endswith(rate)
    assert data["links"][0]["url"].startswith("https://www.sz.gov.cn/")
    assert data["rule_topics"] == 0 and data["manual"]
    assert all(
        x["url"].startswith(("https://www.sz.gov.cn/", "https://hrss.sz.gov.cn/"))
        for x in data["links"]
    )


def test_month_not_departure():
    data = edition("PRC", "深圳", "wages", "2026-11-01", ["2026-08", "2026-09"])
    assert data["comparisons"][1].endswith("2520 / 23.7") and data["comparisons"][
        2
    ].endswith("2700 / 25.4")
    for region, city in [("HK", ""), ("PRC", "广州")]:
        assert not edition(region, city, "wages", "2026-10-01")["links"]
    assert not edition("PRC", "深圳", "wages", "2027-01-01")["links"]


def test_hk_transition():
    old = edition("HK", "", "continuous", "2026-01-17")
    new = edition("HK", "", "continuous", "2026-01-18")
    assert (
        "18 hours" in old["comparisons"][1] and "68 hours" not in old["comparisons"][1]
    )
    assert "68 hours" in new["comparisons"][1]
    assert new["links"][0]["url"].startswith("https://www.labour.gov.hk/")
