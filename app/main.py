# -*- coding: utf-8 -*-
"""PDF 工具箱 —— 桌面版 PDF 处理软件（Windows）

界面：左侧功能导航 + 右侧操作面板，全部为原创实现。
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List, Sequence

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _DND_AVAILABLE = True       # 文件拖拽支持（tkdnd 扩展）
except ImportError:
    _DND_AVAILABLE = False

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
from core import PDFToolError

APP_TITLE = "PDF 工具箱"
VERSION = "1.1.1"
ICON_RELATIVE_PATH = os.path.join("assets", "icon.ico")

FONT = ("Microsoft YaHei UI", 10)
FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 15, "bold")
FONT_SMALL = ("Microsoft YaHei UI", 9)

ACCENT = "#2563eb"
BG = "#f4f6fa"
SIDEBAR_BG = "#1e293b"
SIDEBAR_FG = "#cbd5e1"
PANEL_BG = "white"


def resource_path(relative_path: str) -> str:
    """返回源码运行和 PyInstaller onefile 运行都可用的资源路径。"""
    bundle_root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(__file__)))
    return os.path.join(bundle_root, relative_path)


class TaskRunner:
    """在工作线程中执行耗时任务，通过队列把结果回传到 UI 线程。"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.q: "queue.Queue[tuple]" = queue.Queue()
        self.root.after(100, self._poll)

    def run(self, fn: Callable[[], object], on_done: Callable[[object], None],
            on_error: Callable[[Exception], None] | None = None):
        def worker():
            try:
                result = fn()
                self.q.put(("ok", result))
            except (PDFToolError, Exception) as e:  # noqa: B014 - 统一进 UI 提示
                self.q.put(("err", e))

        def on_ok(res):
            if on_done:
                on_done(res)

        def on_fail(e):
            if isinstance(e, PDFToolError):
                messagebox.showwarning(APP_TITLE, str(e))
            else:
                messagebox.showerror(APP_TITLE, f"操作失败:{e}")
                _append_error_log("".join(
                    traceback.format_exception(type(e), e, e.__traceback__)))
            if on_error:
                on_error(e)

        self.on_ok = on_ok
        self.on_fail = on_fail
        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "ok":
                    self.on_ok(payload)
                else:
                    self.on_fail(payload)
        except queue.Empty:
            pass
        self.root.after(120, self._poll)


# ------------------------------------------------------------------ 通用控件

def _allowed_exts(patterns) -> set:
    """从 filetypes 模式里提取小写扩展名集合，如 {'*.pdf'} → {'.pdf'}。"""
    exts = set()
    for _, pats in patterns:
        for pat in pats.replace(";", " ").split():
            if pat.startswith("*."):
                exts.add(pat[1:].lower())
    return exts


