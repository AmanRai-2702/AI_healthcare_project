"""Start both local services with the same private configuration. No database reset."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import argparse
import secrets

ROOT = Path(__file__).resolve().parents[1]


def available_port(preferred, excluded=()):
    """Check binding, not connecting: a listener can reject connection probes."""
    for port in range(preferred, min(preferred + 200, 65536), 2):
        if port in excluded:
            continue
        with socket.socket() as sock:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind(('127.0.0.1', port))
            except OSError:
                continue
            return port
    raise SystemExit(f'No available local port near {preferred}. Close an earlier demo terminal and retry.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8010)
    parser.add_argument('--ai-port', type=int, default=8011)
    parser.add_argument('--offline', action='store_true', help='Use isolated local SQLite/files; preserve PostgreSQL and Drive configuration.')
    parser.add_argument('--smoke', action='store_true', help='Run the synthetic HTTP workflow and stop services.')
    parser.add_argument('--live-ai', action='store_true', help='Allow configured external LLM while using isolated offline storage.')
    args = parser.parse_args()
    from dotenv import dotenv_values
    config = dotenv_values(ROOT / 'backend' / '.env')
    if not args.offline and not config.get('DATABASE_URL'):
        raise SystemExit('backend/.env must contain DATABASE_URL. Existing configuration was not changed.')
    if not (ROOT / 'frontend/dist/index.html').is_file():
        raise SystemExit('Build the frontend first: cd frontend; npm.cmd ci; npm.cmd run build')
    if not all(1024 <= port <= 65535 for port in (args.port, args.ai_port)):
        raise SystemExit('Choose ports between 1024 and 65535.')
    requested = (args.port, args.ai_port)
    args.port = available_port(args.port)
    args.ai_port = available_port(args.ai_port, excluded=(args.port,))
    if requested != (args.port, args.ai_port):
        print(f'An earlier service occupies a requested port. Using portal port {args.port} and AI port {args.ai_port}.', flush=True)
    env = os.environ.copy()
    env['AI_SERVICE_URL'] = f'http://127.0.0.1:{args.ai_port}'
    env['RAG_SERVICE_URL'] = f'http://127.0.0.1:{args.ai_port}'
    env['AI_SERVICE_TOKEN'] = config.get('AI_SERVICE_TOKEN') or secrets.token_urlsafe(32)
    env['PYTHONUNBUFFERED'] = '1'
    env['LANGSMITH_TRACING'] = 'false'
    env['LANGCHAIN_TRACING_V2'] = 'false'
    ai_config = dotenv_values(ROOT / 'ai-service' / '.env')
    for key in ('LLM_PROVIDER', 'RAG_EMBEDDING_MODE', 'TESSERACT_CMD'):
        if ai_config.get(key) and key not in env:
            env[key] = ai_config[key]
    # Keep normal and offline index snapshots separate, just like their databases.
    env['RAG_INDEX_PATH'] = str(ROOT / '.demo-private' / ('rag-offline.sqlite3' if args.offline else 'rag-normal.sqlite3'))
    # Never enable external generation accidentally during the offline rehearsal.
    if args.offline and not args.live_ai:
        env['LLM_PROVIDER'] = 'extractive'
    if args.offline:
        private = ROOT / '.demo-private'
        private.mkdir(exist_ok=True)
        env['DATABASE_URL'] = 'sqlite:///' + (private / 'demo.db').as_posix()
        env['STORAGE_PROVIDER'] = 'local_demo'
        env['STORAGE_PATH'] = str(private / 'uploads')
        env['ENVIRONMENT'] = 'development'
        # Rehearsal schema only. Existing PostgreSQL is never touched by this mode.
        subprocess.run([sys.executable, '-c', 'from app.db.session import engine; from app.db.base import Base; import app.models; Base.metadata.create_all(engine)'], cwd=ROOT / 'backend', env=env, check=True)
    logs = ROOT / '.demo-logs'
    logs.mkdir(exist_ok=True)
    processes = []
    handles = []
    try:
        for name, port in [('ai-service', args.ai_port), ('backend', args.port)]:
            handle = (logs / (name + '.log')).open('w', encoding='utf-8')
            handles.append(handle)
            processes.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT / name, env=env, stdout=handle, stderr=subprocess.STDOUT))
        for _ in range(60):
            for name, process in zip(('ai-service', 'backend'), processes):
                if process.poll() is not None:
                    raise RuntimeError(f'{name} failed to start. Details: {logs / (name + ".log")}')
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                opener.open(f'http://127.0.0.1:{args.ai_port}/health', timeout=1)
                opener.open(f'http://127.0.0.1:{args.port}/api/v1/health', timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError('Startup timed out. Inspect .demo-logs locally.')
        print(f'MedFusion is running: http://127.0.0.1:{args.port}', flush=True)
        print('Create/sign in to a test patient account. Press Ctrl+C to stop both services.', flush=True)
        if args.offline:
            print('OFFLINE REHEARSAL: isolated SQLite and local files; not Google Drive.', flush=True)
        print('RAG generation mode: ' + env.get('LLM_PROVIDER', 'extractive'), flush=True)
        if args.smoke:
            from smoke_demo import smoke
            smoke(f'http://127.0.0.1:{args.port}', service_env=env, project_root=ROOT)
            return
        while all(p.poll() is None for p in processes):
            time.sleep(1)
    except KeyboardInterrupt:
        print('Stopping MedFusion.')
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait(timeout=15)
        for handle in handles:
            handle.close()


if __name__ == '__main__':
    main()
