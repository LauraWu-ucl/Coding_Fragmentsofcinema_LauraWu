#!/bin/zsh
# 从独立档案目录启动；端口冲突时直接报错，不终止其他服务。
set -eu
cd -- "$(dirname -- "$0")"
exec python3 server.py --port 8876
