# -*- coding: utf-8 -*-
"""渠道分享文案：占位符填充（纯函数，无依赖）
   占位符：{movie} {cinema} {date} {time} {hall} {seats} {code}
   被隐藏的字段渲染成空串，不把隐藏信息泄漏到文案里。
"""
import re

CHANNELS = [
    ("xianyu", "闲鱼"),
    ("zhuanzhuan", "转转"),
    ("xiaohongshu", "小红书"),
    ("douyin", "抖音"),
    ("taobao", "淘宝"),
    ("other", "其他"),
]
CHANNEL_NAMES = dict(CHANNELS)


def _date_md(d):
    dt = d.get("date")
    if dt:
        wd = "周" + "一二三四五六日"[dt.weekday()]
        return "%d月%d日 %s" % (dt.month, dt.day, wd)
    t = d.get("date_text") or ""
    return re.sub(r"\d{4}\s*年", "", t).strip()


def _seats(d):
    return "  ".join("%d排%d座" % (a, b) for a, b in (d.get("seats") or []))


def _hall(d):
    h = d.get("hall") or ""
    if h and d.get("hall_note"):
        h += " · " + d["hall_note"]
    return h


def fill_copy(tpl, d, hidden=None):
    """按占位符填文案；隐藏字段填空串；最后清掉空行与多余空格"""
    hidden = hidden or {}

    def g(key, val):
        return "" if hidden.get(key) else (val or "")

    vals = {
        "movie": g("movie", d.get("movie")),
        "cinema": g("cinema", d.get("cinema")),
        "date": g("date", _date_md(d)),
        "time": g("time", d.get("time")),
        "hall": g("hall", _hall(d)),
        "seats": g("seats", _seats(d)),
        "code": g("code", d.get("pickup_code")),
    }
    s = tpl or ""
    for k, v in vals.items():
        s = s.replace("{%s}" % k, v)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    # 占位符为空时整行删掉，避免留下「座位：」这种空标签
    s = "\n".join(ln for ln in s.split("\n")
                  if not re.match(r"^\s*[^：]{1,6}：\s*$", ln))
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def build_copy(cfg, channel, d, hidden=None):
    copies = (cfg or {}).get("copies") or {}
    tpl = copies.get(channel) or ""
    return fill_copy(tpl, d, hidden)
