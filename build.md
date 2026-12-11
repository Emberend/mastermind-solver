# 构建与发布

Windows 程序由 GitHub Actions 构建，本机不需要 Windows 环境。

## 自动构建

仓库里的 `.github/workflows/build-windows.yml` 会做三件事：

1. 在 `windows-latest` 上用 PyInstaller 把 `gui.py` 打成单文件窗口程序；
2. 跑一次求解冒烟测试，确认核心逻辑正常；
3. 把 `MastermindSolver.exe` 上传为构建产物；如果触发的是 `v*` 标签，还会附加到对应的 Release。

## 手动触发

在仓库的 Actions 页面选「构建 Windows 可执行文件」→ `Run workflow`。构建完成后在本次运行的 Artifacts 里下载 `MastermindSolver-windows`。

## 发布新版本

```bash
git tag v1.0.0
git push origin v1.0.0
```

Actions 构建完成后，exe 会自动出现在该标签对应的 Release 下。

## 本地构建（可选）

在 Windows 上装好 Python 3.12 后：

```bat
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name MastermindSolver gui.py
```

产物在 `dist\MastermindSolver.exe`。程序是单文件，不需要附带 `solver.py`。

## 说明

- exe 未做代码签名，首次运行可能触发 SmartScreen 提示；
- 首猜缓存写在程序目录的 `cache/`，目录不可写时改用系统临时目录；
- 打包体积主要来自 Tk 运行时，属正常现象。