class FileList(ttk.Frame):
    """多文件列表（带增删、上移、下移、清空），用于合并/图片合成。"""

    def __init__(self, master, title: str, patterns=(("PDF 文件", "*.pdf"),)):
        super().__init__(master)
        self.patterns = patterns
        self.exts = _allowed_exts(patterns)

        self.head = ttk.Frame(self)
        self.head.pack(fill="x")
        ttk.Label(self.head, text=title, style="Field.TLabel").pack(side="left")
        for text, cmd in (("+ 添加", self.add), ("移除", self.remove),
                          ("上移", lambda: self.move(-1)),
                          ("下移", lambda: self.move(1)),
                          ("清空", self.clear)):
            ttk.Button(self.head, text=text, width=7, padding=(4, 2), command=cmd,
                       style="Ghost.TButton").pack(side="right", padx=2)

        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(self.body, activestyle="dotbox", font=FONT,
                                  selectmode="extended",
                                  highlightthickness=1,
                                  highlightbackground="#c7d0dd")
        sb = ttk.Scrollbar(self.body, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._register_drop()

    # ---- 文件拖拽 -------------------------------------------------------
    def _register_drop(self):
        if not _DND_AVAILABLE:
            return
        for w in (self, self.head, self.body, self.listbox):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        try:
            self.listbox.dnd_bind(
                "<<DragEnter>>",
                lambda e: self.listbox.configure(highlightbackground=ACCENT))
            self.listbox.dnd_bind(
                "<<DragLeave>>",
                lambda e: self.listbox.configure(highlightbackground="#c7d0dd"))
        except Exception:
            pass

    def _on_drop(self, event):
        paths = [str(p) for p in self.tk.splitlist(event.data)]
        added = self.add_paths(paths)
        if added == 0 and paths:
            messagebox.showwarning(
                APP_TITLE, "没有可接受的文件类型（需要：" +
                "、".join(sorted(self.exts)) + "）")

    def add_paths(self, paths) -> int:
        """追加文件路径（按扩展名过滤），返回实际添加数量。"""
        added = 0
        for p in paths:
            p = str(p).strip("{}")
            if os.path.splitext(p)[1].lower() in self.exts:
                self.listbox.insert("end", p)
                added += 1
        return added

    def add(self):
        # self.patterns 本身就是 (名称, 模式) 元组序列，可直接用作 filetypes
        paths = filedialog.askopenfilenames(
            title="选择文件",
            filetypes=list(self.patterns) + [("所有文件", "*.*")])
        for p in paths:
            self.listbox.insert("end", p)

    def remove(self):
        for i in reversed(self.listbox.curselection()):
            self.listbox.delete(i)

    def move(self, delta: int):
        sel = list(self.listbox.curselection())
        if not sel:
            return
        rng = sel if delta > 0 else list(reversed(sel))
        for i in rng:
            j = i + delta
            if 0 <= j < self.listbox.size():
                text = self.listbox.get(i)
                self.listbox.delete(i)
                self.listbox.insert(j, text)
                self.listbox.selection_set(j)

    def clear(self):
        self.listbox.delete(0, "end")

    def get(self) -> List[str]:
        return list(self.listbox.get(0, "end"))


class OutputRow(ttk.Frame):
    """统一的“输出位置”行：文本框 + 浏览按钮。"""

    def __init__(self, master, default_dir: str = ""):
        super().__init__(master)
        self.var = tk.StringVar(value=default_dir)
        ttk.Label(self, text="输出位置", style="Field.TLabel").pack(
            side="left", anchor="n", padx=(0, 8), pady=3)
        inner = ttk.Frame(self)
        inner.pack(side="left", fill="x", expand=True)
        ttk.Entry(inner, textvariable=self.var).pack(
            side="left", fill="x", expand=True)
        ttk.Button(inner, text="浏览…", width=8, command=self._browse,
                   style="Ghost.TButton").pack(side="left", padx=(6, 0))

    def _browse(self):
        d = filedialog.askdirectory(title="选择输出文件夹")
        if d:
            self.var.set(d)

    def value(self) -> str:
        return self.var.get().strip()


# ------------------------------------------------------------------ 功能面板基类

class FunctionPanel(ttk.Frame):
    """所有功能面板的公共骨架：标题/说明/选项区/运行按钮/状态栏。"""

    func_name = ""

    def __init__(self, master):
        super().__init__(master, padding=(18, 12))
        # master 是容器 Frame，真正的 App 实例要沿窗口层级向上找
        self.app = master.winfo_toplevel()
        self._build()

    # 子类实现的钩子 -----------------------------------------------------
    def build_ui(self, area: ttk.Frame):
        raise NotImplementedError

    def do_run(self):
        """读取参数并调用 core；在后台线程中执行。"""

    # 公共结构 -----------------------------------------------------------
    def _build(self):
        head = ttk.Frame(self, style="Head.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text=self.func_name, style="Title.TLabel").pack(anchor="w")
        desc = getattr(self, "description", "")
        if desc:
            ttk.Label(head, text=desc, style="Desc.TLabel").pack(
                anchor="w", pady=(2, 4))

        card = ttk.Frame(self, style="Card.TFrame")
        card.pack(fill="both", expand=True, pady=(10, 6))

        options = ttk.Frame(card, style="Card.TFrame", padding=16)
        options.pack(fill="both", expand=True)
        self.build_ui(options)

        foot = ttk.Frame(self, style="Foot.TFrame")
        foot.pack(fill="x", side="bottom", pady=(8, 0))
        # tk.Button 而非 ttk：vista 主题不支持 ttk.Button 的背景色定制
        self.run_btn = tk.Button(
            foot, text="开始处理 ▶", font=FONT_BOLD,
            bg=ACCENT, fg="white", activebackground="#1d4ed8",
            activeforeground="white", disabledforeground="#c7d7f7",
            relief="flat", cursor="hand2", padx=18, pady=7,
            command=self.start)
        self.run_btn.pack(side="right")
        self.status_var = tk.StringVar(value="")
        ttk.Label(foot, textvariable=self.status_var,
                  style="Status.TLabel").pack(side="left", padx=6)

        self._setup_panel_drop()

    # ---- 文件拖拽 -------------------------------------------------------
    def enable_file_drop(self, widget, handler):
        """把 widget 注册为文件拖放目标；tkinterdnd2 不可用时静默跳过。"""
        if not _DND_AVAILABLE:
            return
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", handler)
        except Exception:
            pass

    def _setup_panel_drop(self):
        """整个面板作为拖放区：多文件面板入列表，单文件面板填入源文件框。"""
        if not _DND_AVAILABLE:
            return

        def on_drop(event):
            paths = [str(p) for p in self.winfo_toplevel().tk.splitlist(event.data)]
            if getattr(self, "files", None) is not None:
                self.files._on_drop(event)
            elif hasattr(self, "file_var"):
                for p in paths:
                    if p.lower().endswith(".pdf"):
                        self.file_var.set(p)
                        break

        self.enable_file_drop(self, on_drop)

    # 通用小部件工厂 ------------------------------------------------------
    def make_file_row(self, area, label: str, var: tk.StringVar,
                      save: bool = False, patterns=(("PDF 文件", "*.pdf"),),
                      must_exist: bool = True):
        row = ttk.Frame(area)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="Field.TLabel").pack(
            side="left", anchor="n", padx=(0, 8), pady=3)
        inner = ttk.Frame(row)
        inner.pack(side="left", fill="x", expand=True)
        entry = ttk.Entry(inner, textvariable=var)
        entry.pack(side="left", fill="x", expand=True)
        ttk.Label(inner, text="  可拖入文件", style="Hint.TLabel").pack(
            side="left", padx=(6, 0))

        def on_drop(event):
            paths = [str(p) for p in self.winfo_toplevel().tk.splitlist(event.data)]
            exts = _allowed_exts(patterns)
            for p in paths:
                if not exts or os.path.splitext(p)[1].lower() in exts:
                    var.set(p)
                    break

        self.enable_file_drop(entry, on_drop)

        def browse():
            if save:
                p = filedialog.asksaveasfilename(defaultextension=".pdf",
                                                 filetypes=[("PDF 文件", "*.pdf")])
            else:
                if patterns[0][1].endswith("*.pdf"):
                    ft = [("PDF 文件", "*.pdf")]
                else:
                    ft = [patterns[0]]
                p = filedialog.askopenfilename(filetypes=ft + [("所有文件", "*.*")])
            if p:
                var.set(p)

        ttk.Button(inner, text="浏览…", width=8, command=browse,
                   style="Ghost.TButton").pack(side="left", padx=(6, 0))
        return row

    def make_combo_row(self, area, label: str, values: Sequence[str],
                       default: str, width: int = 16) -> tuple[ttk.Frame, ttk.Combobox]:
        """创建下拉行，返回 (行容器, 下拉框)。需要读值用 cb.get()，取索引用 cb.current()。

        不使用外部 StringVar：局部 StringVar 被回收后值会丢失（read-only 下拉框
        读回空串），值直接存在控件内部最可靠。
        """
        row = ttk.Frame(area)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="Field.TLabel").pack(
            side="left", anchor="w", padx=(0, 8))
        cb = ttk.Combobox(row, values=list(values),
                          state="readonly", width=width)
        cb.set(default)
        cb.pack(side="left")
        return row, cb

    def make_entry_row(self, area, label: str, default: str = "",
                       show: str = "", width: int = 24, hint: str = ""):
        var = tk.StringVar(value=default)
        row = ttk.Frame(area)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="Field.TLabel").pack(
            side="left", anchor="w", padx=(0, 8))
        ttk.Entry(row, textvariable=var, width=width, show=show).pack(side="left")
        if hint:
            ttk.Label(row, text=hint, style="Hint.TLabel").pack(side="left", padx=8)
        return row, var

    def make_check(self, area, label: str, default: bool = False):
        var = tk.BooleanVar(value=default)
        ttk.Checkbutton(area, text=label, variable=var).pack(
            anchor="w", pady=2)
        return var

    def progress_cb(self, label: str = "正在处理"):
        def cb(done, total):
            self.status_var.set(f"{label}… {done}/{total}")
        return cb

    def start(self):
        self.run_btn.config(state="disabled", text="处理中…")
        self.status_var.set("正在处理…")

        def done(result):
            self.run_btn.config(state="normal", text="开始处理 ▶")
            self.on_done(result)

        def fail(e):
            self.run_btn.config(state="normal", text="开始处理 ▶")
            if isinstance(e, PDFToolError):
                self.status_var.set("")
                messagebox.showwarning(APP_TITLE, str(e))
            else:
                self.status_var.set("失败")
                messagebox.showerror(APP_TITLE, f"操作失败:{e}")
                _append_error_log("".join(
                    traceback.format_exception(type(e), e, e.__traceback__)))

        try:
            pre = self.prepare()
        except PDFToolError as e:
            self.run_btn.config(state="normal", text="开始处理 ▶")
            self.status_var.set("")
            messagebox.showwarning(APP_TITLE, str(e))
            return
        except Exception as e:      # 参数解析等意外错误也要可见
            self.run_btn.config(state="normal", text="开始处理 ▶")
            self.status_var.set("")
            messagebox.showerror(APP_TITLE, f"无法开始处理：{e}")
            return
        self.app.runner.run(pre, done, fail)

    def prepare(self) -> Callable[[], object]:
        """子类返回一个无参函数，将在工作线程中执行。"""
        raise NotImplementedError

    def on_done(self, result):
        self.status_var.set("完成 ✔")
        if isinstance(result, (list, tuple)):
            first = str(result[0]) if result else ""
            extra = f"（共 {len(result)} 个输出）" if len(result) > 1 else ""
        else:
            first = str(result) if isinstance(result, str) else ""
            extra = ""
        if not first:
            return
        if messagebox.askyesno(APP_TITLE,
                               f"处理完成{extra}！\n{first}\n\n"
                               "打开所在文件夹并定位该文件？"):
            _open_folder(first)


