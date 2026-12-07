"""只读查询候选元数据库；未知标签不会被当成已确认的缺失对象。"""
import argparse
import json
from pathlib import Path
import sqlite3

def search(args):
    database = Path(__file__).resolve().parents[1] / "data/archive.sqlite"
    # 以只读连接保护候选索引，所有输入通过参数绑定。
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        clauses, parameters = [], []
        joins = ""
        ordering = "c.film_id,c.source_frame_id"
        if args.query.strip():
            joins = " JOIN search_fts s ON s.record_id=c.record_id "
            clauses.append("search_fts MATCH ?")
            parameters.append(" AND ".join('"' + word.replace('"', '""') + '"'
                                           for word in args.query.split()))
            ordering = "s.rank,c.record_id"
        for category in ("place", "object", "face", "people"):
            values = getattr(args, category)
            if values:
                placeholders = ",".join("?" for _ in values)
                clauses.append("EXISTS (SELECT 1 FROM labels l WHERE l.record_id=c.record_id "
                               "AND l.category=? AND l.label IN (" + placeholders + "))")
                parameters.extend([category, *values])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        total = db.execute("SELECT COUNT(*) FROM candidates c " + joins + where, parameters).fetchone()[0]
        rows = db.execute("SELECT c.metadata_json FROM candidates c " + joins + where +
                          " ORDER BY " + ordering + " LIMIT ? OFFSET ?",
                          [*parameters, args.limit, args.offset]).fetchall()
    return dict(total=total, limit=args.limit, offset=args.offset,
                results=[json.loads(row[0]) for row in rows])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="")
    for category in ("place", "object", "face", "people"):
        parser.add_argument("--" + category, action="append", default=[])
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.limit <= 200 or args.offset < 0:
        parser.error("limit must be 1–200 and offset must be nonnegative")
    print(json.dumps(search(args), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
