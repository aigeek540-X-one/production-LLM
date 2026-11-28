"""Run the local Flask dashboard on Windows using Waitress."""
import argparse
import logging
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def main():
    parser = argparse.ArgumentParser(description='實際完成量 Dashboard 與 AI 查詢（本機）')
    parser.add_argument('--db', default=os.getenv('PRODUCTION_DB_PATH', str(ROOT / 'data/raw/production_planning_W26up.db')))
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    from production_llm.web import create_app
    from waitress import serve
    try:
        app = create_app(args.db)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error('無法啟動：請確認 DB 快照與模型設定。')
    if not 1 <= args.port <= 65535:
        parser.error('port 必須為 1～65535。')
    logging.getLogger('waitress').setLevel(logging.CRITICAL)
    print(f'實績 Dashboard：http://127.0.0.1:{args.port}（Ctrl+C 停止）')
    serve(app, host='127.0.0.1', port=args.port, threads=6, expose_tracebacks=False)


if __name__ == '__main__':
    main()
