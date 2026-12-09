# -*- coding: utf-8 -*-
"""平台票根模板（猫眼 / 淘票票）
   1:1 翻译自 miniprogram/utils/card.js 的 layoutPlatform / drawPlatform
"""
import os
from PIL import Image, ImageDraw

from templates import (W, PAD, CARD_PAD, INK, GREY, LINE, RETURN_H, BG_HOLD,
                       PLATFORMS, NO_START, _font, wrap, date_md, _hid)


def _bg(P, t):
    """页头色保持到 25%，之后向白渐变"""
    if t <= BG_HOLD:
        return P["page_top"]
    k = (t - BG_HOLD) / (1.0 - BG_HOLD)
    return tuple(int(round(a + (255 - a) * k)) for a in P["page_top"])


def _fill_grad(dr, w, h, P):
    for y in range(h):
        dr.line([(0, y), (w, y)], fill=_bg(P, y / float(h)))


def _dashed(dr, x0, x1, y, color=(216, 219, 225), width=2, dash=9, gap=8):
    x = x0
    while x < x1:
        dr.line([(x, y), (min(x + dash, x1), y)], fill=color, width=width)
        x += dash + gap


def _dash_divider(dr, H, P, dash_y, s):
    c = _bg(P, dash_y / float(H))
    r = s(14)
    dr.ellipse([s(PAD) - r, dash_y - r, s(PAD) + r, dash_y + r], fill=c)
    dr.ellipse([s(W - PAD) - r, dash_y - r, s(W - PAD) + r, dash_y + r], fill=c)
    _dashed(dr, s(PAD + 20), s(W - PAD - 20), dash_y, width=max(1, s(2)), dash=s(9), gap=s(8))


def format_code(code):
    """取票码 4 位分组：31723710 → 3172-3710"""
    t = "".join(str(code or "").split())
    out, i = [], 0
    while i < len(t):
        out.append(t[i:i + 4])
        i += 4
    return "-".join(out)


def qr_sizing(n):
    qz = 26
    if n == 1:
        return 1, 240, 1, 240 + qz * 2 + 16, qz
    if n == 2:
        return 2, 200, 1, 200 + qz * 2 + 16, qz
    return 2, 176, (n + 1) // 2, 176 + qz * 2 + 16, qz


