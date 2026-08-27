# PDF 工具箱

一款 Windows 桌面版 PDF 处理软件（单文件 exe、完全离线、免安装），功能对齐 pdfdo 的常用工具集，界面与代码均为原创实现。

![PDF 工具箱主界面](docs/screenshots/main-window.png)

窗口标题栏、任务栏和打包后的 EXE 均使用 `assets/icon.ico` 应用图标。

## 下载使用

`dist/` 目录下提供两个版本，覆盖全部 Windows 系统：

| 文件 | 适用系统 |
|---|---|
| `PDF工具箱_64位.exe`（29 MB） | Win7 SP1 64 位 及以上所有 64 位系统（Win8/10/11） |
| `PDF工具箱_32位.exe`（28 MB） | Win7 SP1 32/64 位 及以上所有系统（含 32 位系统） |

- 双击即可运行，无需安装 Python 或其他依赖
- Windows 7 需 SP1；如系统未装过 KB2999226（通用 C 运行时），先通过 Windows Update 安装
- 32 位版本受约 2 GB 内存限制，处理上千页超大文档建议用 64 位版
- 处理完成后可选择打开所在文件夹，输出文件会自动选中高亮

## 功能列表（14 项）

**页面操作**
| 功能 | 说明 |
|---|---|
| 合并 PDF | 多文件按列表顺序合并，支持上移/下移调整顺序 |
| 拆分 PDF | 按自定义区间（如 `1-3,4-6,7`）/ 每 N 页 / 单页 三种模式 |
| 提取页面 | 抽取指定页生成新 PDF，支持 `1-3,5,8-10`、`all`、`odd`、`even` |
| 删除页面 | 删除指定页并另存 |
| 旋转页面 | 90° / 180° / 270°，可只应用于部分页面 |

**格式转换**
| 功能 | 说明 |
|---|---|
| PDF 转图片 | PNG / JPG，DPI 36~600 可调，可选页范围 |
| 图片转 PDF | 多图合成，按图片尺寸或统一 A4 版面，可设页边距 |
| 提取文本 | 全文导出为 TXT（带分页标记） |
| 提取图片 | 导出文档内嵌原始图片，可按最小尺寸过滤装饰小图 |

**安全与优化**
| 功能 | 说明 |
|---|---|
| PDF 加密 | AES-256，可分别设置打开密码/权限密码，控制打印与复制权限 |
| PDF 解密 | 校验密码后解除加密 |
| 压缩优化 | 清理冗余对象、压缩数据流，可选降采样 >144 DPI 的内嵌图片 |
| 添加水印 | 任意角度平铺文字水印（支持中文），透明度/字号/角度可调 |
| 添加页码 | 六种位置，格式模板 `{n} / {total}`，支持设定起始页码 |

## 特点

- **文件拖拽**：PDF/图片可直接拖入文件列表或拖到输入框，拖入时列表高亮提示
- 完全本地处理，不上传任何文件
- 单文件绿色版，无注册、无广告
- 耗时操作在后台线程执行，界面不卡死；完成后可直接一键打开输出文件夹
- 页码范围语法统一：`1-3,5,8-10`，另支持 `all` / `odd` / `even`
- 未处理异常统一弹窗提示并写入日志（`~/PDF工具箱_错误日志.txt`），不静默失败

## 从源码构建

所有版本均基于 Python 3.8.10 构建（官方支持 Windows 7 的最后版本），
依赖组合：PyMuPDF 1.24 + PyInstaller 5.13 + pyinstaller-hooks-contrib 最新版。
构建产物同时兼容 Win7 SP1 与 Win8/10/11，无需为新版系统单独构建。

```bash
# 构建环境（静默安装到指定目录）
python-3.8.10-amd64.exe /quiet InstallAllUsers=0 TargetDir=D:\py38\amd64 Include_launcher=0
python-3.8.10.exe       /quiet InstallAllUsers=0 TargetDir=D:\py38\win32 Include_launcher=0

# 依赖
D:\py38\amd64\python.exe -m pip install "pymupdf<1.25" "pyinstaller==5.13.2" -U pyinstaller-hooks-contrib tkinterdnd2
D:\py38\win32\python.exe -m pip install "pymupdf<1.25" "pyinstaller==5.13.2" -U pyinstaller-hooks-contrib tkinterdnd2

# 测试
D:\py38\amd64\python.exe run_tests.py
D:\py38\amd64\python.exe button_audit.py

# 打包（关键参数）
#   --collect-all pymupdf          收齐 mupdfcpp DLL 等二进制
#   --collect-all tkinterdnd2      收齐拖拽扩展（tkdnd）二进制
#   --add-binary "...python3.dll;pymupdf"
#       PyMuPDF 的 _extra.pyd 依赖稳定 ABI 转发库 python3.dll，
#       钩子库会把它错误地放进 win32\/amd64\ 子目录（加载器搜不到），
#       必须显式放进 pymupdf\ 目录与 _extra.pyd 同层才能加载
D:\py38\amd64\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
    --name "PDF工具箱_64位" --icon assets/icon.ico --paths app ^
    --add-data "assets/icon.ico;assets" ^
    --collect-all pymupdf --collect-all tkinterdnd2 ^
    --add-binary "D:\py38\amd64\python3.dll;pymupdf" app/main.py

D:\py38\win32\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
    --name "PDF工具箱_32位" --icon assets/icon.ico --paths app ^
    --add-data "assets/icon.ico;assets" ^
    --collect-all pymupdf --collect-all tkinterdnd2 ^
    --add-binary "D:\py38\win32\python3.dll;pymupdf" app/main.py
```

代码通过 `try: import pymupdf / except: import fitz` 双导入兼容新旧两代 PyMuPDF。

## 项目结构

```
pdftoolbox/
├── app/
│   ├── core.py      # PDF 处理核心（基于 PyMuPDF，与界面解耦，兼容 1.24/1.28）
│   └── main.py      # tkinter 图形界面（左侧导航 + 功能面板）
├── assets/icon.ico  # 应用图标
├── docs/screenshots/main-window.png  # README 界面截图
├── run_tests.py     # 核心功能自动化测试（17 项）
├── button_audit.py  # 按钮有效性审计（23 项，含拖拽与回归）
├── make_icon.py     # 图标生成脚本
├── py38/            # 构建用 Python 3.8.10（amd64 + win32 两套）
└── dist/            # 两个成品 exe（64 位 + 32 位，均兼容 Win7 SP1 及以上）
```

## 技术栈

- Python 3.8.10 —— 官方支持 Windows 7 的最后版本，产物向上兼容所有新系统
- PyMuPDF 1.24 —— PDF 解析/写入/渲染/加密
- tkinter + tkinterdnd2 —— 原生桌面界面与文件拖拽（tkdnd 扩展二进制随包分发）
- PyInstaller 5.13 —— 单文件打包

本软件为独立开发的功能类似工具，与 pdfdo 官方无任何关联。