def _open_folder(path: str):
    """在资源管理器中定位文件（选中高亮）；传入文件夹则直接打开。"""
    if not path:
        return
    target = os.path.normpath(path)
    try:
        if os.path.isfile(target):
            subprocess.Popen('explorer /select,"%s"' % target)
        elif os.path.isdir(target):
            subprocess.Popen('explorer "%s"' % target)
    except Exception:
        pass


def _append_error_log(detail: str) -> str:
    """把异常详情追加到用户目录下的日志文件，返回日志路径（失败返回空串）。

    窗口版 exe 没有控制台（sys.stderr 为 None），不能用 print_exc。
    """
    log_path = os.path.join(os.path.expanduser("~"), "PDF工具箱_错误日志.txt")
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n{detail}\n")
        return log_path
    except OSError:
        return ""


def _safe_int(value, default: int, what: str) -> int:
    """把输入框内容安全转为整数，非法时抛出可展示的业务错误。"""
    try:
        return int(str(value).strip() or default)
    except (TypeError, ValueError):
        raise PDFToolError(f"“{value}”不是有效的{what}，请填写整数")


# ------------------------------------------------------------------ 各功能面板

def default_dir_of(path: str) -> str:
    return os.path.dirname(os.path.abspath(path)) if path else ""


class MergePanel(FunctionPanel):
    func_name = "合并 PDF"
    description = "将多个 PDF 按列表顺序合并为一个文件"

    def build_ui(self, area):
        self.files = FileList(area, "待合并文件列表（顺序即合并顺序，支持拖入）")
        self.files.pack(fill="both", expand=True)
        _, self.name_var = self.make_entry_row(area, "输出文件名:", "merged.pdf")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        files = self.files.get()
        outdir = self.out.value() or default_dir_of(files[0]) if files else self.out.value()
        name = self.name_var.get().strip() or "merged.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        dest = os.path.join(outdir, name)
        progc = self.progress_cb("合并中")

        def job():
            core.merge_pdfs(files, dest, progc)
            return dest
        return job

    def on_done(self, result):
        self.status_var.set("完成 ✔")
        if messagebox.askyesno(APP_TITLE, f"合并完成！\n{result}\n\n打开所在文件夹并定位该文件？"):
            _open_folder(result)


