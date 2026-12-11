# 构建与发布

Windows 与 Linux 的发行版都由 GitHub Actions 构建，本机不需要对应平台的环境。

## 自动构建

`.github/workflows/build-release.yml` 会在两个平台并行构建：

| 平台 | 构建机 | 产物 |
| --- | --- | --- |
| Windows 64 位 | `windows-latest` | `MastermindSolver-windows-x64.exe` |
| Linux x86-64 | `ubuntu-22.04` | `MastermindSolver-linux-x64` |

流程是：装 Tk 与 PyInstaller → 跑一次求解冒烟测试 → PyInstaller 打成单文件窗口程序 → 上传为构建产物。触发 `v*` 标签时，两个平台都构建完成后由一个独立的发布任务把文件一起挂到 Release。

## 手动触发

在仓库的 Actions 页面选「构建发行版」→ `Run workflow`。构建完成后在本次运行的 Artifacts 里下载两个平台的文件。

## 发布新版本

```bash
git tag v1.1.0
git push origin v1.1.0
```

Actions 构建完成后，两个平台的产物会自动出现在该标签对应的 Release 下。

## 本地构建（可选）

需要先装 PyInstaller：`pip install pyinstaller`。

```bash
pyinstaller --noconfirm --clean --onefile --windowed --name MastermindSolver gui.py
```

产物在 `dist/` 下：Windows 上是 `MastermindSolver.exe`，Linux 上是 `MastermindSolver`。程序是单文件，不需要附带 `solver.py`。

Linux 上构建出的文件只能在相近或更新的 glibc 环境运行，所以发行版固定在 Ubuntu 22.04 上构建，以兼顾兼容性。

## 说明

- exe 未做代码签名，首次运行可能触发 SmartScreen 提示；
- Linux 产物同样未签名，部分桌面环境首次运行可能需要手动允许；
- 首猜缓存写在程序目录的 `cache/`，目录不可写时改用系统临时目录；
- 打包体积主要来自 Tk 运行时（Windows 约 11 MB，Linux 约 13 MB），属正常现象。
