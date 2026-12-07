"""Workflow A 主入口：复用现有 B 档案，连接经过验证的 400 张原始图片。"""
import argparse
import importlib.util
import json
from pathlib import Path
from project_data import ProjectData

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=None)
    parser.add_argument("--check",action="store_true",help="Validate shared data and print project status.")
    args=parser.parse_args()
    data=ProjectData()
    manifest=data.media_manifest()
    archive=data.config["archive"]
    port=args.port or archive["port"]
    if args.check:
        print(json.dumps(dict(records=len(data.records),local_images=len(manifest["assets"]),
                              source_sha256=data.index_sha256,port=port,
                              archive=archive["implementation"]),indent=2))
        return
    # 旁路映射单独存放，原 A/B 配置和图片文件均不需要重写。
    path=data.root/archive["media_manifest"]
    path.parent.mkdir(parents=True,exist_ok=True)
    encoded=json.dumps(manifest,ensure_ascii=False,indent=2)
    if not path.exists() or path.read_text()!=encoded:
        temporary=path.with_suffix(".tmp")
        temporary.write_text(encoded)
        temporary.replace(path)
    module_path=data.root/archive["implementation"]/"server.py"
    spec=importlib.util.spec_from_file_location("canonical_archive",module_path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server=module.create_server(index=data.index,manifest=path,roots=[data.media_root],port=port)
    print(f"Fragments of Cinema: http://127.0.0.1:{port}/",flush=True)
    print(f"Canonical project: {data.root}",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__=="__main__":
    main()
