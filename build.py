# -*- coding: utf-8 -*-
"""一键构建《PDF 工具箱》64位 / 32位 单文件 exe。

自动完成：
1. 从本机系统目录收集最新版微软运行库（VC++ 运行库 + UCRT），
   拷贝到 assets/runtimes/x64、assets/runtimes/x86 暂存；
   这些 DLL 会以 --add-binary 方式放进包内 pymupdf\\ 目录，与
   _extra.pyd 同层 —— Windows 加载扩展模块时优先搜索其所在目录，
   因此无论目标机系统里的运行库多旧，都用得到我们携带的新副本。
   这解决 Win7 上 “DLL load failed while importing _extra: 找不到指定的程序”
   （系统旧版运行库缺少新函数导出）的问题。
2. 调用两套 Python 3.8.10 环境分别打包 64 位 / 32 位 exe。
3. 校验关键二进制确实进入了归档并打印结果。

用法：双击 双击构建.bat，或命令行执行 `python build.py`
（脚本只编排子进程，对宿主 Python 无第三方依赖要求）
"""
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_MAIN = os.path.join(ROOT, "app", "main.py")
ICON = os.path.join(ROOT, "assets", "icon.ico")
APP_DIR = os.path.join(ROOT, "app")
RUNTIME_STAGE = os.path.join(ROOT, "assets", "runtimes")
DIST = os.path.join(ROOT, "dist")


def first_existing(*candidates):
    """从环境变量或常用安装位置中选择可用的 Python 3.8 解释器。"""
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return next((candidate for candidate in candidates if candidate), "")


PY64 = first_existing(
    os.environ.get("PDFTOOLBOX_PY64"),
    r"D:\Test\py38\amd64\python.exe",
    r"D:\py38\amd64\python.exe",
)
PY32 = first_existing(
    os.environ.get("PDFTOOLBOX_PY32"),
    r"D:\Test\py38\win32\python.exe",
    r"D:\py38\win32\python.exe",
)

VC_NAMES = {
    "x64": ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"],
    "x86": ["msvcp140.dll", "vcruntime140.dll"],
}


def find_crt_source_dirs(arch):
    """按优先级返回 UCRT 再分发文件来源目录：Windows Kits 官方目录 > 系统目录。"""
    result = []
    pattern = r"C:\Program Files (x86)\Windows Kits\10\Redist\*\ucrt\DLLs" "\\" + arch
    for p in sorted(glob.glob(pattern), reverse=True):
        result.append(p)
    windir = os.environ.get("windir", r"C:\Windows")
    # 在 64 位系统上：System32 放 64 位 DLL，SysWOW64 放 32 位 DLL
    result.append(os.path.join(windir,
                               "System32" if arch == "x64" else "SysWOW64"))
    return result


def collect_runtimes(arch):
    """收集运行库到暂存目录，返回 {dll名: 来源路径}。"""
    out_dir = os.path.join(RUNTIME_STAGE, arch)
    os.makedirs(out_dir, exist_ok=True)
    sources = find_crt_source_dirs(arch)

    def pick(name):
        for d in sources:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
        return None

    copied = {}
    missing = []
    for name in VC_NAMES[arch]:
        p = pick(name)
        if p:
            shutil.copy2(p, os.path.join(out_dir, name))
            copied[name] = p
        else:
            missing.append(name)

    # UCRT：ucrtbase 本体 + api-ms-win-crt 转发库（取来源目录中集合最全的一组）
    api_names = []
    for d in sources:
        found = sorted(os.path.basename(p) for p in
                       glob.glob(os.path.join(d, "api-ms-win-crt-*.dll")))
        if len(found) > len(api_names):
            api_names = found
    for name in ["ucrtbase.dll"] + api_names:
        p = pick(name)
        if p:
            shutil.copy2(p, os.path.join(out_dir, name))
            copied[name] = p
        else:
            missing.append(name)

    vc_ok = len(VC_NAMES[arch]) - len([m for m in missing if m in VC_NAMES[arch]])
    print(f"[{arch}] 运行库收集：VC++ {vc_ok}/{len(VC_NAMES[arch])}，"
          f"UCRT 相关 {len(copied) - vc_ok} 个文件")
    if missing:
        print(f"[{arch}] 警告：未找到 {missing}，相关防御将失效！")
    return out_dir


