# -*- coding: utf-8 -*-
"""标准影票生成器：把订单信息截图自动整理成一张竖版信息卡。"""
import os
import re
import sys
import json
import glob
import datetime

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/msyhbd.ttc", 0),
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/arphic/uming.ttc", 0),
]
BOLD_CANDIDATES = [
    ("C:/Windows/Fonts/msyhbd.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
]
_cache = {}


def _load(cands, size):
    key = (tuple(cands), size)
    if key in _cache:
        return _cache[key]
    for path, idx in cands:
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, size, index=idx)
                _cache[key] = f
                return f
            except Exception:
                continue
    f = ImageFont.load_default()
    _cache[key] = f
    return f


def font(size):
    return _load(tuple(FONT_CANDIDATES), size)


def bold(size):
    return _load(tuple(BOLD_CANDIDATES), size)


LABELS = ["订单号", "订单状态", "上游状态", "支付金额", "影片", "影院",
          "场次", "影厅", "座位", "取票码", "票码", "入场方式", "取票方式"]


def ocr_items(path):
    global _OCR
    from rapidocr_onnxruntime import RapidOCR
    try:
        _OCR
    except NameError:
        _OCR = RapidOCR()
    res, _ = _OCR(path)
    items = []
    if not res:
        return items
    for box, txt, score in res:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({"t": txt.strip(), "x0": min(xs), "y0": min(ys),
                      "x1": max(xs), "y1": max(ys), "s": float(score)})
    return items


def _norm(s):
    return s.replace("(", "（").replace(")", "）").replace(":", "：")


def _pair(items):
    got = {}
    for lab in LABELS:
        for it in items:
            if _norm(it["t"]).rstrip("：") != lab:
                continue
            below = [c for c in items
                     if c is not it and c["y0"] > it["y1"] - 4
                     and abs(c["x0"] - it["x0"]) < 46
                     and c["y0"] - it["y1"] < 56
                     and _norm(c["t"]).rstrip("：") not in LABELS]
            right = [c for c in items
                     if c is not it and c["y0"] < it["y1"] and c["y1"] > it["y0"]
                     and c["x0"] > it["x1"] + 4
                     and _norm(c["t"]).rstrip("：") not in LABELS]
            if below:
                got.setdefault(lab, min(below, key=lambda c: c["y0"])["t"])
            elif right:
                got.setdefault(lab, min(right, key=lambda c: c["x0"])["t"])
    return got


def _movie_by_status(items):
    """手机端排版：片名通常和「已出票/已完成」在同一行左侧。"""
    st = None
    for it in items:
        if re.search(r"已出票|已完成|待支付|待出票|已取消|已退款|已使用", it["t"]):
            st = it
            break
    if st is None:
        return None
    cy = (st["y0"] + st["y1"]) / 2.0
    best = None
    for it in items:
        if it is st:
            continue
        if abs((it["y0"] + it["y1"]) / 2.0 - cy) > 24:
            continue
        if it["x1"] >= st["x0"] - 4:
            continue
        t = it["t"]
        if not t or len(t) > 16:
            continue
        if re.search(r"订单|详情|已出票|已完成|复制|取票|影城|影院|[区路号楼街巷]|\d{1,2}:\d{2}|[¥￥]", t):
            continue
        if best is None or it["x1"] > best["x1"]:
            best = it
    return best["t"] if best else None


def _pick_movie_by_size(items):
    cands = []
    for it in items:
        t = it["t"]
        h = it["y1"] - it["y0"]
        if h < 18 or h > 90 or not t or len(t) > 16:
            continue
        if re.search(r"订单|详情|观影信息|已出票|已完成|待支付|复制|取票|取电影票|影院|影城|入场|下单|原图|成品|截图|播放|信息$", t):
            continue
        if re.search(r"\d{1,2}:\d{2}|[¥￥]|[区路号楼街巷]", t):
            continue
        cands.append((h, -it["y0"], t))
    if not cands:
        return None
    cands.sort(reverse=True)
    return cands[0][2]


def _parse_date(text):
    m = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            return None
    return None


