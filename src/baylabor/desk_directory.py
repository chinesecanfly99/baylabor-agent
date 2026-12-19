"""Curated public entry points shared by the application and offline MCP."""

OFFICES = {
    "深圳": [
        (
            "深圳市各劳动人事争议仲裁委员会",
            "https://hrss.sz.gov.cn/gkmlpt/content/5/5526/post_5526397.html",
        )
    ],
    "北京": [
        (
            "北京市及各区劳动人事争议仲裁委员会",
            "https://rsj.beijing.gov.cn/english/policies/laborrights/202507/t20250725_4159184.html",
        )
    ],
    "上海": [
        ("上海人社服务网点地图", "https://bmhd.rsj.sh.gov.cn/map/"),
        (
            "上海人社 · 仲裁办理说明",
            "https://rsj.sh.gov.cn/tfkcx_17604/20240518/t0035_1424207.html",
        ),
    ],
    "广州": [
        (
            "广州市劳动人事争议仲裁机构收案地址",
            "https://rsj.gz.gov.cn/ywzt/ldgx/ldrszyzc/zcgg/content/post_10077433.html",
        )
    ],
    "杭州": [
        (
            "浙江劳动人事争议调解仲裁网络平台 · 使用指南",
            "https://tjzcfw.rlsbt.zj.gov.cn/tjzc/newVersion/files/caozuoyindao.pdf",
        ),
        (
            "浙江政务服务网 · 平台介绍",
            "https://zld.zjzwfw.gov.cn/art/2020/4/10/art_1229004464_42545475.html",
        ),
    ],
    "HK": [
        (
            "勞工處 · 勞資關係科各分區辦事處",
            "https://www.labour.gov.hk/tc/tele/lr1.htm",
        ),
        ("調停服務及申索表", "https://www.labour.gov.hk/tc/labour/content1_1.htm"),
    ],
}
FORM_SOURCE = "https://hrss.sz.gov.cn/ztfw/yshj/ldgx/content/post_13061251.html"


JOBS = {
    "HK": ("勞工處 · 互動就業服務", "https://www.jobs.gov.hk/"),
    "PRC": ("就业在线 · 招聘岗位", "https://www.jobonline.cn/"),
}
