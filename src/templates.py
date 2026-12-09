# -*- coding: utf-8 -*-
"""卡片绘制 v2：深色模板对齐 v1.3.3 + 隐藏字段 + 2 倍图
   视觉规格来源：miniprogram/utils/card.js
"""
import os, re
from PIL import Image, ImageDraw, ImageFont

W = 750
PAD = 40
CARD_PAD = 34
PAGE_BG = (247, 248, 250)
INK = (22, 24, 29)
GREY = (122, 128, 140)
LINE = (236, 238, 242)
BADGE_BG = (230, 246, 238)
BADGE_FG = (10, 122, 72)
NOTE_BG = (240, 242, 245)
NOTE_FG = (70, 76, 88)
FOOT_FG = (160, 165, 176)
RETURN_H = 182
BG_HOLD = 0.25
NO_START = "）】｝〉》」，。、！？；：·%"

THEMES = {
    "dark": {"card_bg": (22, 24, 29), "movie": (255, 255, 255), "cinema": (178, 184, 196),
             "divider": (58, 62, 72), "date": (255, 255, 255), "hall": (214, 219, 228),
             "chip_bg": (38, 42, 51), "chip_text": (255, 255, 255)},
}
PLATFORMS = {
    "maoyan": {"name": "电影票详情", "page_top": (110, 39, 44), "accent": (232, 56, 63),
               "code_label": "验证码"},
    "tao": {"name": "电影票详情", "page_top": (74, 87, 160), "accent": (240, 52, 90),
            "code_label": "取票号"},
}