class SplitPanel(FunctionPanel):
    func_name = "拆分 PDF"
    description = "按区间 / 每 N 页 / 单页三种方式拆分文档"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        modes = ["按自定义区间拆分", "每 N 页拆分", "每页拆分为单独文件"]
        _, self.mode_cb = self.make_combo_row(area, "拆分方式", modes, modes[0], 20)
        _, self.arg_var = self.make_entry_row(
            area, "区间 / N 值:", "", width=28,
            hint='如 “1-3,4-6,7”；每 N 页填数字即可')
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        mode_idx = ["ranges", "every", "single"][
            max(self.mode_cb.current(), 0)]
        outdir = self.out.value() or default_dir_of(src)
        arg = self.arg_var.get()
        progc = self.progress_cb("拆分中")

        def job():
            return core.split_pdf(src, mode_idx, arg, outdir, progc)
        return job


class ExtractPanel(FunctionPanel):
    func_name = "提取页面"
    description = "抽取指定页面生成新的 PDF"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.pages_var = self.make_entry_row(
            area, "页码范围:", "", width=28, hint="例：1-3,5,8-10 或 all / odd / even")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        pages = self.pages_var.get()
        dest = os.path.join(outdir, f"{base}_提取.pdf")

        def job():
            info = core.get_info(src)
            parsed = core.parse_pages(pages, info.page_count)  # 提前校验给出友好提示
            path = core.extract_pages(src, pages, dest)
            return [path, f"已提取 {len(parsed)} 页"]
        return job

    def on_done(self, result):
        path, note = result
        self.status_var.set("完成 ✔")
        if messagebox.askyesno(APP_TITLE, f"{note}！\n{path}\n\n打开所在文件夹并定位该文件？"):
            _open_folder(path)


