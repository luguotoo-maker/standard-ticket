# -*- coding: utf-8 -*-
"""标准影票 · 图形界面版"""
import os
import re
import sys
import io
import datetime
import threading
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault("TCL_LIBRARY", os.path.join(BASE, "runtime", "tcl", "tcl8.6"))
os.environ.setdefault("TK_LIBRARY", os.path.join(BASE, "runtime", "tcl", "tk8.6"))

import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk, ImageGrab

import kuku_ticket as K

BG = "#F2F3F5"
CARD = "#FFFFFF"
INK = "#16181D"
GREY = "#8A8F99"
LINE = "#E6E8EC"
OK = "#0A7A48"
ERR = "#C0392B"
FONT = "Microsoft YaHei UI" if os.name == "nt" else "Noto Sans CJK SC"

VERSION = "1.9"          # 发版只改这一行

FIELDS = [("movie", "片名", 22), ("cinema", "影院", 22), ("date", "日期", 22),
          ("time", "时间", 22), ("hall", "影厅", 22), ("seats", "座位", 22),
          ("code", "取票码", 22), ("no", "订单号", 22), ("status", "状态", 22)]


def copy_image_to_clipboard(img):
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "BMP")
    dib = buf.getvalue()[14:]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    if not user32.OpenClipboard(0):
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(0x0002, len(dib))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, dib, len(dib))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(8, h)
    finally:
        user32.CloseClipboard()
    return True


