# -*- coding: utf-8 -*-
"""按钮有效性审计：遍历所有面板的全部按钮，验证命令绑定与可执行性。

不弹出任何对话框（无头执行）：
- 每个按钮的 command 必须已绑定；
- FileList 的移除/上移/下移/清空实际执行并检查列表变化；
- “添加文件”的 filetypes 参数必须是合法的 (名称, 模式) 二元组序列
  （修复前是裸字符串，点击即抛 Tcl 异常且被静默吞掉）；
- 数字输入框的非法值必须抛出友好的 PDFToolError，而不是静默崩溃。
"""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))

import tkinter as tk
from tkinter import ttk

import main as m
from core import PDFToolError

ok, bad = [], []


def check(name, cond, extra=""):
    (ok if cond else bad).append(name)
    print(("  [通过] " if cond else "  [失败] ") + name + (f"  {extra}" if extra and not cond else ""))


def all_buttons(widget):
    for w in widget.winfo_children():
        if isinstance(w, (ttk.Button, tk.Button)):
            yield w
        yield from all_buttons(w)


def main():
    # 无头执行：拦截所有弹窗（拖入不支持类型的警告等），记录调用供断言
    shown = []
    from tkinter import messagebox as _mb
    class _FakeMB:
        def __getattr__(self, name):
            def rec(*a, **k):
                shown.append(name)
                return "ok"
            return rec
    m.messagebox = _FakeMB()

    app = m.App()
    app.withdraw()
    app.update_idletasks()

    # 1. 遍历 14 个面板，收集全部按钮
    panel_classes = [cls for _, _, items in m.NAV_GROUPS for cls, _ in items]
    check("共 14 个功能面板", len(panel_classes) == 14, str(len(panel_classes)))

    unbound = []
    total_buttons = 0
    for i, cls in enumerate(panel_classes):
        app.select_nav(i)
        app.update_idletasks()
        panel = app.panels[cls.func_name]
        for b in all_buttons(panel):
            total_buttons += 1
            cmd = None
            try:
                cmd = b.cget("command")
            except Exception:
                pass
            if isinstance(b, tk.Button):
                # 经典 tk.Button：command 为回调对象
                if cmd in ("", None):
                    unbound.append((cls.func_name, str(b.cget("text"))))
            else:
                # ttk.Button：command 为字符串形式的 Tcl 命令名
                if not cmd or cmd == "":
                    unbound.append((cls.func_name, str(b.cget("text"))))
        # nav 按钮属性齐全
    for b in app.nav_buttons:
        if not b.group_color or b.strip is None or b.cget("command") in ("", None):
            unbound.append(("侧栏导航", str(b.cget("text"))))

    check(f"全部 {total_buttons} 个面板按钮命令已绑定", not unbound, str(unbound))
    check("侧栏 14 个导航按钮", len(app.nav_buttons) == 14, str(len(app.nav_buttons)))

    colors = {b.group_color for b in app.nav_buttons}
    check("三个功能组使用三种不同色块", len(colors) == 3, str(colors))

    # 2. FileList 命令实际执行（合并面板）
    app.select_nav(0)
    app.update_idletasks()
    fl = app.panels["合并 PDF"].files
    fl.listbox.insert("end", "D:/x/1.pdf", "D:/x/2.pdf", "D:/x/3.pdf")
    fl.move(-1)     # 选中为空，不应异常
    fl.listbox.selection_set(2)
    fl.move(-1)     # 第3项上移
    got = fl.get()
    check("上移按钮", got[1] == "D:/x/3.pdf", str(got))
    fl.move(1)
    got = fl.get()
    check("下移按钮", got[2] == "D:/x/3.pdf", str(got))
    fl.listbox.selection_clear(0, "end")
    fl.listbox.selection_set(0)
    fl.remove()
    check("移除按钮", fl.get() == ["D:/x/2.pdf", "D:/x/3.pdf"], str(fl.get()))
    fl.clear()
    check("清空按钮", fl.get() == [])

    # 3. “添加文件”的 filetypes 格式合法性（原 bug 点）
    for panel_key in ("合并 PDF", "图片转 PDF"):
        fl = app.panels[panel_key].files
        fts = list(fl.patterns) + [("所有文件", "*.*")]
        valid = all(isinstance(t, tuple) and len(t) == 2
                    and all(isinstance(x, str) and x for x in t) for t in fts)
        check(f"“添加文件”filetypes 合法（{panel_key}）", valid, str(fts))

    # 4. 数字输入校验：非法值必须抛 PDFToolError（界面会弹出提示而非静默）
    from core import parse_pages
    try:
        _ = parse_pages("abc", 5)
        check("页码范围非法值被拒绝", False)
    except PDFToolError:
        check("页码范围非法值被拒绝", True)

    app.select_nav(6)   # PDF 转图片
    app.update_idletasks()
    p = app.panels["PDF 转图片"]
    p.file_var.set(os.path.join("x.pdf"))
    p.dpi_var.set("abc")
    try:
        p.prepare()
        check("DPI 非法值被拒绝", False)
    except PDFToolError:
        check("DPI 非法值被拒绝", True)
    p.dpi_var.set("700")
    try:
        p.prepare()
        check("DPI 超范围被拒绝", False)
    except PDFToolError:
        check("DPI 超范围被拒绝", True)

    app.select_nav(13)  # 添加页码
    app.update_idletasks()
    p = app.panels["添加页码"]
    p.file_var.set("x.pdf")
    p.start_var.set("abc")
    try:
        p.prepare()
        check("起始页码非法值被拒绝", False)
    except PDFToolError:
        check("起始页码非法值被拒绝", True)

    app.select_nav(12)  # 添加水印
    app.update_idletasks()
    p = app.panels["添加水印"]
    p.file_var.set("x.pdf")
    p.text_var.set("  ")
    try:
        p.prepare()
        check("空水印文字被拒绝", False)
    except PDFToolError:
        check("空水印文字被拒绝", True)

    # 5. 每个面板的 prepare()（“开始处理”读参阶段）必须可执行，
    #    只允许抛出 PDFToolError（业务校验），不允许 AttributeError 等程序错误
    prep_fail = []
    for i, cls in enumerate(panel_classes):
        app.select_nav(i)
        app.update_idletasks()
        p = app.panels[cls.func_name]
        if hasattr(p, "file_var"):
            p.file_var.set("sample.pdf")
        if hasattr(p, "pages_var") and not p.pages_var.get():
            p.pages_var.set("all")
        if hasattr(p, "pw"):
            p.pw.set("123456")
        try:
            p.prepare()
        except PDFToolError:
            pass          # 友好的业务校验，允许
        except Exception as e:
            prep_fail.append((cls.func_name, repr(e)))
    check("全部 14 个面板 prepare() 无程序错误", not prep_fail, str(prep_fail))

    # 6. 回归：“开始处理”崩溃 bug —— 面板的 app 必须指向真正的 App（有 runner）
    check("每个面板的 self.app 都能访问 runner（回归 1.0.0 崩溃）",
          all(app.panels[cls.func_name].app is app for cls in panel_classes))

    # 7. 拖拽功能
    check("tkinterdnd2 已集成", m._DND_AVAILABLE)
    app.select_nav(0)
    app.update_idletasks()
    fl = app.panels["合并 PDF"].files
    fl.clear()
    n = fl.add_paths(["C:/a.pdf", "C:/b.txt", "C:/c.PDF"])
    check("拖入路径按扩展名过滤（大小写不敏感）",
          n == 2 and fl.get() == ["C:/a.pdf", "C:/c.PDF"], str(fl.get()))
    fl.clear()
    ev = types.SimpleNamespace(data="{C:/dir with space/x.pdf} C:/y.pdf")
    fl._on_drop(ev)
    check("拖放事件解析（含空格的带大括号路径）",
          fl.get() == ["C:/dir with space/x.pdf", "C:/y.pdf"], str(fl.get()))
    fl.clear()
    shown.clear()
    ev = types.SimpleNamespace(data="C:/note.txt")
    fl._on_drop(ev)
    check("拖入不支持的类型被拒绝", fl.get() == [])
    check("拒绝时弹出提示而非静默", "showwarning" in shown, str(shown))

    # 8. 全局异常兜底已覆盖默认实现
    check("report_callback_exception 已覆写",
          "App" in m.App.report_callback_exception.__qualname__)

    app.destroy()
    print("\n" + "=" * 52)
    print(f"通过 {len(ok)} 项，失败 {len(bad)} 项")
    if bad:
        for f in bad:
            print("  ✘", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
