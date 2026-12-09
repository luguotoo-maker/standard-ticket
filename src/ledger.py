# -*- coding: utf-8 -*-
"""台账 CSV：每生成一张记一行，同订单号只留最新一条
   UTF-8 with BOM，Excel 直接打开中文不乱码
"""
import os, csv, datetime

COLS = ["生成时间", "片名", "影院", "日期", "时间", "影厅", "座位", "取票码", "订单号", "金额"]
ENC = "utf-8-sig"


def _seats(d):
    return " ".join("%d排%d座" % (a, b) for a, b in (d.get("seats") or []))


def _date(d):
    dt = d.get("date")
    if dt:
        return dt.strftime("%Y-%m-%d")
    return (d.get("date_text") or "").strip()


def _key(row):
    """订单号优先；没有就用 片名+日期+时间+座位 兜底"""
    no = (row.get("订单号") or "").strip()
    if no:
        return "NO:" + no
    return "FB:%s|%s|%s|%s" % (row.get("片名", ""), row.get("日期", ""),
                              row.get("时间", ""), row.get("座位", ""))


def read(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding=ENC, newline="") as f:
            return [r for r in csv.DictReader(f) if r]
    except Exception:
        return []


def write(path, rows):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding=ENC, newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLS})


def append(path, d, amount=None, now=None):
    """写入一行；同订单号已存在则替换为最新"""
    row = {
        "生成时间": (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S"),
        "片名": d.get("movie") or "",
        "影院": d.get("cinema") or "",
        "日期": _date(d),
        "时间": d.get("time") or "",
        "影厅": (d.get("hall") or "") + ((" · " + d["hall_note"]) if d.get("hall_note") else ""),
        "座位": _seats(d),
        "取票码": d.get("pickup_code") or "",
        "订单号": d.get("order_no") or "",
        "金额": str(amount if amount is not None else (d.get("amount") or "")),
    }
    rows = read(path)
    k = _key(row)
    for i, r in enumerate(rows):
        if _key(r) == k:
            rows[i] = row
            write(path, rows)
            return "updated"
    rows.append(row)
    write(path, rows)
    return "added"


def remove_by_order(path, order_no, d=None):
    """删掉台账里对应的行：优先按订单号，没有订单号按 片名+日期+时间+座位"""
    rows = read(path)
    if not rows:
        return 0
    no = (order_no or "").strip()
    if no:
        keep = [r for r in rows if (r.get("订单号") or "").strip() != no]
    elif d:
        key = _key({"片名": d.get("movie") or "", "日期": _date(d),
                    "时间": d.get("time") or "", "座位": _seats(d)})
        keep = [r for r in rows if _key(r) != key]
    else:
        return 0
    n = len(rows) - len(keep)
    if n:
        write(path, keep)
    return n


def total_amount(path):
    s = 0.0
    for r in read(path):
        try:
            s += float(str(r.get("金额", "")).replace("¥", "").replace(",", "") or 0)
        except Exception:
            pass
    return round(s, 2)
