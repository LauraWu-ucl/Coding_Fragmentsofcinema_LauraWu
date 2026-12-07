"""启动完整本地工作流；复用已运行服务，不改写项目或基准文件。"""
import os
import json
from persistence_access import verify_workflow_access, engine_build
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
SERVICES = [
    ("Archive", 8880, "01_Project_Code/start_project.py", "Fragments"),
    ("Montage", 7883, "09_Editable_Montage_Studio/integration/server.py", "Montage"),
    ("Hybrid", 8890, "01_Project_Code/hybrid_shell/server.py", "Fragments"),
]

def available(port, marker):
    # 只检查本机既有页面，避免把无关的占用端口误认为生产服务。
    try:
        with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
            return marker.lower() in response.read().decode("utf-8").lower()
    except OSError:
        return False

def main():
    # 启动器与子进程继承相同访问权限；仅检测现有项目目录。
    verify_workflow_access(ROOT / "05_Exports/Hybrid_Projects", ROOT / "04_Model_Assets/Panoramas_400/SAM_Extraction")
    children = []
    logs = Path(tempfile.gettempdir()) / "fragments-of-cinema-services"
    logs.mkdir(exist_ok=True)
    for name, port, script, marker in SERVICES:
        if available(port, marker):
            print(f"{name}: already available on {port}", flush=True)
            continue
        # 日志单独保存在临时目录；禁止自动结束已经存在的进程。
        log = logs / f"{port}.log"
        with log.open("ab") as output:
            child = subprocess.Popen([sys.executable, str(ROOT / script), "--port", str(port)],
                # 服务独立于临时启动会话，避免父会话退出后全部端口消失。
                cwd=ROOT, stdin=subprocess.DEVNULL, start_new_session=True, stdout=output, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        children.append(child)
        for _ in range(60):
            if child.poll() is not None:
                raise RuntimeError(f"{name} stopped. See {log}")
            if available(port, marker):
                print(f"{name}: ready on {port}", flush=True)
                break
            time.sleep(.5)
        else:
            raise RuntimeError(f"{name} did not become ready. See {log}")
    # 同时检查真正处理保存请求的 8890 进程，不能只凭首页可访问。
    with urlopen("http://127.0.0.1:8890/api/config", timeout=15) as response:
        health=json.load(response)
        if health.get("engine_build")!=engine_build():raise RuntimeError("8890 is running older backend code. Restart that Hybrid process, then run this launcher again. Archive and Montage can stay running.")
        if not health.get("project_writable"):
            raise RuntimeError("8890 has not passed the save-permission check. Restart its existing process from this authorized launcher.")
    print("Complete workflow: http://127.0.0.1:8890/", flush=True)
    print("Keep this terminal open. Logs: " + str(logs), flush=True)
    # 保持本次启动的服务运行；重复启动不会生成重复服务。
    while children:
        for child in children:
            if child.poll() is not None:
                raise RuntimeError("A workflow service stopped; check the service logs.")
        time.sleep(2)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
