#!/usr/bin/env bash
# 为当前目录的图形版生成一个本地应用启动器。
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
target="$HOME/.local/share/applications/embers-alchemy-solver.desktop"

mkdir -p "$(dirname "$target")"
cat > "$target" <<EOF
[Desktop Entry]
Type=Application
Name=Mastermind 求解器
Comment=支持位置分组与仅 A 反馈的猜密码求解器
Exec=python3 "$here/gui.py"
Icon=accessories-calculator
Terminal=false
Categories=Utility;
EOF

echo "已生成启动器：$target"
echo "若应用菜单没有立刻出现，注销后重新登录即可。"
