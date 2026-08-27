# -*- coding: utf-8 -*-
"""PDF 工具箱 —— 核心功能模块

基于 PyMuPDF(pymupdf) 实现的全部 PDF 处理逻辑，与界面解耦，
便于单独测试与维护。
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable, List, Sequence

try:
    import pymupdf            # PyMuPDF >= 1.24
except ImportError:           # 兼容旧版本的导入名
    import fitz as pymupdf


class PDFToolError(Exception):
    """业务层错误，界面可直接展示给用户。"""


# ---------------------------------------------------------------- 页码解析

def parse_pages(spec: str, total: int) -> List[int]:
    """把 "1-3,5,8-10" 这类页码描述解析为有序、去重、合法的 0 基页号列表。

    支持关键字：all（全部）、odd（奇数页）、even（偶数页）。
    """
    spec = (spec or "").strip().lower()
    if not spec:
        raise PDFToolError("请填写页码范围，例如：1-3,5 或 all / odd / even")

    pages: set[int] = set()
    if spec == "all":
        pages = set(range(1, total + 1))
    elif spec == "odd":
        pages = set(range(1, total + 1, 2))
    elif spec == "even":
        pages = set(range(2, total + 1, 2))
    else:
        for part in spec.replace("，", ",").split(","):
            part = part.strip()
            if not part:
                continue
            m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
            if m:
                a, b = int(m.group(1)), int(m.group(2))
                start, end = min(a, b), max(a, b)
            elif part.isdigit():
                start = end = int(part)
            else:
                raise PDFToolError(f"无法识别的页码片段：“{part}”")
            if start < 1:
                raise PDFToolError("页码从 1 开始")
            if start > total:
                raise PDFToolError(f"页码 {start} 超出文档总页数 {total}")
            for p in range(start, min(end, total) + 1):
                pages.add(p)

    result = sorted(pages)
    if not result:
        raise PDFToolError("没有可用的页面")
    return [p - 1 for p in result]


def check_pdf(path: str) -> None:
    if not os.path.isfile(path):
        raise PDFToolError(f"文件不存在：{path}")


def open_pdf(path: str, password: str | None = None) -> "pymupdf.Document":
    doc = pymupdf.open(path)
    if doc.needs_pass:
        if password:
            if not doc.authenticate(password):
                raise PDFToolError("密码错误，无法打开该文档")
        else:
            raise PDFToolError("该文档已加密，请提供密码")
    return doc


# ---------------------------------------------------------------- 基本信息

@dataclass
class DocInfo:
    path: str
    page_count: int
    encrypted: bool


def get_info(path: str) -> DocInfo:
    check_pdf(path)
    try:
        probe = pymupdf.open(path)
    except Exception as e:
        raise PDFToolError(f"无法打开 PDF：{e}")
    info = DocInfo(path=path, page_count=probe.page_count, encrypted=probe.needs_pass)
    probe.close()
    return info


# ---------------------------------------------------------------- 合并/拆分/页面管理

def merge_pdfs(paths: Sequence[str], output: str,
               progress: Callable[[int, int], None] | None = None) -> str:
    """按列表顺序合并多个 PDF。"""
    paths = [p for p in paths if p]
    if len(paths) < 2:
        raise PDFToolError("请至少选择两个 PDF 文件")
    out = pymupdf.open()
    for i, path in enumerate(paths):
        check_pdf(path)
        src = open_pdf(path)
        try:
            out.insert_pdf(src)
        except Exception as e:
            raise PDFToolError(f"合并 {os.path.basename(path)} 失败：{e}") from e
        finally:
            src.close()
        if progress:
            progress(i + 1, len(paths))
    _save(out, output)
    return output


def split_pdf(path: str, mode: str, arg: str, out_dir: str,
              progress: Callable[[int, int], None] | None = None) -> List[str]:
    """拆分 PDF。

    mode = "ranges"：按自定义区间拆分，arg 形如 "1-3,4-6"（每段一个文件）
    mode = "every" ：每 N 页存一个文件
    mode = "single"：每页一个文件
    """
    doc = open_pdf(path)
    outputs: List[str] = []
    base = os.path.splitext(os.path.basename(path))[0]
    try:
        chunks: List[List[int]] = []
        if mode == "single":
            chunks = [[i] for i in range(doc.page_count)]
        elif mode == "every":
            n = _to_int(arg, 1, doc.page_count, "每个文件的页数")
            for s in range(0, doc.page_count, n):
                chunks.append(list(range(s, min(s + n, doc.page_count))))
        elif mode == "ranges":
            # 直接按用户给的每一段拆分，保留原文档中的顺序与重复
            for seg in (arg or "").replace("，", ",").split(","):
                seg = seg.strip()
                if not seg:
                    continue
                pages = [p for p in parse_pages(seg, doc.page_count)]
                if pages:
                    chunks.append(pages)
            if not chunks:
                raise PDFToolError('请填写拆分区间，例如："1-3,4-6,7"')
        else:
            raise PDFToolError(f"未知拆分模式：{mode}")

        for k, pages in enumerate(chunks):
            piece = pymupdf.open()
            if _is_contiguous(pages):
                piece.insert_pdf(doc, from_page=min(pages), to_page=max(pages))
            else:
                for p in pages:
                    piece.insert_pdf(doc, from_page=p, to_page=p)
            name = f"{base}_part{k + 1}.pdf"
            dest = os.path.join(out_dir, name)
            _save(piece, dest)
            outputs.append(dest)
            piece.close()
            if progress:
                progress(k + 1, len(chunks))
    finally:
        doc.close()
    return outputs


def extract_pages(path: str, spec: str, output: str) -> str:
    doc = open_pdf(path)
    try:
        pages = parse_pages(spec, doc.page_count)
        new = pymupdf.open()
        for p in pages:
            new.insert_pdf(doc, from_page=p, to_page=p)
        _save(new, output)
        new.close()
    finally:
        doc.close()
    return output


def delete_pages(path: str, spec: str, output: str) -> str:
    doc = open_pdf(path)
    try:
        pages = parse_pages(spec, doc.page_count)
        if len(pages) >= doc.page_count:
            raise PDFToolError("不能删除全部页面")
        doc.delete_pages(pages)
        _save(doc, output)
    finally:
        doc.close()
    return output


ROTATIONS = {"0": 0, "90": 90, "180": 180, "270": 270}


def rotate_pages(path: str, spec: str, angle: int, output: str) -> str:
    doc = open_pdf(path)
    try:
        angle = int(angle) % 360
        if angle not in (0, 90, 180, 270):
            raise PDFToolError("旋转角度只能是 0/90/180/270")
        pages = parse_pages(spec or "all", doc.page_count)
        for p in pages:
            page = doc[p]
            page.set_rotation((page.rotation + angle) % 360)
        _save(doc, output)
    finally:
        doc.close()
    return output


# ---------------------------------------------------------------- 格式转换

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff",
              ".jfif", ".pnm", ".pgm", ".ppm"}


def pdf_to_images(path: str, out_dir: str, fmt: str = "png", dpi: int = 150,
                  pages_spec: str = "",
                  progress: Callable[[int, int], None] | None = None) -> List[str]:
    doc = open_pdf(path)
    outputs: List[str] = []
    base = os.path.splitext(os.path.basename(path))[0]
    try:
        ids = parse_pages(pages_spec or "all", doc.page_count)
        ext = "jpg" if fmt.lower() in ("jpg", "jpeg") else "png"
        zoom = dpi / 72.0
        mat = pymupdf.Matrix(zoom, zoom)
        for k, i in enumerate(ids):
            pix = doc[i].get_pixmap(matrix=mat, alpha=False)
            dest = os.path.join(out_dir, f"{base}_{i + 1:04d}.{ext}")
            pix.save(dest)
            outputs.append(dest)
            if progress:
                progress(k + 1, len(ids))
    finally:
        doc.close()
    return outputs


def images_to_pdf(paths: Sequence[str], output: str,
                  fit: str = "auto", margin_pt: float = 0.0,
                  progress: Callable[[int, int], None] | None = None) -> str:
    """把多张图片合成一个 PDF；fit = auto(按图片尺寸)/a4(统一 A4 版面)。"""
    paths = [p for p in paths if p]
    if not paths:
        raise PDFToolError("请选择要合成的图片")
    for p in paths:
        if os.path.splitext(p)[1].lower() not in IMAGE_EXTS:
            raise PDFToolError(f"不支持的图片格式：{os.path.basename(p)}")

    out = pymupdf.open()
    pw, ph = pymupdf.paper_size("a4")
    A4_W, A4_H = float(pw), float(ph)
    for i, img in enumerate(paths):
        try:
            src = pymupdf.open(img)          # PyMuPDF 可直接按图片尺寸读取
            pdfbytes = src.convert_to_pdf()
            src.close()
        except Exception as e:
            raise PDFToolError(f"读取图片失败 {os.path.basename(img)}：{e}") from e
        imgdoc = pymupdf.open("pdf", pdfbytes)
        if fit == "a4":
            page = out.new_page(width=A4_W, height=A4_H)
            box = pymupdf.Rect(margin_pt, margin_pt,
                               A4_W - margin_pt, A4_H - margin_pt)
            rect = _fit_inside(imgdoc[0].rect, box)
        else:
            r = imgdoc[0].rect
            m = margin_pt
            page = out.new_page(width=r.width + 2 * m, height=r.height + 2 * m)
            rect = pymupdf.Rect(m, m, m + r.width, m + r.height)
        page.show_pdf_page(rect, imgdoc, 0)
        imgdoc.close()
        if progress:
            progress(i + 1, len(paths))
    _save(out, output)
    return output


def _fit_inside(src: "pymupdf.Rect", box: "pymupdf.Rect") -> "pymupdf.Rect":
    """等比缩放 src 使其完整放入 box 并居中。"""
    ratio = min(box.width / src.width, box.height / src.height)
    w, h = src.width * ratio, src.height * ratio
    x0 = box.x0 + (box.width - w) / 2
    y0 = box.y0 + (box.height - h) / 2
    return pymupdf.Rect(x0, y0, x0 + w, y0 + h)


def extract_text(path: str, output_txt: str,
                 progress: Callable[[int, int], None] | None = None) -> str:
    doc = open_pdf(path)
    try:
        parts: List[str] = []
        for i, page in enumerate(doc):
            parts.append(f"\n{'=' * 30} 第 {i + 1} 页 {'=' * 30}\n")
            parts.append(page.get_text("text"))
            if progress:
                progress(i + 1, doc.page_count)
        text = "".join(parts).strip() + "\n"
        with open(output_txt, "w", encoding="utf-8") as f:
            f.write(text)
    finally:
        doc.close()
    return output_txt


def extract_images(path: str, out_dir: str, min_size: int = 100,
                   progress: Callable[[int, int], None] | None = None) -> List[str]:
    """提取文档内嵌图片，min_size 为最小宽/高像素，过滤装饰性小图。"""
    doc = open_pdf(path)
    outputs: List[str] = []
    seen: set[int] = set()
    base = os.path.splitext(os.path.basename(path))[0]
    count = 0
    try:
        total = doc.page_count
        for pno in range(total):
            for img in doc[pno].get_images(full=True):
                xref = img[0]
                if xref in seen:
                    continue
                seen.add(xref)
                info = doc.extract_image(xref)
                if not info:
                    continue
                if info["width"] < min_size and info["height"] < min_size:
                    continue
                count += 1
                dest = os.path.join(out_dir,
                                    f"{base}_img{count:03d}.{info['ext']}")
                with open(dest, "wb") as f:
                    f.write(info["image"])
                outputs.append(dest)
            if progress:
                progress(pno + 1, total)
    finally:
        doc.close()
    return outputs


# ---------------------------------------------------------------- 安全与其他

def encrypt_pdf(path: str, user_pw: str, owner_pw: str, output: str,
                allow_print: bool = True, allow_copy: bool = False) -> str:
    if not user_pw and not owner_pw:
        raise PDFToolError("请至少设置一个密码")
    doc = open_pdf(path)
    perms = pymupdf.PDF_PERM_ACCESSIBILITY
    if allow_print:
        perms |= pymupdf.PDF_PERM_PRINT
    if allow_copy:
        perms |= pymupdf.PDF_PERM_COPY
    try:
        doc.save(output,
                 encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw=owner_pw or user_pw,
                 user_pw=user_pw or owner_pw,
                 permissions=perms,
                 garbage=3, deflate=True)
    finally:
        doc.close()
    return output


def decrypt_pdf(path: str, password: str, output: str) -> str:
    doc = open_pdf(path, password=password)
    try:
        doc.save(output, encryption=pymupdf.PDF_ENCRYPT_NONE)
    finally:
        doc.close()
    return output


def compress_pdf(path: str, output: str, image_dpi_limit: int = 0,
                 progress: Callable[[int, int], None] | None = None) -> str:
    """压缩优化：清理冗余对象 + 压缩流/图片/字体。

    image_dpi_limit > 0 时会重采样高于该分辨率的内嵌图片。
    """
    check_pdf(path)
    before = os.path.getsize(path)
    tmp = output + ".tmp.pdf"
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass:
            raise PDFToolError("加密文档请先解密再压缩")
        rewritten = False
        if image_dpi_limit and hasattr(doc, "rewrite_images"):
            try:
                doc.rewrite_images(dpi_threshold=image_dpi_limit,
                                   dpi_target=max(72, image_dpi_limit // 2),
                                   quality=70)
                rewritten = True
            except Exception:
                rewritten = False
        doc.save(tmp, garbage=4, deflate=True, deflate_images=True,
                 deflate_fonts=True, clean=True)
    finally:
        doc.close()

    after_tmp = os.path.getsize(tmp)
    if after_tmp >= before and not rewritten:
        os.remove(tmp)
        import shutil
        shutil.copyfile(path, output)   # 压缩无效时保留原样输出
    else:
        os.replace(tmp, output)
    if progress:
        progress(1, 1)
    return output


def add_watermark(path: str, text: str, output: str,
                  opacity: float = 0.15, size: int = 48, angle: int = 45,
                  color=(0.6, 0.6, 0.6),
                  progress: Callable[[int, int], None] | None = None) -> str:
    if not text.strip():
        raise PDFToolError("请输入水印文字")
    doc = open_pdf(path)
    cjk = _needs_cjk(text)
    fontname = "china-s" if cjk else "helv"
    try:
        for pno, page in enumerate(doc):
            w, h = page.rect.width, page.rect.height
            fs = float(size)
            tw = len(text) * fs * (1.05 if cjk else 0.55)
            if tw > w * 0.9:
                fs = fs * (w * 0.9) / tw
            # 平铺间距随字号伸缩，保证水印覆盖整页；行间交错半个步长
            step_x = max(w / 3.0, tw + fs * 2)
            step_y = max(h / 4.0, fs * 5)
            # morph 会让插入点连同文字一起绕页面中心旋转，形成斜向水印
            pivot = pymupdf.Point(w / 2, h / 2)
            rot = _rot_matrix(angle)

            y = -step_y / 2
            row = 0
            placed_any = False
            while y < h + step_y:
                x = step_x / 4 if row % 2 == 0 else step_x / 2
                row += 1
                while x < w + step_x:
                    page.insert_text(
                        pymupdf.Point(x, y), text,
                        fontname=fontname, fontsize=fs,
                        fill=color, fill_opacity=float(opacity),
                        morph=(pivot, rot),
                    )
                    placed_any = True
                    x += step_x
                y += step_y
            if not placed_any:      # 极端小页面兜底：居中放一个
                page.insert_text(
                    pymupdf.Point(w * 0.1, h * 0.5), text,
                    fontname=fontname, fontsize=fs,
                    fill=color, fill_opacity=float(opacity))
            if progress:
                progress(pno + 1, doc.page_count)
        _save(doc, output)
    finally:
        doc.close()
    return output


def add_page_numbers(path: str, output: str, position: str = "bottom-center",
                     start_num: int = 1, fmt: str = "{n} / {total}",
                     size: int = 10,
                     progress: Callable[[int, int], None] | None = None) -> str:
    doc = open_pdf(path)
    try:
        total = doc.page_count
        for idx, page in enumerate(doc):
            n = start_num + idx
            label = fmt.replace("{n}", str(n)).replace("{total}", str(total))
            fontname = "china-s" if _needs_cjk(label) else "helv"
            w, h = page.rect.width, page.rect.height
            tw = len(label) * size if _needs_cjk(label) else \
                pymupdf.get_text_length(label, fontname="helv", fontsize=size)
            pad = 18
            pos = position
            x = max(pad, (w - tw) / 2)
            y = h - pad / 2
            if pos.startswith("bottom-right"):
                x, y = w - tw - pad, h - pad / 2
            elif pos.startswith("bottom-left"):
                x, y = pad, h - pad / 2
            elif pos.startswith("top-center"):
                x, y = max(pad, (w - tw) / 2), pad
            elif pos.startswith("top-left"):
                x, y = pad, pad
            elif pos.startswith("top-right"):
                x, y = w - tw - pad, pad
            page.insert_text(pymupdf.Point(x, y), label,
                             fontname=fontname, fontsize=size, fill=(0.2, 0.2, 0.2))
            if progress:
                progress(idx + 1, total)
        _save(doc, output)
    finally:
        doc.close()
    return output


# ---------------------------------------------------------------- 内部工具

def _needs_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f"
               for ch in text)


def _rot_matrix(angle_deg: float) -> "pymupdf.Matrix":
    """按度数构造旋转矩阵，配合 morph 参数实现任意角度倾斜。"""
    m = pymupdf.Matrix(1, 1)
    return m.prerotate(float(angle_deg))


def _is_contiguous(pages: List[int]) -> bool:
    return all(b - a == 1 for a, b in zip(pages, pages[1:]))


def _to_int(value: str, low: int, high: int, what: str) -> int:
    try:
        n = int(str(value).strip())
    except ValueError:
        raise PDFToolError(f"{what}必须是整数")
    if not (low <= n <= high):
        raise PDFToolError(f"{what}必须在 {low}~{high} 之间")
    return n


def _save(doc: "pymupdf.Document", output: str) -> None:
    d = os.path.dirname(os.path.abspath(output))
    os.makedirs(d, exist_ok=True)
    try:
        doc.save(output, garbage=3, deflate=True)
    except Exception as e:
        raise PDFToolError(f"保存失败：{e}") from e
