#!/bin/zsh
# 在脚本所在的独立目录启动，不改变任何旧服务或数据目录。
cd -- "${0:A:h}" || exit 1
/usr/local/bin/python3 server.py --port 7882
