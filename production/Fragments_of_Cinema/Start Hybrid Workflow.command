#!/bin/zsh
# 一次启动并检查 Archive、Montage 和 Hybrid；保留已运行的服务。
cd -- "$(dirname -- "$0")"
export PYTHONDONTWRITEBYTECODE=1
exec python3 01_Project_Code/hybrid_shell/start_workflow.py