class DeletePanel(ExtractPanel):
    func_name = "删除页面"
    description = "从文档中删除指定页面并另存"

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        pages = self.pages_var.get()
        dest = os.path.join(outdir, f"{base}_删除后.pdf")

        def job():
            info = core.get_info(src)
            n = len(core.parse_pages(pages, info.page_count))
            path = core.delete_pages(src, pages, dest)
            return [path, f"已删除 {n} 页"]
        return job


class RotatePanel(FunctionPanel):
    func_name = "旋转页面"
    description = "顺时针旋转指定页面"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.angle_cb = self.make_combo_row(area, "旋转角度",
                                               ["90", "180", "270"], "90", 8)
        _, self.pages_var = self.make_entry_row(
            area, "应用页面:", "all", width=28, hint="默认全部页面，可写 1-3,5")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        angle = _safe_int(self.angle_cb.get(), 90, "旋转角度")
        pages = self.pages_var.get()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_旋转{angle}.pdf")

        def job():
            return core.rotate_pages(src, pages, angle, dest)
        return job


class PdfToImgPanel(FunctionPanel):
    func_name = "PDF 转图片"
    description = "将每一页渲染导出为 PNG / JPG 图片"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.fmt_cb = self.make_combo_row(area, "图片格式", ["png", "jpg"],
                                             "png", 8)
        _, self.dpi_var = self.make_entry_row(area, "分辨率 DPI:", "150", width=8,
                                              hint="72=屏幕 / 150=清晰 / 300=印刷")
        _, self.pages_var = self.make_entry_row(area, "转换页面:", "all", width=20)
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        outdir = self.out.value() or default_dir_of(src)
        fmt = self.fmt_cb.get()
        dpi = _safe_int(self.dpi_var.get(), 150, "DPI 数值")
        pages = self.pages_var.get()
        if not (36 <= dpi <= 600):
            raise PDFToolError("DPI 请设置在 36~600 之间")
        progc = self.progress_cb("转换中")

        def job():
            return core.pdf_to_images(src, outdir, fmt, dpi, pages, progc)
        return job

    def on_done(self, result):
        self.status_var.set(f"完成 ✔ 共 {len(result)} 张")
        if messagebox.askyesno(APP_TITLE,
                               f"转换完成，共 {len(result)} 张图片。\n打开所在文件夹并定位第一张？"):
            _open_folder(result[0])


class ImgToPdfPanel(FunctionPanel):
    func_name = "图片转 PDF"
    description = "把多张图片合成一个 PDF 文档"

    def build_ui(self, area):
        self.files = FileList(area, "图片列表（支持拖入）",
                              patterns=[("图片文件",
                                         "*.jpg *.jpeg *.png *.bmp *.gif *.webp *.tif *.tiff *.jfif")])
        self.files.pack(fill="both", expand=True)
        fits = ["按图片尺寸自适应", "统一 A4 版面（等比居中）"]
        _, self.fit_cb = self.make_combo_row(area, "版面方式", fits, fits[0], 24)
        _, self.margin_var = self.make_entry_row(area, "页边距(pt):", "0", width=8,
                                                 hint="1 pt ≈ 0.35 mm")
        _, self.name_var = self.make_entry_row(area, "输出文件名:", "images.pdf")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        files = self.files.get()
        fit = "auto" if "自适应" in self.fit_cb.get() else "a4"
        try:
            margin = float(self.margin_var.get() or 0)
        except ValueError:
            margin = 0.0
        outdir = self.out.value() or default_dir_of(files[0]) if files else ""
        name = self.name_var.get().strip() or "images.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        dest = os.path.join(outdir, name)
        progc = self.progress_cb("合成中")

        def job():
            return core.images_to_pdf(files, dest, fit, margin, progc)
        return job

    def on_done(self, result):
        self.status_var.set("完成 ✔")
        if messagebox.askyesno(APP_TITLE, f"合成完成！\n{result}\n\n打开所在文件夹并定位该文件？"):
            _open_folder(result)


class TextPanel(FunctionPanel):
    func_name = "提取文本"
    description = "导出 PDF 全部文字内容为 TXT"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_全文.txt")
        progc = self.progress_cb("读取中")

        def job():
            return core.extract_text(src, dest, progc)
        return job

    def on_done(self, result):
        size_kb = os.path.getsize(result) / 1024
        self.status_var.set("完成 ✔")
        if messagebox.askyesno(APP_TITLE,
                               f"提取完成（约 {size_kb:.1f} KB）。\n打开所在文件夹并定位该文件？"):
            _open_folder(result)


