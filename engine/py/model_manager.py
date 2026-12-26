#!/usr/bin/env python3
"""Download a Hugging Face snapshot into a local directory for the Models page.

Endpoint selection: honors PIXTORM_HF_ENDPOINT / HF_ENDPOINT when set, otherwise probes
https://huggingface.co and https://hf-mirror.com in parallel and uses the fastest reachable one
(so downloads work both inside China and abroad).

Emits one JSON object per line on stdout:
  {"event":"endpoint","url":"https://huggingface.co"}
  {"event":"progress","percent":0..99,"bytes":...,"total":...}
  {"event":"done","path":"..."}
Errors go to stderr and exit with status 1.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINTS = ["https://huggingface.co", "https://hf-mirror.com"]


def emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def remote_total(api, repo_id: str) -> int:
    try:
        info = api.model_info(repo_id=repo_id, files_metadata=True)
        total = 0
        for sibling in getattr(info, "siblings", None) or []:
            size = getattr(sibling, "size", None)
            if size:
                total += int(size)
        return total
    except Exception:
        return 0


def probe_endpoint(endpoint: str, repo_id: str) -> float | None:
    """Return latency in seconds when the endpoint answers the model API, else None."""
    start = time.time()
    url = f"{endpoint.rstrip('/')}/api/models/{repo_id}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "pixtorm-model-manager"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            resp.read(64)
        return time.time() - start
    except urllib.error.HTTPError as exc:
        # 401/403/404 still mean the host is reachable.
        return time.time() - start if exc.code < 500 else None
    except Exception:
        return None


def pick_endpoint(repo_id: str) -> str:
    explicit = os.environ.get("PIXTORM_HF_ENDPOINT") or os.environ.get("HF_ENDPOINT")
    if explicit:
        return explicit.rstrip("/")
    custom = os.environ.get("PIXTORM_HF_ENDPOINTS")
    if custom:
        endpoints = [e.strip().rstrip("/") for e in custom.split(",") if e.strip()]
    else:
        endpoints = DEFAULT_ENDPOINTS
    if not endpoints:
        return DEFAULT_ENDPOINTS[0]
    # Try in order (Hugging Face first, then the China mirror); the first reachable host wins.
    for endpoint in endpoints:
        if probe_endpoint(endpoint, repo_id) is not None:
            emit({"event": "probe", "url": endpoint, "reachable": True})
            return endpoint
        emit({"event": "probe", "url": endpoint, "reachable": False})
    return endpoints[0]


def main(argv: list[str]) -> int:
    if len(argv) not in (4, 5) or argv[1] != "download":
        print("usage: model_manager.py download <repo_id> <local_dir> [patterns_json]", file=sys.stderr)
        return 2
    repo_id, local_dir = argv[2], argv[3]
    patterns = None
    if len(argv) == 5:
        try:
            patterns = json.loads(argv[4])
        except Exception as exc:  # noqa: BLE001
            print(f"invalid patterns: {exc}", file=sys.stderr)
            return 2

    endpoint = pick_endpoint(repo_id)
    os.environ["HF_ENDPOINT"] = endpoint
    emit({"event": "endpoint", "url": endpoint})
    try:
        from huggingface_hub import HfApi, snapshot_download
    except Exception as exc:  # noqa: BLE001
        print(f"huggingface_hub is not available: {exc}", file=sys.stderr)
        return 1

    os.makedirs(local_dir, exist_ok=True)
    emit({"event": "progress", "percent": 0, "bytes": 0, "total": 0})
    api = HfApi()
    total = remote_total(api, repo_id)

    stop = threading.Event()

    def poll() -> None:
        last = -1
        while not stop.is_set():
            current = dir_size(local_dir)
            if total > 0:
                pct = min(99, int(current * 100 / total))
            else:
                pct = 0
            if pct != last:
                emit({"event": "progress", "percent": pct, "bytes": current, "total": total})
                last = pct
            stop.wait(0.35)

    watcher = threading.Thread(target=poll, daemon=True)
    watcher.start()
    try:
        path = snapshot_download(repo_id=repo_id, local_dir=local_dir, allow_patterns=patterns)
    except Exception as exc:  # noqa: BLE001
        stop.set()
        watcher.join(timeout=1.0)
        print(f"snapshot_download({repo_id}) failed: {exc}", file=sys.stderr)
        return 1
    stop.set()
    watcher.join(timeout=1.0)
    emit({"event": "progress", "percent": 100, "bytes": dir_size(local_dir), "total": total})
    emit({"event": "done", "path": path})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