def stage_python3dll(py_exe, arch):
    """python3.dll（稳定 ABI 转发库）随环境自带，同样进 pymupdf 目录。"""
    out_dir = os.path.join(RUNTIME_STAGE, arch)
    src = os.path.join(os.path.dirname(py_exe), "python3.dll")
    dst = os.path.join(out_dir, "python3.dll")
    if os.path.isfile(src):
        shutil.copy2(src, dst)
        return True
    print(f"[{arch}] 警告：未找到 {src}")
    return False


def build(py_exe, exe_name, arch):
    """调用指定架构的 Python 3.8 环境打包。"""
    stage_dir = collect_runtimes(arch)
    stage_python3dll(py_exe, arch)

    add_bins = []
    for name in sorted(os.listdir(stage_dir)):
        add_bins.append((os.path.join(stage_dir, name), "pymupdf"))

    args = [
        py_exe, "-m", "PyInstaller",
        "--noconfirm", "--onefile", "--windowed",
        "--name", exe_name,
        "--specpath", os.path.join(ROOT, "build"),
        "--icon", ICON,
        "--paths", APP_DIR,
        "--collect-all", "pymupdf",
        "--collect-all", "tkinterdnd2",
        "--add-data", f"{ICON};assets",
    ]
    for src, dest in add_bins:
        args.append(f"--add-binary={src};{dest}")
    args.append(APP_MAIN)

    print(f"\n===== 构建 {exe_name} =====")
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode != 0:
        print(f"{exe_name} 构建失败！")
        return False
    return True


def verify(exe_name, arch):
    """校验关键二进制在归档里且位于 pymupdf 目录。"""
    # Windows 的 subprocess 命令行会把多行 -c 代码转义成字面量 ``\\n``，
    # 因此这里保持为单行，避免校验子进程出现 SyntaxError。
    checker = (
        r"from PyInstaller.archive.readers import CArchiveReader; import sys; "
        r"names=set(CArchiveReader(sys.argv[1]).toc); "
        r"need=['assets\\icon.ico','pymupdf\\msvcp140.dll',"
        r"'pymupdf\\vcruntime140.dll','pymupdf\\python3.dll',"
        r"'pymupdf\\_extra.pyd']; "
        r"missing=[n for n in need if n not in names]; "
        r"missing += ['pymupdf\\mupdfcpp*.dll'] if not any("
        r"n.startswith('pymupdf\\mupdfcpp') and n.endswith('.dll') for n in names) else []; "
        r"crt_ok=any(n.startswith('pymupdf\\api-ms-win-crt') or "
        r"n=='pymupdf\\ucrtbase.dll' for n in names); "
        r"print('TOC-OK' if not missing else 'TOC-MISSING:'+','.join(missing)); "
        r"print('UCRT-BUNDLED' if crt_ok else 'UCRT-ABSENT')"
    )
    exe = os.path.join(DIST, exe_name + ".exe")
    py_exe = PY64 if arch == "x64" else PY32
    r = subprocess.run([py_exe, "-c", checker, exe],
                       capture_output=True, text=True, cwd=ROOT)
    output = r.stdout.strip().replace(chr(10), " | ")
    error = r.stderr.strip().replace(chr(10), " | ")
    ok = r.returncode == 0 and "TOC-OK" in r.stdout and "UCRT-BUNDLED" in r.stdout
    detail = output or error or f"returncode={r.returncode}"
    print(f"[校验] {exe_name}: {'通过' if ok else '异常'} ({detail})")
    return ok


def main():
    for arch, py_exe in (("x64", PY64), ("x86", PY32)):
        if not os.path.isfile(py_exe):
            print(f"[{arch}] 找不到 Python 3.8：{py_exe}")
            print("可通过环境变量 PDFTOOLBOX_PY64 / PDFTOOLBOX_PY32 指定解释器路径。")
            sys.exit(1)
    checks = []
    if not build(PY64, "PDF工具箱_64位", "x64"):
        sys.exit(1)
    checks.append(("PDF工具箱_64位", "x64"))
    if not build(PY32, "PDF工具箱_32位", "x86"):
        sys.exit(1)
    checks.append(("PDF工具箱_32位", "x86"))

    print("\n===== 归档校验 =====")
    all_ok = all(verify(n, a) for n, a in checks)

    print("\n===== 完成 =====")
    for n, _ in checks:
        p = os.path.join(DIST, n + ".exe")
        if os.path.isfile(p):
            print(f"  {p}  ({os.path.getsize(p) // 1024 // 1024} MB)")
    sys.exit(0 if all_ok else 2)


if __name__ == "__main__":
    main()
