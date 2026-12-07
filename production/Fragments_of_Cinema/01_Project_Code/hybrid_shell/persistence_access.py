"""仅验证项目存储权限，不更改任何项目或历史修订。"""
from pathlib import Path
import tempfile

def verify_project_access(root):
    root = Path(root)
    # 使用随机专用探针，验证与修订保存相同的写入及原子替换操作。
    folders = [root] + [p.parent for p in root.glob("*/project.json")] + list(root.glob("*/revisions"))
    for folder in folders:
        temporary = target = None
        try:
            with tempfile.NamedTemporaryFile(prefix=".foc-access-", suffix=".tmp", dir=folder, delete=False) as probe:
                temporary = Path(probe.name)
                probe.write(b"permission check")
            target = temporary.with_suffix(".check")
            temporary.replace(target)
        except PermissionError as error:
            raise PermissionError(f"Project save access denied: {folder}. Launch from a Desktop-authorized Terminal or grant this app access to this project store, then restart 8890. No chmod or sudo is needed.") from error
        finally:
            # 只清理本次随机探针，保留所有既有 .tmp 与修订记录。
            for path in (temporary, target):
                if path is not None and path.exists():
                    path.unlink()
    return True


def verify_workflow_access(project_root, extraction_root):
    # 项目修订和 SAM 输出是两个独立写入位置，必须分别检查。
    verify_project_access(project_root)
    extraction_root = Path(extraction_root)
    verify_project_access(extraction_root)
    return True


def engine_build():
    # 启动时记录后端版本，避免旧进程与新前端混用却仍报告“已就绪”。
    import hashlib
    root=Path(__file__).resolve().parent
    return hashlib.sha256(b''.join((root/name).read_bytes() for name in ('server.py','state.py','assembly.py','architectural_engine.py','world_service.py','film_worlds.py','canvas_state.py','studio_sessions.py','workflow.py','connected_worlds.py'))).hexdigest()