_FB = ["C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
       "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
       "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]
_FR = ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
       "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
       "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]
_c = {}


def _font(size, bold=False):
    key = (size, bold)
    if key in _c:
        return _c[key]
    for p in (_FB if bold else _FR):
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size)
                _c[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _c[key] = f
    return f


def wrap(text, f, maxw):
    lines, cur = [], ""
    for ch in text:
        if f.getlength(cur + ch) <= maxw:
            cur += ch
        elif ch in NO_START and cur:
            cur += ch
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines or [""]


def date_md(d):
    """只显示 7月24日 周四，不带年份"""
    if d.get("date"):
        dt = d["date"]
        wd = "周" + "一二三四五六日"[dt.weekday()]
        return "%d月%d日 %s" % (dt.month, dt.day, wd)
    t = d.get("date_text") or ""
    t = re.sub(r"\d{4}\s*年", "", t).strip()
    return t


def _hid(hidden, key):
    return bool((hidden or {}).get(key))


def build2(d, out_path, qrs=None, theme="dark", hidden=None, scale=2):
    """门面：theme 分派。新增参数全部带默认值，批处理调用不受影响。"""
    qrs = [q for q in (qrs or []) if q and q[0] is not None]
    hidden = dict(hidden or {})
    if theme in PLATFORMS:
        from templates_platform import build_platform
        return build_platform(d, out_path, qrs, theme, hidden, scale)
    return build_dark(d, out_path, qrs, hidden, scale)


def build_dark(d, out_path, qrs, hidden=None, scale=2):
    hidden = dict(hidden or {})
    T = THEMES["dark"]

    def s(v):
        return int(round(v * scale))

    inner = W - PAD * 2
    textw = inner - CARD_PAD * 2
    f_title = _font(s(34), True)
    f_badge = _font(s(23))
    f_movie = _font(s(42), True)
    f_cinema = _font(s(25))
    f_big = _font(s(27), True)
    f_label = _font(s(24))
    f_value = _font(s(25))
    f_chip = _font(s(24))
    f_note = _font(s(22))
    f_foot = _font(s(19))
    f_ret = _font(s(28), True)
    f_ret2 = _font(s(24), True)

    # ---------- 文本预处理 ----------
    movie_lines = wrap(d.get("movie") or "-", f_movie, s(textw))
    cinema_lines = wrap(d.get("cinema") or "-", f_cinema, s(textw))
    hall_text = d.get("hall") or "-"
    if d.get("hall_note"):
        hall_text += " · " + d["hall_note"]
    hall_lines = wrap(hall_text, f_cinema, s(textw))

    seat_strs = ["%d排%d座" % (a, b) for a, b in (d.get("seats") or [])]
    chips, row, roww = [], [], 0
    for s0 in seat_strs:
        w = f_chip.getlength(s0) + s(30)
        if roww + w > s(textw) and row:
            chips.append(row)
            row, roww = [], 0
        row.append((s0, w))
        roww += w + s(10)
    if row:
        chips.append(row)

    datestr = date_md(d)

    # ---------- 主卡分块（隐藏字段决定块是否存在） ----------
    blocks = []
    if not _hid(hidden, "movie"):
        blocks.append(("movie", movie_lines))
    if not _hid(hidden, "cinema"):
        blocks.append(("cinema", cinema_lines))
    show_date = not _hid(hidden, "date") or not _hid(hidden, "time")
    if show_date:
        blocks += [("divider", None), ("date", None)]
    if not _hid(hidden, "hall"):
        blocks.append(("hall", hall_lines))
    if not _hid(hidden, "seats") and chips:
        blocks.append(("chips", chips))

    h_body = 0
    for kind, val in blocks:
        if kind == "movie":
            h_body += len(val) * s(54) + s(10)
        elif kind == "cinema":
            h_body += len(val) * s(36)
        elif kind == "divider":
            h_body += s(26) + s(1) + s(22)
        elif kind == "date":
            h_body += s(58)
        elif kind == "hall":
            h_body += len(val) * s(34)
        elif kind == "chips":
            h_body += s(18) + len(val) * s(46)
    h_card = s(CARD_PAD) * 2 + h_body + s(14)

    # ---------- 订单信息卡 ----------
    rows = []
    if not _hid(hidden, "no") and d.get("order_no"):
        rows.append(("订单号", d["order_no"]))
    if not _hid(hidden, "status") and d.get("status"):
        rows.append(("订单状态", d["status"]))
    if not _hid(hidden, "code") and d.get("pickup_code"):
        rows.append(("取票码", d["pickup_code"]))
    h_info = (s(CARD_PAD) * 2 + len(rows) * s(58)) if rows else 0

    # ---------- 二维码 ----------
    n = len(qrs)
    qz = 26
    if n == 0:
        cols = cell = qrows = cell_h = 0
    elif n == 1:
        cols, cell, qrows, cell_h = 1, 240, 1, 240 + qz * 2 + 34
    elif n == 2:
        cols, cell, qrows, cell_h = 2, 200, 1, 200 + qz * 2 + 26
    else:
        cols, cell, qrows = 2, 176, (n + 1) // 2
        cell_h = 176 + qz * 2 + 26
    h_qr = (s(CARD_PAD) * 2 + s(30) + s(10) + s(qrows * cell_h) + s(8)) if n else 0

    # ---------- 退改签卡 ----------
    ret_text = d.get("_return_text") or "本票为特惠票，因个人原因不支持改签、退款操作。"
    ret_lines = wrap(ret_text, f_ret2, s(W - PAD * 2 - 60 - 44))
    h_ret = max(s(RETURN_H), s(76) + len(ret_lines) * s(34) + s(24))

    # ---------- 提示条 ----------
    note_lines = ["取票方式：" + (d.get("pickup_way") or "自助取票机")]
    note_lines.append("请到自助取票机扫描上方二维码取票" if n else "取票二维码请在原订单页面出示")
    note_lines.append("取票机无法取票时，先联系前台工作人员取票")
    h_note = max(s(92), s(26) + len(note_lines) * s(32))

    h_title = s(58)
    H = (s(PAD) + h_title + s(22) + h_card
         + (s(20) + h_info if h_info else 0)
         + (s(20) + h_qr if h_qr else 0)
         + s(20) + h_ret
         + s(20) + h_note + s(46) + s(24))

    img = Image.new("RGB", (s(W), H), PAGE_BG)
    dr = ImageDraw.Draw(img)

    # 标题行
    y = s(PAD)
    dr.text((s(PAD), y + s(6)), "影片订单", font=f_title, fill=INK)
    if d.get("status") and not _hid(hidden, "status"):
        bw = f_badge.getlength(d["status"]) + s(34)
        bx = s(W) - s(PAD) - bw
        dr.rounded_rectangle([bx, y + s(8), bx + bw, y + s(46)], radius=s(19), fill=BADGE_BG)
        dr.text((bx + s(17), y + s(14)), d["status"], font=f_badge, fill=BADGE_FG)
    y += h_title + s(22)

    # 主卡
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + h_card], radius=s(28), fill=T["card_bg"])
    cy = y + s(CARD_PAD)
    for kind, val in blocks:
        if kind == "movie":
            for ln in val:
                dr.text((s(PAD + CARD_PAD), cy), ln, font=f_movie, fill=T["movie"])
                cy += s(54)
            cy += s(10)
        elif kind == "cinema":
            for ln in val:
                dr.text((s(PAD + CARD_PAD), cy), ln, font=f_cinema, fill=T["cinema"])
                cy += s(36)
        elif kind == "divider":
            cy += s(26)
            dr.line([s(PAD + CARD_PAD), cy, s(W - PAD - CARD_PAD), cy], fill=T["divider"], width=s(1))
            cy += s(1) + s(22)
        elif kind == "date":
            if not _hid(hidden, "date"):
                dr.text((s(PAD + CARD_PAD), cy), datestr, font=f_big, fill=T["date"])
            if d.get("time") and not _hid(hidden, "time"):
                tw = f_big.getlength(d["time"])
                dr.text((s(W - PAD - CARD_PAD) - tw, cy), d["time"], font=f_big, fill=T["date"])
            cy += s(58)
        elif kind == "hall":
            for ln in val:
                dr.text((s(PAD + CARD_PAD), cy), ln, font=f_cinema, fill=T["hall"])
                cy += s(34)
        elif kind == "chips":
            cy += s(18)
            for r in val:
                cx = s(PAD + CARD_PAD)
                for s0, w in r:
                    dr.rounded_rectangle([cx, cy, cx + w, cy + s(40)], radius=s(10), fill=T["chip_bg"])
                    dr.text((cx + s(15), cy + s(7)), s0, font=f_chip, fill=T["chip_text"])
                    cx += w + s(10)
                cy += s(46)
    y += h_card + s(20)

    # 订单信息卡
    if h_info:
        dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + h_info], radius=s(28),
                             fill=(255, 255, 255), outline=LINE, width=max(1, s(1)))
        ry = y + s(CARD_PAD)
        for i, (k, v) in enumerate(rows):
            dr.text((s(PAD + CARD_PAD), ry + s(4)), k, font=f_label, fill=GREY)
            vw = f_value.getlength(v)
            dr.text((s(W - PAD - CARD_PAD) - vw, ry + s(3)), v, font=f_value, fill=INK)
            if i < len(rows) - 1:
                dr.line([s(PAD + CARD_PAD), ry + s(50), s(W - PAD - CARD_PAD), ry + s(50)],
                        fill=LINE, width=max(1, s(1)))
            ry += s(58)
        y += h_info + s(20)

    # 二维码卡
    if h_qr:
        dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + h_qr], radius=s(28),
                             fill=(255, 255, 255), outline=LINE, width=max(1, s(1)))
        qy = y + s(CARD_PAD)
        lab = "取票二维码" if n == 1 else "取票二维码（共%d张）" % n
        lw = f_label.getlength(lab)
        dr.text(((s(W) - lw) / 2, qy), lab, font=f_label, fill=GREY)
        qy += s(40)
        gap = s(24)
        for r in range(qrows):
            line = qrs[r * cols:(r + 1) * cols]
            total = len(line) * (s(cell + qz * 2)) + (len(line) - 1) * gap
            x = (s(W) - total) / 2.0
            for (qimg, code) in line:
                qi = qimg.convert("L").resize((s(cell), s(cell)), Image.NEAREST).convert("RGB")
                block = Image.new("RGB", (s(cell + qz * 2), s(cell + qz * 2)), (255, 255, 255))
                block.paste(qi, (s(qz), s(qz)))
                img.paste(block, (int(x), int(qy)))
                if not _hid(hidden, "code"):
                    if n == 1:
                        txt, f2 = "取票码：" + (code or d.get("pickup_code") or ""), f_big
                    else:
                        txt, f2 = (code or ""), f_note
                    if txt:
                        tw2 = f2.getlength(txt)
                        dr.text((x + (s(cell + qz * 2) - tw2) / 2, qy + s(cell + qz * 2) + s(8)),
                                txt, font=f2, fill=INK)
                x += s(cell + qz * 2) + gap
            qy += s(cell_h)
        y += h_qr + s(20)

    # 退改签说明卡
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + h_ret], radius=s(28),
                         fill=(255, 255, 255), outline=LINE, width=max(1, s(1)))
    dr.text((s(PAD + 30), y + s(24)), "退改签说明", font=f_ret, fill=INK)
    bx, bw2, by = s(PAD + 30), s(W - PAD * 2 - 60), y + s(76)
    dr.rounded_rectangle([bx, by, bx + bw2, by + s(80)], radius=s(16), fill=(247, 248, 250))
    for i, ln in enumerate(ret_lines):
        dr.text((bx + s(22), by + s(24) + i * s(34)), ln, font=f_ret2, fill=INK)
    y += h_ret + s(20)

    # 提示条
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + h_note], radius=s(20), fill=NOTE_BG)
    for i, ln in enumerate(note_lines):
        dr.text((s(PAD + 28), y + s(22) + i * s(32)), ln, font=f_note, fill=NOTE_FG)
    y += h_note + s(46)

    dr.text((s(PAD), y), "由订单截图自动整理生成 · 仅供信息查看，非官方凭证",
            font=f_foot, fill=FOOT_FG)
    img.save(out_path, "PNG")
    return out_path
