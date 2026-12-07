#!/bin/zsh
# 启动档案互通版编辑器，保留 7882 独立参考服务。
cd -- "$(dirname -- "$0")"
exec python3 09_Editable_Montage_Studio/integration/server.py