def extract(items):
    full = "\n".join(i["t"] for i in items)
    g = _pair(items)
    d = {}

    # ---- 订单号 ----
    no = g.get("订单号")
    if not no:
        m = re.search(r"订单(?:编号|号)\s*[：:]?\s*([A-Za-z0-9]{8,})", full)
        if m:
            no = m.group(1)
    if not no:
        m = re.search(r"\b([A-Z]{2,5}\d{10,})\b", full)
        if m:
            no = m.group(1)
    d["order_no"] = no

    # ---- 状态 ----
    st = g.get("订单状态") or g.get("上游状态") or ""
    m = re.search(r"(已出票|已完成|待支付|待出票|已取消|已退款|已使用)", st or full)
    d["status"] = m.group(1) if m else (st or "").strip()

    # ---- 金额（仅记录，卡片不展示）----
    m = re.search(r"[¥￥]\s*\d+(?:\.\d{1,2})?", g.get("支付金额") or full)
    d["amount"] = m.group(0).replace("￥", "¥").replace(" ", "") if m else ""

    # ---- 日期：优先「日期+时间」同行的场次行，其次标签，最后全文 ----
    d["date"] = None
    d["date_text"] = ""
    for it in items:
        t = it["t"]
        if re.search(r"下单|购买|支付|退款|开票", t):
            continue
        if re.search(r"\d{1,2}:\d{2}", t):
            dt = _parse_date(t)
            if dt:
                d["date"] = dt
                break
    if d["date"] is None and g.get("场次"):
        d["date"] = _parse_date(g["场次"])
    if d["date"] is None:
        for it in items:
            t = it["t"]
            if re.search(r"下单|购买|支付|退款", t):
                continue
            dt = _parse_date(t)
            if dt:
                d["date"] = dt
                break
    if d["date"] is None:
        for it in items:
            t = it["t"]
            if re.search(r"下单|购买|支付|上映|首映", t):
                continue
            m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日", t)
            if m:
                d["date_text"] = "%d月%d日" % (int(m.group(1)), int(m.group(2)))
                break

    # ---- 时间 ----
    d["time"] = ""
    m = re.search(r"(\d{1,2}:\d{2})\s*[-–—~至]\s*(\d{1,2}:\d{2})", full)
    if m:
        d["time"] = m.group(1) + "-" + m.group(2)
    else:
        m = re.search(r"(\d{1,2}:\d{2})", full)
        d["time"] = m.group(1) if m else ""

    # ---- 影厅 ----
    hall = g.get("影厅") or ""
    if not hall:
        for it in items:
            t = it["t"]
            if "厅" in t and len(t) <= 32 and not re.search(r"影城|影院|取票", t):
                hall = t
                break
    hall = _norm(hall)
    note = ""
    mm = re.search(r"[（(]([^（）()]*)[）)]", hall)
    if mm:
        note = mm.group(1)
    hall = re.split(r"[·•・\-—–（(]", hall)[0].strip()
    d["hall"] = hall
    d["hall_note"] = note

    # ---- 座位（座 / 列 都认）----
    seats_raw = g.get("座位") or full
    seats = re.findall(r"(\d+)\s*排\s*(\d+)\s*[座列]", seats_raw)
    d["seats"] = sorted({(int(a), int(b)) for a, b in seats})

    # ---- 影院 ----
    cinema = _norm(g.get("影院") or "")
    if not cinema:
        for it in items:
            t = _norm(it["t"])
            if re.search(r"影城|影院|电影城", t) and not re.search(r"[区路号楼街巷]", t) and len(t) <= 32:
                cinema = t
                break
    d["cinema"] = cinema

    # ---- 影片 ----
    movie = (g.get("影片") or "").strip()
    if not movie:
        movie = _movie_by_status(items) or ""
    if not movie:
        movie = _pick_movie_by_size(items) or ""
    d["movie"] = movie

    # ---- 取票码 ----
    code = ""
    m = re.search(r"(?:取票码|票码|出票码)\s*[：:]?\s*(\d{6,12})", full)
    if m:
        code = m.group(1)
    if not code:
        c = g.get("取票码") or g.get("票码") or ""
        mm = re.search(r"(\d{6,12})", c)
        code = mm.group(1) if mm else ""
    d["pickup_code"] = code

    m = re.search(r"取票方式\s*[：:]\s*([^\n]+)", full)
    d["pickup_way"] = m.group(1).strip() if m else "自助取票机"
    return d