class ImgExtractPanel(FunctionPanel):
    func_name = "提取图片"
    description = "批量导出 PDF 内嵌的原始图片"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.size_var = self.make_entry_row(
            area, "最小尺寸(px):", "100", width=8, hint="过滤图标等装饰性小图")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        outdir = self.out.value() or default_dir_of(src)
        min_size = max(1, _safe_int(self.size_var.get(), 100, "最小尺寸"))
        progc = self.progress_cb("扫描中")

        def job():
            return core.extract_images(src, outdir, min_size, progc)
        return job

    def on_done(self, result):
        self.status_var.set(f"完成 ✔ 共 {len(result)} 张")
        if result:
            if messagebox.askyesno(APP_TITLE,
                                   f"提取了 {len(result)} 张图片。\n打开所在文件夹并定位第一张？"):
                _open_folder(result[0])
        else:
            messagebox.showinfo(APP_TITLE, "未发现符合条件的内嵌图片")


class EncryptPanel(FunctionPanel):
    func_name = "PDF 加密"
    description = "用 AES-256 加密文档并可限制打印/复制权限"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.user_pw = self.make_entry_row(area, "打开密码:", show="•",
                                              hint="留空则可直接打开阅读")
        _, self.owner_pw = self.make_entry_row(area, "权限密码:", show="•")
        self.allow_print = self.make_check(area, "允许打印", True)
        self.allow_copy = self.make_check(area, "允许复制文字", False)
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_加密.pdf")
        up, op = self.user_pw.get(), self.owner_pw.get()

        def job():
            return core.encrypt_pdf(src, up, op, dest,
                                    self.allow_print.get(), self.allow_copy.get())
        return job


class DecryptPanel(FunctionPanel):
    func_name = "PDF 解密"
    description = "输入密码解除文档加密（请确保拥有合法权限）"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "加密 PDF 文件", self.file_var)
        _, self.pw = self.make_entry_row(area, "密码:", show="•")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_解密.pdf")
        pw = self.pw.get()

        def job():
            return core.decrypt_pdf(src, pw, dest)
        return job


class CompressPanel(FunctionPanel):
    func_name = "压缩优化"
    description = "清理冗余对象、压缩数据流，可选降采样大图"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        self.downsample = self.make_check(
            area, "重采样超过 144 DPI 的内嵌图片（更小但略损画质）")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_压缩.pdf")
        limit = 144 if self.downsample.get() else 0
        progc = self.progress_cb("压缩中")

        def job():
            before = os.path.getsize(src)
            core.compress_pdf(src, dest, limit, progc)
            after = os.path.getsize(dest)
            pct = (1 - after / before) * 100 if before else 0
            return [dest, f"压缩率 {pct:.1f}%（{_human(before)} → {_human(after)}）"]
        return job

    def on_done(self, result):
        path, note = result
        self.status_var.set("完成 ✔")
        if messagebox.askyesno(APP_TITLE,
                               f"压缩完成，{note}。\n\n打开所在文件夹并定位该文件？"):
            _open_folder(path)


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


class WatermarkPanel(FunctionPanel):
    func_name = "添加水印"
    description = "为整份文档平铺文字水印"

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.text_var = self.make_entry_row(area, "水印文字:", "机密文件",
                                               width=24, hint="支持中文")
        _, self.opa_var = self.make_entry_row(area, "不透明度 %:", "15", width=6)
        _, self.size_var = self.make_entry_row(area, "字号:", "48", width=6)
        angles = ["45", "30", "60", "90", "0"]
        _, self.angle_cb = self.make_combo_row(area, "倾斜角度", angles, "45", 6)
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_水印.pdf")
        text = self.text_var.get()
        if not text.strip():
            raise PDFToolError("请输入水印文字")
        opacity = min(max(_safe_int(self.opa_var.get(), 15, "不透明度"), 1), 100) / 100.0
        size = _safe_int(self.size_var.get(), 48, "字号")
        angle = _safe_int(self.angle_cb.get(), 45, "倾斜角度")
        progc = self.progress_cb("添加水印")

        def job():
            return core.add_watermark(src, text, dest, opacity, size, angle,
                                      progress=progc)
        return job


class PageNumPanel(FunctionPanel):
    func_name = "添加页码"
    description = "在页面上添加形如 “1 / 10” 的页码标签"

    POSITIONS = ["bottom-center 底部居中", "bottom-right 底部右下",
                 "bottom-left 底部左下", "top-center 顶部居中",
                 "top-left 顶部左上", "top-right 顶部右上"]

    def build_ui(self, area):
        self.file_var = tk.StringVar()
        self.make_file_row(area, "源 PDF 文件", self.file_var)
        _, self.pos_cb = self.make_combo_row(area, "页码位置", self.POSITIONS,
                                             self.POSITIONS[0], 22)
        _, self.start_var = self.make_entry_row(area, "起始页码:", "1", width=6)
        _, self.fmt_var = self.make_entry_row(area, "格式模板:",
                                              "{n} / {total}", width=18,
                                              hint="{n}=当前页 {total}=总页数")
        self.out = OutputRow(area)
        self.out.pack(fill="x", pady=(8, 0))

    def prepare(self):
        src = self.file_var.get().strip()
        base = os.path.splitext(os.path.basename(src))[0]
        outdir = self.out.value() or default_dir_of(src)
        dest = os.path.join(outdir, f"{base}_页码.pdf")
        pos_key = self.POSITIONS[max(self.pos_cb.current(), 0)].split()[0]
        start = _safe_int(self.start_var.get(), 1, "起始页码")
        fmt = self.fmt_var.get() or "{n} / {total}"
        progc = self.progress_cb("添加页码")

        def job():
            return core.add_page_numbers(src, dest, pos_key, start, fmt,
                                         progress=progc)
        return job