class App(object):
    def __init__(self, root):
        self.root = root
        self.src_img = None
        self.out_img = None
        self.out_path = None
        self.qrs = []
        self.raw = {}
        self.busy = False
        self.history = []
        self.cur = -1
        self.queue = []
        self.worker_running = False
        self.lock = threading.Lock()
        root.title("标准影票  v" + VERSION)
        root.geometry("1220x820")
        root.minsize(1080, 700)
        root.configure(bg=BG)
        self.vars = {}
        try:
            import settings as _S
            self.cfg = _S.load()
        except Exception:
            self.cfg = {"template": "dark", "hidden": {}}
        self.cur_theme = self.cfg.get("template", "dark")
        try:
            _ico = os.path.join(BASE, "app.ico")
            if os.path.exists(_ico):
                self.root.iconbitmap(_ico)
        except Exception:
            pass
        try:
            _png = os.path.join(BASE, "app.png")
            if os.path.exists(_png):
                _im = tk.PhotoImage(file=_png)
                self.root.iconphoto(True, _im)
                self._icon_ref = _im          # 防止被回收
        except Exception:
            pass
        self._build()
        self.root.after(300, self._enable_drop)
        root.bind("<Control-v>", self._paste_key)
        root.bind("<Control-V>", self._paste_key)

    # ---------- 界面 ----------
    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 8))
        tk.Label(top, text="标准影票", font=(FONT, 19, "bold"), bg=BG, fg=INK).pack(side="left")
        tk.Label(top, text="  复制截图后按 Ctrl+V，或直接把图片拖进来；识别有误就在中间改字，回车重出",
                 font=(FONT, 9), bg=BG, fg=GREY).pack(side="left", pady=(6, 0))
        self.btn_ledger = self._btn(top, "台账", self.open_ledger)
        self.btn_ledger.pack(side="right")
        self._btn(top, "设置", self.open_settings).pack(side="right", padx=(0, 8))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=24)
        body.columnconfigure(0, weight=3, uniform="a")
        body.columnconfigure(1, weight=2, uniform="a")
        body.columnconfigure(2, weight=3, uniform="a")
        body.rowconfigure(0, weight=1)

        self.src_canvas = self._card(body, 0, "原图", "按 Ctrl+V 粘贴，或把图片拖进窗口", pad=(0, 8))
        self.mid = self._fields_card(body)
        self.out_canvas = self._card(body, 2, "成品", "生成后在这里预览", pad=(8, 0))

        hist = tk.Frame(self.root, bg=BG)
        hist.pack(fill="x", padx=24, pady=(8, 0))
        tk.Label(hist, text="已处理", font=(FONT, 9), bg=BG, fg=GREY).pack(side="left")
        self.hist_inner = tk.Frame(hist, bg=BG)
        self.hist_inner.pack(side="left", padx=(8, 0))
        self.hist_hint = tk.Label(hist, text="（每处理一张会在这里留一个缩略图，点它可以切回去）",
                                  font=(FONT, 8), bg=BG, fg="#B0B5BE")
        self.hist_hint.pack(side="left", padx=(6, 0))

        tbar = tk.Frame(self.root, bg=BG)
        tbar.pack(fill="x", padx=24, pady=(6, 0))
        tk.Label(tbar, text="模板", font=(FONT, 9), bg=BG, fg=GREY).pack(side="left", padx=(0, 8))
        self.theme_btns = {}
        for key, name in (("dark", "经典深色"), ("maoyan", "猫眼"), ("tao", "淘票票")):
            b = tk.Button(tbar, text=name, command=lambda k=key: self.switch_theme(k),
                          font=(FONT, 9), bd=0, padx=12, pady=4, cursor="hand2",
                          highlightthickness=0)
            b.pack(side="left", padx=(0, 6))
            self.theme_btns[key] = b
        self._highlight_theme()

        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=24, pady=(10, 4))
        self._btn(bar, "粘贴图片  Ctrl+V", self.paste, True).pack(side="left")
        self._btn(bar, "选择文件", self.open_file).pack(side="left", padx=(8, 0))
        self.btn_regen = self._btn(bar, "重新生成", self.regen)
        self.btn_regen.pack(side="left", padx=(20, 0))

        self.btn_copy = self._btn(bar, "复制成品图", self.copy_result, True)
        self.btn_copy.pack(side="right")
        self.btn_save = self._btn(bar, "另存为", self.save_as)
        self.btn_save.pack(side="right", padx=(0, 8))
        self.btn_view = self._btn(bar, "大窗口查看", self.open_viewer)
        self.btn_view.pack(side="right", padx=(0, 8))

        self.status = tk.Label(self.root, text="就绪　·　v" + VERSION, font=(FONT, 9), bg=BG, fg=GREY, anchor="w")
        self.status.pack(fill="x", padx=26, pady=(0, 12))
        self._set_buttons(False)

    def _card(self, parent, col, title, hint, pad=(0, 0)):
        wrap = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        wrap.grid(row=0, column=col, sticky="nsew", padx=pad)
        head = tk.Frame(wrap, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(head, text=title, font=(FONT, 11, "bold"), bg=CARD, fg=INK).pack(side="left")
        cv = tk.Canvas(wrap, bg="#FAFBFC", highlightthickness=0)
        cv.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        cv.hint = hint
        cv.bind("<Configure>", lambda e, c=cv: self._redraw(c))
        return cv

    def _fields_card(self, parent):
        wrap = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        wrap.grid(row=0, column=1, sticky="nsew", padx=8)
        head = tk.Frame(wrap, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 6))
        tk.Label(head, text="字段（可改）", font=(FONT, 11, "bold"), bg=CARD, fg=INK).pack(side="left")
        box = tk.Frame(wrap, bg=CARD)
        box.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        for i, (key, label, _w) in enumerate(FIELDS):
            tk.Label(box, text=label, font=(FONT, 9), bg=CARD, fg=GREY,
                     width=6, anchor="w").grid(row=i, column=0, sticky="w", pady=3)
            v = tk.StringVar()
            e = tk.Entry(box, textvariable=v, font=(FONT, 10), relief="flat",
                         bg="#F5F6F8", fg=INK, insertbackground=INK,
                         highlightthickness=1, highlightbackground=LINE,
                         highlightcolor="#9AA0AA")
            e.grid(row=i, column=1, sticky="ew", padx=(6, 0), pady=3, ipady=4)
            e.bind("<Return>", lambda ev: self.regen())
            e.bind("<Control-v>", self._paste_key)
            e.bind("<Control-V>", self._paste_key)
            self.vars[key] = v
        box.columnconfigure(1, weight=1)
        tk.Label(wrap, text="改完按回车重新生成", font=(FONT, 8), bg=CARD, fg="#B0B5BE").pack(pady=(0, 8))
        return wrap

    def _btn(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=(FONT, 10),
                         bd=0, relief="flat", cursor="hand2", padx=18, pady=7,
                         bg=(INK if primary else "#FFFFFF"),
                         fg=("#FFFFFF" if primary else INK),
                         activebackground=("#2A2D35" if primary else "#EEF0F3"),
                         activeforeground=("#FFFFFF" if primary else INK),
                         disabledforeground=("#FFFFFF" if primary else "#B8BCC4"),
                         highlightthickness=(0 if primary else 1),
                         highlightbackground=LINE, highlightcolor=LINE)

    def open_ledger(self):
        """内置台账窗口：表格直接看，不调外部 Excel"""
        from tkinter import ttk
        import ledger

        p = os.path.join(BASE, "输出", "观影记录.csv")
        rows = ledger.read(p)
        total = ledger.total_amount(p)

        win = tk.Toplevel(self.root)
        win.title("台账")
        win.configure(bg=BG)
        win.geometry("1000x560")
        win.transient(self.root)

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=20, pady=(16, 10))
        tk.Label(head, text="台账", font=(FONT, 15, "bold"), bg=BG, fg=INK).pack(side="left")
        tk.Label(head, text="共 %d 条　合计 ¥%.2f" % (len(rows), total),
                 font=(FONT, 10), bg=BG, fg=GREY).pack(side="left", padx=(14, 0), pady=(4, 0))

        def _open_dir():
            try:
                os.startfile(os.path.join(BASE, "输出"))
            except Exception as e:
                self._status("打开失败：" + str(e)[:50], ERR)

        tk.Button(head, text="打开所在文件夹", command=_open_dir, font=(FONT, 9), bd=0,
                  bg="#FFFFFF", fg=INK, padx=14, pady=6, cursor="hand2",
                  highlightthickness=1, highlightbackground=LINE).pack(side="right")

        box = tk.Frame(win, bg="#FFFFFF", highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        if not rows:
            tk.Label(box, text="还没有记录。\n处理一张截图就会自动记进来。",
                     font=(FONT, 11), bg="#FFFFFF", fg="#B0B5BE").pack(expand=True)
        else:
            style = ttk.Style()
            try:
                style.theme_use("clam")
            except Exception:
                pass
            style.configure("L.Treeview", font=(FONT, 9), rowheight=27,
                            background="#FFFFFF", fieldbackground="#FFFFFF")
            style.configure("L.Treeview.Heading", font=(FONT, 9, "bold"))
            widths = {"生成时间": 140, "片名": 120, "影院": 160, "日期": 92, "时间": 88,
                      "影厅": 120, "座位": 130, "取票码": 96, "订单号": 190, "金额": 72}
            tv = ttk.Treeview(box, columns=ledger.COLS, show="headings", style="L.Treeview")
            for c in ledger.COLS:
                tv.heading(c, text=c)
                tv.column(c, width=widths.get(c, 100),
                          anchor="e" if c == "金额" else "w", stretch=(c == "订单号"))
            for r in rows:
                tv.insert("", "end", values=[r.get(c, "") for c in ledger.COLS])
            vs = ttk.Scrollbar(box, orient="vertical", command=tv.yview)
            tv.configure(yscrollcommand=vs.set)
            tv.pack(side="left", fill="both", expand=True)
            vs.pack(side="right", fill="y")
            if tv.get_children():
                tv.selection_set(tv.get_children()[-1])
                tv.see(tv.get_children()[-1])

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", padx=20, pady=(0, 14))
        tk.Label(foot, text="同一订单号只保留最新一条；金额只进台账，卡片上不显示。",
                 font=(FONT, 9), bg=BG, fg="#B0B5BE").pack(side="left")
        tk.Button(foot, text="关闭", command=win.destroy, font=(FONT, 10), bd=0,
                  bg=INK, fg="#FFFFFF", padx=22, pady=7, cursor="hand2").pack(side="right")

    def _enable_drop(self):
        # 安全开关：程序目录放一个 _nodrop.txt 就完全不启用拖放
        if os.path.exists(os.path.join(BASE, "_nodrop.txt")):
            self._status("就绪　·　v" + VERSION + "　·　拖放已关闭（_nodrop.txt）")
            return
        try:
            import dropfile
            if dropfile.enable_drop(self.root):
                self._status("就绪　·　v" + VERSION + "　·　图片可直接拖进窗口", OK)
            else:
                self._status("就绪　·　v" + VERSION + "　·　拖放未启用，粘贴和选文件照常可用")
        except Exception:
            pass
        self.root.after(250, self._poll_drop)

    def _poll_drop(self):
        """主循环轮询：窗口过程只往队列塞路径，这里取出来处理"""
        try:
            import dropfile
            paths = dropfile.take_pending()
            if paths:
                imgs = [x for x in paths if x.lower().endswith(dropfile.EXTS)]
                self._on_drop(imgs)
        except Exception:
            pass
        try:
            self.root.after(250, self._poll_drop)
        except Exception:
            pass

    def _on_drop(self, paths):
        if not paths:
            self._status("拖进来的不是图片，支持 png / jpg / jpeg / bmp / webp", ERR)
            return
        outdir = os.path.join(BASE, "输出")
        try:
            os.makedirs(outdir, exist_ok=True)
        except Exception:
            outdir = None
        ok = 0
        for pth in paths:
            try:
                img = Image.open(pth)
                img.load()
            except Exception:
                continue
            if len(paths) == 1:
                self.enqueue(img)
            else:
                base = os.path.splitext(os.path.basename(pth))[0]
                sp = os.path.join(outdir, base + "_标准影票.png") if outdir else None
                self.enqueue(img, sp)
            ok += 1
        if ok:
            self._status("已拖入 %d 张，开始识别…" % ok, OK)
        else:
            self._status("这几张图片打不开", ERR)

    def _set_buttons(self, ready):
        st = "normal" if ready else "disabled"
        for b in (self.btn_copy, self.btn_save, self.btn_view, self.btn_regen):
            if b is self.btn_copy:
                # 主按钮：深底白字，和「粘贴图片」保持一致，禁用时也不变黑
                b.configure(state=st, bg=INK, fg="#FFFFFF",
                            disabledforeground="#FFFFFF",
                            activebackground="#2A2D35", activeforeground="#FFFFFF")
            else:
                b.configure(state=st, fg=(INK if ready else "#B8BCC4"),
                            disabledforeground="#B8BCC4")

    def _status(self, text, color=GREY):
        self.status.configure(text=text, fg=color)

    # ---------- 显示 ----------
    def _fit(self, img, cw, ch):
        w, h = img.size
        r = min(cw / float(w), ch / float(h))
        return img.resize((max(1, int(w * r)), max(1, int(h * r))), Image.LANCZOS)

    def _redraw(self, cv):
        cv.delete("all")
        img = self.src_img if cv is self.src_canvas else self.out_img
        cw, ch = cv.winfo_width(), cv.winfo_height()
        if cw < 10 or ch < 10:
            return
        if img is None:
            cv.create_text(cw // 2, ch // 2, text=cv.hint, fill="#B0B5BE", font=(FONT, 10))
            return
        photo = ImageTk.PhotoImage(self._fit(img, cw - 12, ch - 12))
        cv.image = photo
        cv.create_image(cw // 2, ch // 2, image=photo)

    # ---------- 字段 ----------
    def _fill_fields(self, d):
        self.vars["movie"].set(d.get("movie") or "")
        self.vars["cinema"].set(d.get("cinema") or "")
        if d.get("date"):
            self.vars["date"].set(d["date"].strftime("%Y-%m-%d"))
        else:
            self.vars["date"].set(d.get("date_text") or "")
        self.vars["time"].set(d.get("time") or "")
        hall = d.get("hall") or ""
        if d.get("hall_note"):
            hall += " · " + d["hall_note"]
        self.vars["hall"].set(hall)
        self.vars["seats"].set(" ".join("%d排%d座" % (a, b) for a, b in d.get("seats") or []))
        self.vars["code"].set(d.get("pickup_code") or "")
        self.vars["no"].set(d.get("order_no") or "")
        self.vars["status"].set(d.get("status") or "")

    def _collect(self):
        d = dict(self.raw)
        d["movie"] = self.vars["movie"].get().strip()
        d["cinema"] = self.vars["cinema"].get().strip()
        d["hall"] = self.vars["hall"].get().strip()
        d["hall_note"] = ""
        if " · " in d["hall"]:
            d["hall"], d["hall_note"] = [x.strip() for x in d["hall"].split(" · ", 1)]
        d["pickup_code"] = self.vars["code"].get().strip()
        d["order_no"] = self.vars["no"].get().strip()
        d["status"] = self.vars["status"].get().strip()
        d["time"] = self.vars["time"].get().strip()
        ds = self.vars["date"].get().strip()
        m = re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", ds)
        if m:
            try:
                d["date"] = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                d["date_text"] = ""
            except Exception:
                d["date"] = None
        else:
            d["date"] = None
            d["date_text"] = ds
        seats = []
        for a, b in re.findall(r"(\d+)\s*排\s*(\d+)\s*[座列]?", self.vars["seats"].get()):
            seats.append((int(a), int(b)))
        d["seats"] = sorted(set(seats))
        return d

    # ---------- 动作 ----------
    def _paste_key(self, ev=None):
        self.paste()
        return "break"

    def paste(self):
        clip = None
        try:
            clip = ImageGrab.grabclipboard()
        except Exception:
            clip = None
        if isinstance(clip, list) and clip:
            p = clip[0]
            if os.path.isfile(p):
                try:
                    clip = Image.open(p)
                except Exception:
                    clip = None
        if not isinstance(clip, Image.Image):
            self._status("剪贴板里没有图片。先用截图工具截取订单页，或点「选择文件」。")
            return
        self.run(clip)

    def open_file(self):
        ps = filedialog.askopenfilenames(
            title="选择订单截图（可按住 Ctrl 多选）",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.webp"), ("全部文件", "*.*")])
        if not ps:
            return
        ps = list(ps)
        outdir = os.path.join(BASE, "输出")
        try:
            os.makedirs(outdir, exist_ok=True)
        except Exception:
            outdir = None
        for p in ps:
            if len(ps) == 1:
                self.enqueue(Image.open(p))
            else:
                base = os.path.splitext(os.path.basename(p))[0]
                sp = os.path.join(outdir, base + "_标准影票.png") if outdir else None
                self.enqueue(Image.open(p), sp)

    def run(self, img):
        self.enqueue(img)

    def enqueue(self, img, save_to=None):
        with self.lock:
            self.queue.append((img, save_to))
            pending = len(self.queue)
            start = not self.worker_running
            if start:
                self.worker_running = True
        if start:
            t = threading.Thread(target=self._worker)
            t.daemon = True
            t.start()
            self._status("正在识别…（后面贴的会自动排队）")
        else:
            self._status("已加入队列，前面还有 %d 张在等" % (pending - 1), OK)

    def _worker(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.worker_running = False
                    self.root.after(0, self._idle)
                    return
                img, save_to = self.queue.pop(0)
            try:
                tmp = tempfile.mkdtemp(prefix="kuku_")
                src = os.path.join(tmp, "src.png")
                img.convert("RGB").save(src)
                items = K.ocr_items(src)
                d = K.extract(items)
                d["_return_text"] = self.cfg.get("return_text")
                if self.cfg.get("pickup_way"):
                    d["pickup_way"] = self.cfg["pickup_way"]
                qrs = K.get_qrs(img, d.get("pickup_code"))
                out = os.path.join(tmp, "card.png")
                K.build(d, out, qrs, theme=self.cur_theme)
                if save_to:
                    try:
                        K.build(d, save_to, qrs, theme=self.cur_theme)
                    except Exception:
                        pass
                self.root.after(0, self._done, d, qrs, out, img)
            except Exception:
                import traceback
                err = traceback.format_exc()
                self.root.after(0, self._fail, err)

    def _idle(self):
        self._status("就绪，可以继续粘贴下一张", GREY)

    def _done(self, d, qrs, out, img=None):
        self.raw = d
        self.qrs = qrs
        self.out_path = out
        self.out_img = Image.open(out)
        self._fill_fields(d)
        if img is not None:
            self.src_img = img
        self._add_history(d, qrs, out, self.src_img)
        try:
            import ledger
            ledger.append(os.path.join(BASE, "输出", "观影记录.csv"), d, d.get("amount"))
        except Exception as e:
            self._status("台账写入失败：" + str(e)[:60], ERR)
        self._redraw(self.out_canvas)
        self._set_buttons(True)
        left = len(self.queue)
        tail = ("　（还剩 %d 张在排队）" % left) if left else "    → 有错就在中间改，回车重出"
        self._status("完成：" + "  ".join([x for x in [d.get("movie"), d.get("time"),
                                                     d.get("pickup_code")] if x]) + tail, OK)

    def _fail(self, err):
        self._status("识别失败：" + err.splitlines()[-1][:80], ERR)

    def _thumb(self, img, size=58):
        im = img.copy().convert("RGB")
        im.thumbnail((size, size), Image.LANCZOS)
        canvas = Image.new("RGB", (size, size), (250, 251, 252))
        canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
        return ImageTk.PhotoImage(canvas)

    def _add_history(self, d, qrs, out_path, src_img):
        try:
            rec = {"d": dict(d), "qrs": qrs, "out_path": out_path,
                   "src_img": src_img, "out_img": Image.open(out_path)}
        except Exception:
            return
        self.history.append(rec)
        if len(self.history) > 10:
            self.history.pop(0)
        self.cur = len(self.history) - 1
        self._render_history()

    def _render_history(self):
        for w in self.hist_inner.winfo_children():
            w.destroy()
        for i, rec in enumerate(self.history):
            try:
                thumb = self._thumb(rec["src_img"])
            except Exception:
                continue
            lbl = tk.Label(self.hist_inner, image=thumb, bg="#FAFBFC",
                           highlightthickness=2,
                           highlightbackground=(INK if i == self.cur else LINE),
                           cursor="hand2", bd=0)
            lbl.image = thumb
            lbl.pack(side="left", padx=3, pady=2)
            lbl.bind("<Button-1>", lambda e, idx=i: self.show_history(idx))
        self.hist_hint.configure(text="" if self.history else
                                 "（每处理一张会在这里留一个缩略图，点它可以切回去）")

    def show_history(self, idx):
        if idx < 0 or idx >= len(self.history):
            return
        rec = self.history[idx]
        self.cur = idx
        self.raw = dict(rec["d"])
        self.qrs = rec["qrs"]
        self.out_path = rec["out_path"]
        self.out_img = rec["out_img"]
        self.src_img = rec["src_img"]
        self._fill_fields(rec["d"])
        self._redraw(self.src_canvas)
        self._redraw(self.out_canvas)
        self._set_buttons(True)
        self._render_history()
        self._status("已切回第 %d 张（共 %d 张）" % (idx + 1, len(self.history)), OK)

    def _highlight_theme(self):
        for k, b in getattr(self, "theme_btns", {}).items():
            if k == self.cur_theme:
                b.configure(bg=INK, fg="#FFFFFF", activebackground=INK, activeforeground="#FFFFFF")
            else:
                b.configure(bg=CARD, fg=INK, activebackground=CARD, activeforeground=INK)

    def switch_theme(self, theme):
        """切模板只重绘，不重跑 OCR"""
        if not getattr(self, "raw", None):
            return
        names = {"dark": "经典深色", "maoyan": "猫眼", "tao": "淘票票"}
        self.cur_theme = theme
        self._highlight_theme()
        try:
            base = os.path.dirname(self.out_path) if self.out_path else tempfile.mkdtemp()
            out = os.path.join(base, "card_%s.png" % theme)
            K.build(self.raw, out, self.qrs, theme=theme)
            self.out_path = out
            self.out_img = Image.open(out)
            if 0 <= getattr(self, "cur", -1) < len(self.history):
                self.history[self.cur]["out_img"] = self.out_img
                self.history[self.cur]["out_path"] = out
            self._redraw(self.out_canvas)
            self._set_buttons(True)
            self._status("已切换到「%s」，没有重新识别" % names.get(theme, theme), OK)
            try:
                import settings as _S
                self.cfg["template"] = theme
                _S.save(self.cfg)
            except Exception:
                pass
        except Exception as e:
            self._status("切换失败：" + str(e)[:60], ERR)

    def delete_current(self):
        """删掉当前这条：历史记录 + 台账对应行"""
        if not getattr(self, "history", None):
            return
        if not (0 <= getattr(self, "cur", -1) < len(self.history)):
            return
        d = self.history[self.cur].get("d") or {}
        from tkinter import messagebox
        name = d.get("movie") or "这条记录"
        if not messagebox.askyesno("删除", "删除「%s」？\n卡片记录和台账里对应的行都会删掉。" % name):
            return
        self.history.pop(self.cur)
        try:
            import ledger
            ledger.remove_by_order(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                "输出", "观影记录.csv"),
                                   d.get("order_no") or "", d)
        except Exception:
            pass
        if self.history:
            self.cur = min(self.cur, len(self.history) - 1)
            self.show_history(self.cur)
            self._status("已删除「%s」" % name, GREY)
        else:
            self.cur = -1
            self.raw = None
            self.qrs = []
            self.out_img = None
            self.src_img = None
            self._redraw(self.out_canvas)
            self._redraw(self.src_canvas)
            self._render_history()
            self._set_buttons(False)
            self._status("已删除「%s」，没有剩余记录" % name, GREY)

    def open_settings(self):
        import settings as _S
        FIELDS = [("movie", "片名"), ("cinema", "影院"), ("date", "日期"),
                  ("time", "时间"), ("hall", "影厅"), ("seats", "座位"),
                  ("code", "取票码"), ("no", "订单号"), ("status", "状态")]
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.configure(bg=BG)
        win.geometry("640x668")
        win.resizable(False, False)
        win.transient(self.root)

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=24, pady=(20, 10))
        tk.Label(head, text="设置", font=(FONT, 16, "bold"), bg=BG, fg=INK).pack(side="left")
        tk.Label(head, text="改完点保存，会立刻按新设置重出一张", font=(FONT, 9),
                 bg=BG, fg=GREY).pack(side="left", padx=(10, 0), pady=(7, 0))

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=24)

        def group(title):
            card = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            card.pack(fill="x", pady=(0, 12))
            tk.Label(card, text=title, font=(FONT, 10, "bold"), bg=CARD, fg=INK).pack(
                anchor="w", padx=16, pady=(13, 9))
            inner = tk.Frame(card, bg=CARD)
            inner.pack(fill="x", padx=16, pady=(0, 15))
            return inner

        g1 = group("默认模板")
        tv = tk.StringVar(value=self.cfg.get("template", "dark"))
        row = tk.Frame(g1, bg=CARD)
        row.pack(anchor="w")
        for k, n in (("dark", "经典深色"), ("maoyan", "猫眼"), ("tao", "淘票票")):
            tk.Radiobutton(row, text=n, variable=tv, value=k, bg=CARD, fg=INK,
                           font=(FONT, 10), activebackground=CARD, selectcolor="#FFFFFF",
                           bd=0, highlightthickness=0, cursor="hand2").pack(side="left", padx=(0, 22))

        g2 = group("隐藏字段")
        tk.Label(g2, text="勾上的字段不会出现在卡片上；隐藏取票码只去掉文字，二维码照留。",
                 font=(FONT, 9), bg=CARD, fg=GREY).pack(anchor="w", pady=(0, 10))
        grid = tk.Frame(g2, bg=CARD)
        grid.pack(anchor="w")
        hvs = {}
        for idx, (k, n) in enumerate(FIELDS):
            v = tk.BooleanVar(value=bool(self.cfg.get("hidden", {}).get(k)))
            hvs[k] = v
            tk.Checkbutton(grid, text=n, variable=v, bg=CARD, fg=INK, font=(FONT, 10),
                           activebackground=CARD, selectcolor="#FFFFFF", bd=0,
                           highlightthickness=0, cursor="hand2").grid(
                row=idx // 3, column=idx % 3, sticky="w", padx=(0, 28), pady=4)

        g3 = group("文案")
        tk.Label(g3, text="退改签说明（太长会自动折行，卡片跟着变高）",
                 font=(FONT, 9), bg=CARD, fg=GREY).pack(anchor="w")
        ret_var = tk.StringVar(value=self.cfg.get("return_text", ""))
        tk.Entry(g3, textvariable=ret_var, font=(FONT, 10), relief="flat", bg="#F5F6F8",
                 fg=INK, insertbackground=INK, highlightthickness=1,
                 highlightbackground=LINE).pack(fill="x", ipady=6, pady=(5, 13))
        tk.Label(g3, text="取票方式（留空则按识别结果，没有就写「自助取票机」）",
                 font=(FONT, 9), bg=CARD, fg=GREY).pack(anchor="w")
        way_var = tk.StringVar(value=self.cfg.get("pickup_way", ""))
        tk.Entry(g3, textvariable=way_var, font=(FONT, 10), relief="flat", bg="#F5F6F8",
                 fg=INK, insertbackground=INK, highlightthickness=1,
                 highlightbackground=LINE).pack(fill="x", ipady=6, pady=(5, 0))

        foot = tk.Frame(win, bg=BG)
        foot.pack(fill="x", padx=24, pady=(2, 18))

        def _save():
            self.cfg["template"] = tv.get()
            self.cfg["hidden"] = {k: True for k, v in hvs.items() if v.get()}
            self.cfg["return_text"] = ret_var.get().strip()
            self.cfg["pickup_way"] = way_var.get().strip()
            _S.save(self.cfg)
            self.cur_theme = tv.get()
            self._highlight_theme()
            win.destroy()
            self.regen()
            self._status("设置已保存并重新生成", OK)

        tk.Button(foot, text="保存并重新生成", command=_save, font=(FONT, 10), bd=0,
                  bg=INK, fg="#FFFFFF", activebackground="#2A2D35", activeforeground="#FFFFFF",
                  padx=24, pady=9, cursor="hand2").pack(side="right")
        tk.Button(foot, text="取消", command=win.destroy, font=(FONT, 10), bd=0,
                  bg="#FFFFFF", fg=INK, activebackground="#EEF0F3", padx=24, pady=9,
                  cursor="hand2", highlightthickness=1,
                  highlightbackground=LINE).pack(side="right", padx=(0, 10))

    def regen(self):
        if not getattr(self, "raw", None):
            return
        try:
            d = self._collect()
            d["_return_text"] = self.cfg.get("return_text")
            if self.cfg.get("pickup_way"):
                d["pickup_way"] = self.cfg["pickup_way"]

            # 取票码和上一次生成时不一致 → 按新号重新生成二维码
            code = (d.get("pickup_code") or "").strip()
            old_code = (self.raw.get("pickup_code") or "").strip()
            tip = "已按你改的字段重新生成"
            if code and code != old_code:
                q = None
                try:
                    q = K.make_qr(code)
                except Exception:
                    q = None
                if q is not None:
                    self.qrs = [(q, code)]
                    tip = "取票码已改，二维码按新号重新生成"
                else:
                    tip = "取票码已改，但二维码生成失败，仍用原图二维码"
            elif code == old_code and not self.qrs:
                q = K.make_qr(code)
                if q is not None:
                    self.qrs = [(q, code)]

            out = os.path.join(os.path.dirname(self.out_path or tempfile.mkdtemp()), "card.png")
            K.build(d, out, self.qrs, theme=self.cur_theme)
            self.out_path = out
            self.out_img = Image.open(out)
            self.raw = dict(d)                      # 更新基线，下次比较才准
            if 0 <= getattr(self, "cur", -1) < len(self.history):
                self.history[self.cur]["d"] = dict(d)
                self.history[self.cur]["qrs"] = list(self.qrs or [])
                self.history[self.cur]["out_path"] = out
                self.history[self.cur]["out_img"] = self.out_img
            self._redraw(self.out_canvas)
            self._set_buttons(True)
            self._status(tip, OK)
        except Exception as e:
            self._status("生成失败：" + str(e)[:60], ERR)

    def copy_result(self):
        if self.out_img is None:
            return
        try:
            copy_image_to_clipboard(self.out_img)
            self._status("成品图已复制到剪贴板，去微信/文档里 Ctrl+V 即可", OK)
        except Exception as e:
            self._status("复制失败：" + str(e)[:60], ERR)

    def save_as(self):
        if self.out_img is None:
            return
        p = filedialog.asksaveasfilename(defaultextension=".png",
                                         filetypes=[("PNG 图片", "*.png")],
                                         initialfile="标准影票.png")
        if p:
            self.out_img.save(p)
            self._status("已保存：" + p, OK)

    def open_viewer(self):
        if self.out_img is None:
            return
        win = tk.Toplevel(self.root)
        win.title("成品图")
        win.configure(bg=BG)
        w, h = self.out_img.size
        win.geometry("%dx%d" % (min(w + 40, 900), min(h + 120, 980)))
        cv = tk.Canvas(win, bg="#FAFBFC", highlightthickness=0)
        cv.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        photo = ImageTk.PhotoImage(self._fit(self.out_img, cv.winfo_width() or w, 700))
        cv.image = photo
        cv.create_image(0, 0, anchor="nw", image=photo)
        tk.Button(win, text="复制这张图", command=self.copy_result, font=(FONT, 10),
                  bg=INK, fg="#FFFFFF", relief="flat", bd=0, padx=18, pady=8,
                  cursor="hand2").pack(pady=(0, 14))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