def build_platform(d, out_path, qrs, theme, hidden=None, scale=2):
    hidden = dict(hidden or {})
    P = PLATFORMS[theme]

    def s(v):
        return int(round(v * scale))

    textw = W - PAD * 2 - CARD_PAD * 2
    f_movie = _font(s(42), True)
    f_cinema = _font(s(25))
    f_big = _font(s(27), True)
    f_seats = _font(s(26), True)
    f_tab = _font(s(27), True)
    f_label = _font(s(24))
    f_value = _font(s(25))
    f_code = _font(s(26))
    f_note = _font(s(22))
    f_title = _font(s(34), True)
    f_badge = _font(s(23))
    f_foot = _font(s(19))
    f_ret = _font(s(28), True)
    f_ret2 = _font(s(24), True)

    movie_lines = [] if _hid(hidden, "movie") else wrap(d.get("movie") or "-", f_movie, s(textw))
    cinema_lines = [] if _hid(hidden, "cinema") else wrap(d.get("cinema") or "-", f_cinema, s(textw))
    hall_text = (d.get("hall") or "") if not _hid(hidden, "hall") else ""
    if hall_text and d.get("hall_note"):
        hall_text += " · " + d["hall_note"]
    hall_lines = wrap(hall_text, f_cinema, s(textw)) if hall_text else []

    seats_text = ""
    if not _hid(hidden, "seats") and (d.get("seats") or []):
        seats_text = "  ".join("%d排%d座" % (a, b) for a, b in d["seats"])
    seats_lines = wrap(seats_text, f_seats, s(textw)) if seats_text else []

    datestr = "" if _hid(hidden, "date") else date_md(d)
    time_str = "" if _hid(hidden, "time") else (d.get("time") or "")
    has_date_row = bool(datestr or time_str)

    n = len(qrs)
    cols, cell, qrows, cell_h, qz = qr_sizing(n) if n else (0, 0, 0, 0, 26)

    rows = []
    if d.get("order_no") and not _hid(hidden, "no"):
        rows.append(("订单号", d["order_no"]))
    show_code = bool(d.get("pickup_code") and not _hid(hidden, "code"))
    show_badge = bool(d.get("status") and not _hid(hidden, "status"))

    note_lines = [
        "取票方式：" + (d.get("pickup_way") or "自助取票机"),
        "请到自助取票机扫描上方二维码取票" if n else "取票二维码请在原订单页面出示",
        "取票机无法取票时，先联系前台工作人员取票",
    ]

    h_movie = len(movie_lines) * 54 + 8 if movie_lines else 0
    h_cinema = len(cinema_lines) * 34 + 16 if cinema_lines else 0
    h_date = 40 if has_date_row else 0
    h_hall = len(hall_lines) * 32
    h_seats = len(seats_lines) * 36 + 6 if seats_lines else 0
    h_dash = 30 if (movie_lines or cinema_lines or has_date_row or h_hall or h_seats) else 0
    h_tab = 44
    h_qr = 12 + qrows * cell_h if n else 0
    h_code = 16 + 64 if show_code else 0
    h_ticket = CARD_PAD * 2 + h_movie + h_cinema + h_date + h_hall + h_seats + h_dash + h_tab + h_qr + h_code + 6
    h_info = CARD_PAD * 2 + len(rows) * 58 if rows else 0
    ret_text = d.get("_return_text") or "本票为特惠票，因个人原因不支持改签、退款操作。"
    ret_lines = wrap(ret_text, f_ret2, s(W - PAD * 2 - 60 - 44))
    h_ret = max(RETURN_H, 76 + len(ret_lines) * 34 + 24)
    h_note = max(92, 26 + len(note_lines) * 32)

    H = (PAD + 58 + 22 + h_ticket + 20 + (h_info + 20 if rows else 0)
         + 20 + h_ret + 20 + h_note + 46 + 24)

    img = Image.new("RGB", (s(W), s(H)), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    _fill_grad(dr, s(W), s(H), P)

    cx = s(PAD + CARD_PAD)
    right = s(W - PAD - CARD_PAD)
    y = s(PAD)

    # ① 标题行
    dr.text((s(PAD), y + s(6)), P["name"], font=f_title, fill=(255, 255, 255))
    if show_badge:
        sw = f_badge.getlength(d["status"])
        dr.text((right - sw, y + s(14)), d["status"], font=f_badge, fill=(240, 240, 240))
    y += s(58 + 22)

    # ② 白票卡
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + s(h_ticket)], radius=s(28), fill=(255, 255, 255))
    cy = y + s(CARD_PAD)

    for ln in movie_lines:
        dr.text((cx, cy), ln, font=f_movie, fill=INK)
        cy += s(54)
    if movie_lines:
        cy += s(8)
    for ln in cinema_lines:
        dr.text((cx, cy), ln, font=f_cinema, fill=GREY)
        cy += s(34)
    if cinema_lines:
        cy += s(16)
    if has_date_row:
        if datestr:
            dr.text((cx, cy), datestr, font=f_big, fill=INK)
        if time_str:
            tw = f_big.getlength(time_str)
            dr.text((right - tw, cy), time_str, font=f_big, fill=INK)
        cy += s(40)
    for ln in hall_lines:
        dr.text((cx, cy), ln, font=f_cinema, fill=(70, 76, 88))
        cy += s(32)
    for ln in seats_lines:
        dr.text((cx, cy), ln, font=f_seats, fill=P["accent"])
        cy += s(36)
    if seats_lines:
        cy += s(6)
    cy += s(30)
    _dash_divider(dr, s(H), P, cy - s(15), s)

    # ③ 取电影票 + 下划线
    dr.text((cx, cy), "取电影票", font=f_tab, fill=INK)
    tabw = f_tab.getlength("取电影票")
    dr.rectangle([cx, cy + s(36), cx + tabw, cy + s(42)], fill=P["accent"])
    cy += s(44)

    # ④ 二维码
    if n:
        cy += s(12)
        gap = s(24)
        for r in range(qrows):
            line = qrs[r * cols:(r + 1) * cols]
            total = len(line) * s(cell + qz * 2) + (len(line) - 1) * gap
            x = (s(W) - total) / 2.0
            for (qimg, code) in line:
                qi = qimg.convert("L").resize((s(cell), s(cell)), Image.NEAREST).convert("RGB")
                block = Image.new("RGB", (s(cell + qz * 2), s(cell + qz * 2)), (255, 255, 255))
                block.paste(qi, (s(qz), s(qz)))
                img.paste(block, (int(x), int(cy)))
                x += s(cell + qz * 2) + gap
            cy += s(cell_h)

    # ⑤ 取票码框
    if show_code:
        cy += s(16)
        dr.rounded_rectangle([cx, cy, cx + s(textw), cy + s(64)], radius=s(14), fill=(245, 246, 248))
        code_text = P["code_label"] + "：" + format_code(d["pickup_code"])
        cw = f_code.getlength(code_text)
        dr.text((cx + (s(textw) - cw) / 2, cy + s(19)), code_text, font=f_code, fill=INK)
    y += s(h_ticket + 20)

    # ⑥ 订单信息卡
    if rows:
        dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + s(h_info)], radius=s(28), fill=(255, 255, 255))
        ry = y + s(CARD_PAD)
        for i, (k, v) in enumerate(rows):
            dr.text((cx, ry + s(4)), k, font=f_label, fill=GREY)
            vw = f_value.getlength(v)
            dr.text((right - vw, ry + s(3)), v, font=f_value, fill=INK)
            if i < len(rows) - 1:
                dr.line([cx, ry + s(50), right, ry + s(50)], fill=LINE, width=max(1, s(1)))
            ry += s(58)
        y += s(h_info + 20)

    # ⑦ 退改签说明
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + s(h_ret)], radius=s(28),
                         fill=(255, 255, 255), outline=LINE, width=max(1, s(1)))
    dr.text((s(PAD + 30), y + s(24)), "退改签说明", font=f_ret, fill=INK)
    bx, bw2, by = s(PAD + 30), s(W - PAD * 2 - 60), y + s(76)
    dr.rounded_rectangle([bx, by, bx + bw2, by + s(80)], radius=s(16), fill=(247, 248, 250))
    for i, ln in enumerate(ret_lines):
        dr.text((bx + s(22), by + s(24) + i * s(34)), ln, font=f_ret2, fill=INK)
    y += s(h_ret + 20)

    # ⑧ 提示条
    dr.rounded_rectangle([s(PAD), y, s(W - PAD), y + s(h_note)], radius=s(20), fill=(240, 242, 245))
    for i, ln in enumerate(note_lines):
        dr.text((s(PAD + 28), y + s(20) + i * s(32)), ln, font=f_note, fill=(70, 76, 88))
    y += s(h_note + 46)

    # ⑨ 页脚
    dr.text((s(PAD), y), "由订单截图自动整理生成 · 仅供信息查看，非官方凭证", font=f_foot, fill=(160, 165, 176))
    img.save(out_path, "PNG")
    return out_path