# ------------------------------------------------------------------ 主窗口

NAV_GROUPS = [
    ("页面操作", "#2563eb", [
        (MergePanel, "合并 PDF"),
        (SplitPanel, "拆分 PDF"),
        (ExtractPanel, "提取页面"),
        (DeletePanel, "删除页面"),
        (RotatePanel, "旋转页面"),
    ]),
    ("格式转换", "#0d9488", [
        (PdfToImgPanel, "PDF 转图片"),
        (ImgToPdfPanel, "图片转 PDF"),
        (TextPanel, "提取文本"),
        (ImgExtractPanel, "提取图片"),
    ]),

    ("安全与优化", "#7c3aed", [
        (EncryptPanel, "PDF 加密"),
        (DecryptPanel, "PDF 解密"),
        (CompressPanel, "压缩优化"),
        (WatermarkPanel, "添加水印"),
        (PageNumPanel, "添加页码"),
    ]),
]


# 根窗口基类：优先用支持拖拽的 TkinterDnD.Tk，tkdnd 不可用时退回普通 Tk
if _DND_AVAILABLE:
    class _AppBase(TkinterDnD.Tk):
        pass
else:
    class _AppBase(tk.Tk):
        pass


class App(_AppBase):
    def __init__(self):
        try:
            super().__init__()
        except tk.TclError:
            # tkdnd 扩展加载失败（如二进制缺失）时退回普通 Tk，保证可用性
            tk.Tk.__init__(self)
        self.title(APP_TITLE)
        self._set_app_icon()
        self.geometry("940x730")
        self.minsize(860, 700)
        self.configure(bg=BG)
        self.runner = TaskRunner(self)
        self.panels: dict[str, FunctionPanel] = {}
        self.nav_buttons: List[tk.Button] = []

        self._style()
        self._layout()
        self.select_nav(0)

    def _set_app_icon(self):
        """让源码窗口和打包后的窗口标题栏统一使用应用图标。"""
        icon_path = resource_path(ICON_RELATIVE_PATH)
        try:
            self.iconbitmap(default=icon_path)
        except (tk.TclError, OSError):
            # 非 Windows 环境或资源缺失时不影响主程序启动。
            pass

    def report_callback_exception(self, exc, val, tb):
        """Tk 回调里未捕获异常的兜底：弹窗提示并写入日志，绝不静默失败。"""
        detail = "".join(traceback.format_exception(exc, val, tb))
        log_path = os.path.join(os.path.expanduser("~"),
                                "PDF工具箱_错误日志.txt")
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}]\n{detail}\n")
        except OSError:
            log_path = ""
        messagebox.showerror(
            APP_TITLE,
            f"发生未处理的错误：\n{val}\n\n"
            + (f"详情已记录到：\n{log_path}" if log_path else "（日志写入失败）"))

    # --- 样式 -------------------------------------------------------------
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass

        st.configure(".", font=FONT, background=BG)
        st.configure("TNotebook.Tab", padding=(14, 6))
        st.configure("TButton", padding=(10, 4))
        st.configure("Accent.TButton", font=FONT_BOLD, foreground="white",
                     background=ACCENT, padding=(16, 6))
        st.map("Accent.TButton",
               background=[("disabled", "#93b4f5"), ("active", "#1d4ed8")],
               foreground=[("disabled", "#eef2ff")])
        st.configure("Ghost.TButton", background=PANEL_BG)
        st.configure("Title.TLabel", font=FONT_TITLE, foreground="#0f172a",
                     background=PANEL_BG)
        st.configure("Desc.TLabel", font=FONT_SMALL, foreground="#64748b",
                     background=PANEL_BG)
        st.configure("Field.TLabel", font=FONT_BOLD, foreground="#334155",
                     background=PANEL_BG)
        st.configure("Hint.TLabel", font=FONT_SMALL, foreground="#94a3b8",
                     background=PANEL_BG)
        st.configure("Status.TLabel", foreground="#0d9488", background=PANEL_BG)
        st.configure("Head.TFrame", background=PANEL_BG)
        st.configure("Card.TFrame", background=PANEL_BG,
                     relief="solid", borderwidth=0)
        st.configure("Foot.TFrame", background=PANEL_BG)

    # --- 布局 ---------------------------------------------------------------
    def _layout(self):
        sidebar = tk.Canvas(self, width=208, bg=SIDEBAR_BG,
                            highlightthickness=0)
        sidebar.pack(side="left", fill="y")

        brand = tk.Label(sidebar, text=f"{APP_TITLE}", font=(
            "Microsoft YaHei UI", 13, "bold"), bg=SIDEBAR_BG, fg="white",
            anchor="w", padx=16, pady=10)
        brand.pack(fill="x")

        ver = tk.Label(sidebar, text=f"v{VERSION} · 本地离线 · 无需注册",
                       font=("Microsoft YaHei UI", 8), bg=SIDEBAR_BG,
                       fg=SIDEBAR_FG, anchor="w", padx=18)
        ver.pack(fill="x")

        self.nav_frame = tk.Frame(sidebar, bg=SIDEBAR_BG)
        self.nav_frame.pack(fill="both", expand=True, pady=(10, 0))

        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True)
        self.container = ttk.Frame(right, style="Card.TFrame", padding=14)
        self.container.pack(fill="both", expand=True)

        self.statusbar = tk.Label(right, text="就绪 · 所有处理均在本地完成，不上传任何文件",
                                  font=("Microsoft YaHei UI", 8),
                                  bg="#e2e8f0", fg="#64748b", anchor="w",
                                  padx=10, pady=3)
        self.statusbar.pack(side="bottom", fill="x")

        # 生成左侧导航：每个功能组使用独立色块（组标题色点 + 按钮左侧色条）
        flat_index = 0
        for group, color, items in NAV_GROUPS:
            header = tk.Frame(self.nav_frame, bg=SIDEBAR_BG)
            header.pack(fill="x", padx=14, pady=(8, 2))
            dot = tk.Frame(header, width=9, height=9, bg=color)
            dot.pack(side="left", padx=(2, 7))
            dot.pack_propagate(False)
            tk.Label(header, text=group, font=(
                "Microsoft YaHei UI", 9, "bold"), bg=SIDEBAR_BG, fg=color,
                anchor="w").pack(side="left")

            for panel_cls, caption in items:
                row = tk.Frame(self.nav_frame, bg=SIDEBAR_BG)
                row.pack(fill="x", padx=8)
                strip = tk.Frame(row, width=3, bg=SIDEBAR_BG)
                strip.pack(side="left", fill="y", pady=3)
                strip.pack_propagate(False)
                btn = tk.Button(
                    row, text="  " + caption, font=FONT, anchor="w",
                    bd=0, relief="flat", cursor="hand2",
                    bg=SIDEBAR_BG, fg=SIDEBAR_FG,
                    activebackground="#334155", activeforeground="white",
                    command=lambda i=flat_index: self.select_nav(i))
                btn.pack(side="left", fill="x", expand=True, ipady=3)
                btn.strip = strip
                btn.group_color = color
                btn.nav_active = False
                btn.bind("<Enter>",
                         lambda e, b=btn: _nav_hover(b, True))
                btn.bind("<Leave>",
                         lambda e, b=btn: _nav_hover(b, False))
                self.nav_buttons.append(btn)
                flat_index += 1

    def select_nav(self, index: int):
        panel_cls = [cls for _, _, items in NAV_GROUPS for cls, _ in items][index]
        key = panel_cls.func_name
        for b in self.nav_buttons:
            b.nav_active = False
            b.configure(bg=SIDEBAR_BG, fg=SIDEBAR_FG, font=FONT,
                        activebackground="#334155",
                        activeforeground="white")
            b.strip.configure(bg=SIDEBAR_BG)
        cur = self.nav_buttons[index]
        cur.nav_active = True
        cur.configure(bg=cur.group_color, fg="white", font=FONT_BOLD,
                      activebackground=cur.group_color,
                      activeforeground="white")
        cur.strip.configure(bg="white")

        if key not in self.panels:
            panel = panel_cls(self.container)
            self.panels[key] = panel
        panel = self.panels[key]
        panel.configure(style="Card.TFrame")
        panel.pack(fill="both", expand=True)
        for other in self.panels.values():
            if other is not panel:
                other.pack_forget()


def _nav_hover(btn: tk.Button, entering: bool):
    """悬停高亮；选中项保持组色不变。"""
    if btn.nav_active:
        return
    if entering:
        btn.configure(bg="#2f3b4e", fg="white")
    else:
        btn.configure(bg=SIDEBAR_BG, fg=SIDEBAR_FG)


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
