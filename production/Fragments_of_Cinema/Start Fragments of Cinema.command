#!/bin/zsh
# 从唯一的项目根目录启动统一档案入口。
cd -- "$(dirname -- "$0")"
exec python3 01_Project_Code/start_project.py