def _warp_qr(arr, pts, S=480):
    """按四个角点裁出正立的二维码，二值化。"""
    import numpy as np
    import cv2
    p = np.array(pts, dtype="float32").reshape(4, 2)
    c = p.mean(axis=0)
    p = (p - c) * 1.10 + c
    ssum = p.sum(axis=1)
    ddiff = np.diff(p, axis=1).ravel()
    tl = p[int(np.argmin(ssum))]
    br = p[int(np.argmax(ssum))]
    tr = p[int(np.argmin(ddiff))]
    bl = p[int(np.argmax(ddiff))]
    src = np.array([tl, tr, br, bl], dtype="float32")
    dst = np.array([[0, 0], [S - 1, 0], [S - 1, S - 1], [0, S - 1]], dtype="float32")
    M = cv2.getPerspectiveTransform(src, dst)
    warp = cv2.warpPerspective(arr, M, (S, S))
    gray = cv2.cvtColor(warp, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return Image.fromarray(bw).convert("L"), warp


def find_qrs(img, max_n=4):
    """找出图里所有二维码，返回 [(灰度图, 码内容), ...]。"""
    try:
        import numpy as np
        import cv2
    except Exception:
        return []
    try:
        arr = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
        det = cv2.QRCodeDetector()
        out = []
        work = arr.copy()
        for _ in range(max_n):
            ok, pts = det.detect(work)
            if not ok or pts is None:
                break
            qimg, warp = _warp_qr(arr, pts)
            try:
                data, _, _ = det.detectAndDecode(warp)
            except Exception:
                data = ""
            out.append((qimg, (data or "").strip()))
            xs = np.array(pts).reshape(-1, 2)
            x0, y0 = xs.min(0).astype(int)
            x1, y1 = xs.max(0).astype(int)
            work[max(0, y0 - 8):y1 + 8, max(0, x0 - 8):x1 + 8] = 255
        return out
    except Exception:
        return []


def make_qr(code):
    """用取票码生成二维码（原图里找不到二维码时兜底）。"""
    if not code:
        return None
    try:
        import cv2
        enc = cv2.QRCodeEncoder_create()
        q = enc.encode(code)
        if q is None:
            return None
        return Image.fromarray(q).convert("L")
    except Exception:
        return None


def get_qrs(img, code):
    """优先用原图里真实的二维码；一个都没有时按取票码生成。"""
    qs = find_qrs(img) if img is not None else []
    if qs:
        return qs
    q = make_qr(code)
    return [(q, code)] if q is not None else []


W = 750
PAD = 40
INK = (22, 24, 29)
GREY = (122, 128, 140)
LINE = (236, 238, 242)


NO_START = "）】｝〉》」，。、！？；：·%"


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


def _build_v1(d, out_path, qrs=None):
    qrs = [q for q in (qrs or []) if q and q[0] is not None]
    inner = W - PAD * 2
    pad_card = 34
    textw = inner - pad_card * 2
    f_title = bold(34)
    f_badge = font(23)
    f_movie = bold(42)
    f_cinema = font(25)
    f_big = bold(27)
    f_label = font(24)
    f_value = font(25)
    f_chip = font(24)
    f_note = font(22)
    f_foot = font(19)

    movie_lines = wrap(d["movie"] or "-", f_movie, textw)
    cinema_lines = wrap(d["cinema"] or "-", f_cinema, textw)
    hall_text = (d["hall"] or "-")
    if d.get("hall_note"):
        hall_text += " · " + d["hall_note"]
    hall_lines = wrap(hall_text, f_cinema, textw)

    seat_strs = ["%d排%d座" % (a, b) for a, b in d["seats"]]
    chips, row, roww = [], [], 0
    for s0 in seat_strs:
        w = f_chip.getlength(s0) + 30
        if roww + w > textw and row:
            chips.append(row)
            row, roww = [], 0
        row.append((s0, w))
        roww += w + 10
    if row:
        chips.append(row)

    if d["date"]:
        wd = "周" + "一二三四五六日"[d["date"].weekday()]
        datestr = "%d年%d月%d日 %s" % (d["date"].year, d["date"].month, d["date"].day, wd)
    elif d.get("date_text"):
        datestr = d["date_text"]
    else:
        datestr = "-"

    rows = [(k, v) for k, v in
            [("订单号", d["order_no"]), ("订单状态", d["status"]),
             ("取票码", d["pickup_code"])] if v]
    if not rows:
        rows = [("状态", "-")]

    # ---- 二维码布局 ----
    n = len(qrs)
    qz = 26
    if n == 0:
        cols = cell = qrows = 0
        cell_h = 0
    elif n == 1:
        cols, cell, qrows, cell_h = 1, 240, 1, 240 + qz * 2 + 34
    elif n == 2:
        cols, cell, qrows, cell_h = 2, 200, 1, 200 + qz * 2 + 26
    else:
        cols, cell, qrows = 2, 176, (n + 1) // 2
        cell_h = 176 + qz * 2 + 26

    h_title = 58
    h_card = (pad_card * 2 + len(movie_lines) * 54 + 10 + len(cinema_lines) * 36 + 26 + 40
              + 14 + len(hall_lines) * 34 + (18 + len(chips) * 46 if chips else 0) + 14)
    h_info = pad_card * 2 + len(rows) * 58
    h_note = 92
    h_qr = (pad_card * 2 + 30 + 10 + qrows * cell_h + 8) if n else 0
    H = (PAD + h_title + 22 + h_card + 20 + h_info
         + (20 + h_qr if n else 0) + 20 + h_note + 46 + 24)

    img = Image.new("RGB", (W, H), (247, 248, 250))
    dr = ImageDraw.Draw(img)

    y = PAD
    dr.text((PAD, y + 6), "观影信息", font=f_title, fill=INK)
    if d["status"]:
        bw = f_badge.getlength(d["status"]) + 34
        bx = W - PAD - bw
        dr.rounded_rectangle([bx, y + 8, bx + bw, y + 46], radius=19, fill=(230, 246, 238))
        dr.text((bx + 17, y + 14), d["status"], font=f_badge, fill=(10, 122, 72))
    y += h_title + 22

    dr.rounded_rectangle([PAD, y, W - PAD, y + h_card], radius=28, fill=(22, 24, 29))
    cy = y + pad_card
    for ln in movie_lines:
        dr.text((PAD + pad_card, cy), ln, font=f_movie, fill=(255, 255, 255))
        cy += 54
    cy += 10
    for ln in cinema_lines:
        dr.text((PAD + pad_card, cy), ln, font=f_cinema, fill=(178, 184, 196))
        cy += 36
    cy += 26
    dr.line([PAD + pad_card, cy, W - PAD - pad_card, cy], fill=(58, 62, 72), width=1)
    cy += 22
    dr.text((PAD + pad_card, cy), datestr, font=f_big, fill=(255, 255, 255))
    if d["time"]:
        tw = f_big.getlength(d["time"])
        dr.text((W - PAD - pad_card - tw, cy), d["time"], font=f_big, fill=(255, 255, 255))
    cy += 58
    for ln in hall_lines:
        dr.text((PAD + pad_card, cy), ln, font=f_cinema, fill=(214, 219, 228))
        cy += 34
    if chips:
        cy += 18
        for r in chips:
            cx = PAD + pad_card
            for s0, w in r:
                dr.rounded_rectangle([cx, cy, cx + w, cy + 40], radius=10, fill=(38, 42, 51))
                dr.text((cx + 15, cy + 7), s0, font=f_chip, fill=(255, 255, 255))
                cx += w + 10
            cy += 46
    y += h_card + 20

    dr.rounded_rectangle([PAD, y, W - PAD, y + h_info], radius=28, fill=(255, 255, 255),
                         outline=LINE, width=1)
    ry = y + pad_card
    for i, (k, v) in enumerate(rows):
        dr.text((PAD + pad_card, ry + 4), k, font=f_label, fill=GREY)
        vw = f_value.getlength(v)
        dr.text((W - PAD - pad_card - vw, ry + 3), v, font=f_value, fill=INK)
        if i < len(rows) - 1:
            dr.line([PAD + pad_card, ry + 50, W - PAD - pad_card, ry + 50], fill=LINE, width=1)
        ry += 58
    y += h_info + 20

    if n:
        dr.rounded_rectangle([PAD, y, W - PAD, y + h_qr], radius=28, fill=(255, 255, 255),
                             outline=LINE, width=1)
        qy = y + pad_card
        lab = "取票二维码" if n == 1 else "取票二维码（共%d张）" % n
        lw = f_label.getlength(lab)
        dr.text(((W - lw) / 2, qy), lab, font=f_label, fill=GREY)
        qy += 40
        gap = 24
        for r in range(qrows):
            line = qrs[r * cols:(r + 1) * cols]
            total = len(line) * (cell + qz * 2) + (len(line) - 1) * gap
            x = (W - total) / 2.0
            for (qimg, code) in line:
                qi = qimg.convert("L").resize((cell, cell), Image.NEAREST).convert("RGB")
                block = Image.new("RGB", (cell + qz * 2, cell + qz * 2), (255, 255, 255))
                block.paste(qi, (qz, qz))
                img.paste(block, (int(x), int(qy)))
                if n == 1:
                    txt, f2 = "取票码：" + (code or d["pickup_code"] or ""), f_big
                else:
                    txt, f2 = (code or ""), f_note
                if txt:
                    tw2 = f2.getlength(txt)
                    dr.text((x + (cell + qz * 2 - tw2) / 2, qy + cell + qz * 2 + 8),
                            txt, font=f2, fill=INK)
                x += cell + qz * 2 + gap
            qy += cell_h
        y += h_qr + 20

    dr.rounded_rectangle([PAD, y, W - PAD, y + h_note], radius=20, fill=(240, 242, 245))
    dr.text((PAD + 28, y + 20), "取票方式：" + (d["pickup_way"] or "自助取票机"),
            font=f_note, fill=(70, 76, 88))
    hint2 = "请到自助取票机扫描上方二维码取票" if n else "取票二维码请在原订单页面出示"
    dr.text((PAD + 28, y + 52), hint2, font=f_note, fill=(70, 76, 88))
    y += h_note + 46
    dr.text((PAD, y), "由订单截图自动整理生成 · 仅供信息查看，非官方凭证",
            font=f_foot, fill=(160, 165, 176))
    img.save(out_path, "PNG")
    return out_path


def build(d, out_path, qrs=None, theme="dark", hidden=None, scale=2):
    """门面：保持旧签名兼容，新增参数全部带默认值。
    theme: dark / maoyan / tao    hidden: {"code":True,...}    scale: 1 或 2
    """
    try:
        import templates
    except Exception:
        return _build_v1(d, out_path, qrs)
    return templates.build2(d, out_path, qrs, theme=theme, hidden=hidden, scale=scale)


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    outdir = "输出"
    if "-o" in sys.argv:
        outdir = sys.argv[sys.argv.index("-o") + 1]
        args = [a for a in args if a != outdir]
    src = args[0] if args else "输入"
    os.makedirs(outdir, exist_ok=True)
    if os.path.isdir(src):
        files = []
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.bmp", "*.webp"):
            files += glob.glob(os.path.join(src, ext))
            files += glob.glob(os.path.join(src, ext.upper()))
        files = sorted(set(files))
    else:
        files = [src]
    if not files:
        print("没有找到图片，请把订单截图放进「输入」文件夹。")
        return
    for f in files:
        d = extract(ocr_items(f))
        try:
            src_img = Image.open(f)
        except Exception:
            src_img = None
        qrs = get_qrs(src_img, d.get("pickup_code"))
        base = os.path.splitext(os.path.basename(f))[0]
        out = os.path.join(outdir, base + "_标准影票.png")
        build(d, out, qrs)
        with open(os.path.join(outdir, base + ".json"), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=2, default=str)
        print("[OK] %s -> %s" % (os.path.basename(f), out))


if __name__ == "__main__":
    main()
