"""Local desktop training console. Uses Python 3.11+ and Tk only."""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import engine as e

INK = "#132c3a"
GREEN = "#006d60"
BG = "#f2f6f6"
MUTED = "#536976"
TITLES = {"PRC": "内地 · 北京 / 上海 / 广州 / 深圳 / 杭州", "HK": "香港 · 独立资料库"}
NAMES = {
    "wages": "欠薪",
    "relationship": "劳动关系",
    "dismissal": "解除",
    "protected": "特殊保护",
    "contract": "合约",
    "bonus": "奖金",
    "noncompete": "竞业",
    "social": "社保",
    "overtime": "加班",
    "notice": "通知期",
    "continuous": "连续性合约",
    "severance": "遣散与长服金",
    "maternity": "生育",
    "offset": "强积金对冲",
    "leave": "年假",
    "none": "暂不判断",
}


class Studio:
    def __init__(self, root):
        self.root = root
        self.models = {}
        root.title("小湾训练室   /   BayLabor Agent")
        root.geometry("1020x740")
        root.minsize(840, 610)
        root.configure(bg=BG)
        root.option_add("*Font", ("Microsoft YaHei UI", 10))
        banner = tk.Frame(root, bg=INK, padx=24, pady=17)
        banner.pack(fill="x")
        tk.Label(banner, text="小湾训练室", font=("Microsoft YaHei UI", 18, "bold"), bg=INK, fg="white").pack(
            side="left"
        )
        tk.Label(
            banner, text="离线运行    /    不调用大模型    /    仅更改本地副本", bg=INK, fg="#a4dfd2"
        ).pack(side="right")
        body = tk.Frame(root, bg=BG, padx=24, pady=16)
        body.pack(fill="both", expand=True)
        top = tk.Frame(body, bg=BG)
        top.pack(fill="x")
        self.selector = ttk.Combobox(top, values=list(TITLES.values()), state="readonly", width=40)
        self.selector.current(0)
        self.selector.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.selector.pack(side="left", ipady=4)
        self.label = tk.StringVar()
        tk.Label(top, textvariable=self.label, bg=BG, fg=MUTED).pack(side="right")
        bar = tk.Frame(body, bg=BG, pady=13)
        bar.pack(fill="x")
        for title, cmd in [
            ("训练与自检", self.train),
            ("投喂样本", self.feed),
            ("添加来源", self.sources),
            ("打开模板", self.open_sheet),
            ("启用候选版", self.activate),
            ("回退一版", self.rollback),
        ]:
            tk.Button(
                bar,
                text=title,
                command=lambda f=cmd: self.safe(f),
                relief="flat",
                padx=12,
                pady=6,
                bg=GREEN if title in ("训练与自检", "投喂样本") else "white",
                fg="white" if title in ("训练与自检", "投喂样本") else INK,
                cursor="hand2",
            ).pack(side="left", padx=(0, 9))
        self.note = tk.StringVar()
        tk.Label(
            body,
            textvariable=self.note,
            bg="white",
            fg=GREEN,
            anchor="w",
            justify="left",
            pady=10,
            padx=16,
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(fill="x")
        book = ttk.Notebook(body)
        book.pack(fill="both", expand=True, pady=(14, 8))
        self.views = []
        for title in ["  自检与错题  ", "  训练轮次  ", "  来源与复审  ", "  反馈队列  ", "  使用说明  "]:
            frame = tk.Frame(book, bg="white")
            book.add(frame, text=title)
            box = tk.Text(
                frame,
                bg="white",
                fg=INK,
                borderwidth=0,
                wrap="word",
                width=55,
                height=9,
                padx=16,
                pady=12,
                spacing3=7,
            )
            sb = ttk.Scrollbar(frame, command=box.yview)
            box.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            box.pack(fill="both", expand=True)
            self.views.append(box)
        self.entry = tk.Entry(body, relief="flat", fg=INK)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.entry.bind("<Return>", lambda _: self.safe(self.test))
        tk.Button(
            body,
            text="试一句",
            bg=GREEN,
            fg="white",
            relief="flat",
            command=lambda: self.safe(self.test),
            padx=16,
            pady=5,
        ).pack(side="right")
        self.refresh()
        self.monitor()

    def monitor(self):
        path = e.LOCAL / self.region / "candidate.json"
        if path.exists():
            batch = e.read(path)
            rep = batch["report"]
            if (
                rep.get("parent") == e.read(e.LIVE / (self.region + ".json"))["version"]
                and rep.get("new_rows")
                and self.models.get(self.region) != batch
            ):
                self.models[self.region] = batch
                self.refresh()
        self.root.after(5000, self.monitor)

    @property
    def region(self):
        return list(TITLES)[self.selector.current()]

    def safe(self, fn):
        try:
            fn()
        except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
            messagebox.showerror("未完成", str(exc)[:250])

    def refresh(self):
        r = self.region
        live = e.read(e.LIVE / (r + ".json"))
        self.label.set("使用中   " + live["version"])
        report = self.models.get(r, {}).get("report") or e.read(e.BASE / r / "results.json")
        candidate = self.models.get(r, {}).get("model", live)
        self.note.set(e.describe(report).strip())
        problems = []
        for k, title in [
            ("regression", "反馈回归"),
            ("audit", "公开案例"),
            ("test", "合成测试"),
            ("dev", "验证"),
            ("train", "训练"),
        ]:
            for item in report[k]["misses"]:
                a, b = (NAMES.get(item[t], item[t]) for t in ("expected", "predicted"))
                problems.append(f"[{title}]   {item['id']}    标注为 {a}，识别为 {b}。{item['next_step']}。")
        hist = [
            f"第 {h['epoch']} 轮    训练命中 {h['train_correct']}    验证命中 {h['dev_correct']}    待改 {h['mistakes']} 条"
            + ("    ✓ 采用" if h["epoch"] == report["epoch"] else "")
            for h in report["iterations"]
        ]
        cards = [
            f"{c['city'] or r}   ·   {c['title']}    /    {c['topic']}    /    {c['kind']}    /    {c['review_by']} 前复审\n{c['checks'][0]}\n{c['url']}\n"
            for c in candidate["cards"]
        ]
        cards += [
            f"{item['city'] or r} · {item['topic']} · 公开问题改写\n{item['issue']}\n{item['url']}\n"
            for item in candidate.get("examples", [])
        ]
        queue = [f"{v['city']}    {v['label']}    {v['count']} 次    {v['review']}" for v in e.feedback(r)]
        about = [
            "先选择地区，使用下方输入框测试一句不含身份信息的话。",
            "点击「打开模板」另存为 CSV，保留表头。训练样本填 train，独立回归题填 regression，每个来源使用唯一分组。新样本须经脱敏和人工审核。",
            "「投喂样本」会自动训练候选版。可在同一次操作中选择配套来源 JSON 数组。使用「添加来源」只扩充现有主题。上一个未启用的候选版将被替换。",
            "只有测试达标且无退化，才能手动启用。启用只替换本地文件。训练和测试数据分离，切勿将错题原文复制进训练集。",
            "可在命令行运行 python training/engine.py check PRC 检查本地版本。",
            "这是主题识别和资料检索的评测，无法据此判断法律意见是否正确。",
        ]
        for box, lines in zip(
            self.views,
            [
                problems or ["暂无错题"],
                hist,
                cards,
                queue or ["当前设备没有这一区的分类反馈。云端反馈需在获授权的管理端查看。"],
                about,
            ],
        ):
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", "\n".join(lines))
            box.configure(state="disabled")
        self.entry.delete(0, "end")
        self.entry.insert(
            0, "北京工作，岗位被 AI 取代，公司要辞退我" if r == "PRC" else "公司裁員，遣散費點計？"
        )

    def train(self, feed=None, sources=None):
        r = self.region
        e.stage(r, feed, sources)
        self.models[r] = e.read(e.LOCAL / r / "candidate.json")
        self.refresh()

    def feed(self):
        path = filedialog.askopenfilename(
            title="选择已审核的 CSV 或 JSONL", filetypes=[("训练样本", "*.csv *.jsonl")]
        )
        if not path:
            return
        new = messagebox.askyesnocancel("投喂样本", "是否有需要一起导入的来源 JSON？\n选「否」将仅训练样本。")
        if new is None:
            return
        if new:
            self.sources(path)
        elif messagebox.askyesno("确认审核", "样本已去标识化并审查过标签和使用许可？"):
            self.train(path)

    def sources(self, feed=None):
        path = filedialog.askopenfilename(title="选择已核验来源", filetypes=[("来源列表", "*.json")])
        if path and messagebox.askyesno(
            "确认审核", "已核实原文、地区、许可、时效及三语提示，且资料与样本均已脱敏？"
        ):
            self.train(feed, path)

    def activate(self):
        b = self.models.get(self.region)
        if not b or not b["report"]["eligible"]:
            raise ValueError("请先生成并复核合格的候选版。")
        if messagebox.askyesno("启用候选版", "只替换本地该地区的版本，保留上一版。确认启用？"):
            e.release(self.region, b["report"]["version"])
            self.models.pop(self.region)
            self.refresh()

    def rollback(self):
        if messagebox.askyesno("回退", "回退本地区模型、训练样本和资料到上一个本地版本？"):
            e.rollback(self.region)
            self.models.pop(self.region, None)
            self.refresh()

    def open_sheet(self):
        os.startfile(str(e.BASE / self.region / "sample.csv"))

    def test(self):
        text = self.entry.get().strip()
        r = self.region
        _, city = e.kb.places(text, r)
        model = self.models.get(r, {}).get("model") or e.read(e.LIVE / (r + ".json"))
        hit = e.kb.lookup(model, text, r, city)
        label = "候选版" if r in self.models else "使用中"
        result = (
            e.kb.describe(hit, "zh-CN") if "source" in hit else "暂不引用。请核对地区、主题和资料有效期。"
        )
        messagebox.showinfo(
            label + " · " + model["version"], result + "\n\n" + hit.get("source", {}).get("url", "")
        )


if __name__ == "__main__":
    window = tk.Tk()
    Studio(window)
    window.mainloop()
