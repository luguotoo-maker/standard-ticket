# -*- coding: utf-8 -*-
"""设置持久化：模板 / 隐藏字段 / 退改签文案 / 取票方式 / 渠道文案"""
import os, json

DEFAULTS = {
    "version": 1,
    "template": "dark",
    "hidden": {},
    "return_text": "本票为特惠票，因个人原因不支持改签、退款操作。",
    "pickup_way": "",
    "scale": 2,
    "copies": {
        "xianyu": "{movie}｜{date} {time}\n{cinema} {hall}\n座位：{seats}\n取票码：{code}",
        "zhuanzhuan": "{movie} {date} {time} {cinema} {seats}",
        "xiaohongshu": "今天看《{movie}》\n{cinema} · {date} {time}\n{seats}",
        "douyin": "{movie} {date} {time} {cinema}",
        "taobao": "{movie} {date} {time} {cinema} {seats}",
        "other": "{movie} {date} {time} {cinema} {seats}"
    }
}


def _path():
    base = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(base, "settings.json")
    try:
        open(p, "a").close()
        return p
    except Exception:
        d = os.path.join(os.environ.get("APPDATA", base), "观影信息卡")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "settings.json")


def normalize(raw):
    """旧文件缺键时补默认值，坏值回落默认"""
    out = json.loads(json.dumps(DEFAULTS))
    if not isinstance(raw, dict):
        return out
    for k, v in DEFAULTS.items():
        if k not in raw:
            continue
        if k == "hidden":
            if isinstance(raw[k], dict):
                out[k] = {str(a): bool(b) for a, b in raw[k].items()}
        elif k == "copies":
            if isinstance(raw[k], dict):
                out[k].update({str(a): str(b) for a, b in raw[k].items()})
        elif k == "scale":
            try:
                out[k] = 2 if int(raw[k]) >= 2 else 1
            except Exception:
                pass
        elif isinstance(v, str):
            if isinstance(raw[k], str):
                out[k] = raw[k]
        else:
            out[k] = raw[k]
    if out["template"] not in ("dark", "maoyan", "tao"):
        out["template"] = "dark"
    return out


def load():
    p = _path()
    try:
        with open(p, "r", encoding="utf-8") as f:
            return normalize(json.load(f))
    except Exception:
        return normalize({})


def save(cfg):
    p = _path()
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(normalize(cfg), f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False
