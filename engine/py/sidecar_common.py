"""Tiny line-delimited JSON-RPC sidecar loop shared by Python model adapters."""
from __future__ import annotations

import json
import sys
import traceback


def serve(handler):
    protocol_out = sys.stdout
    sys.stdout = sys.stderr  # keep library prints away from the JSON-RPC pipe

    def emit(payload: dict) -> None:
        line = json.dumps({"notify": payload}, ensure_ascii=False)
        try:
            protocol_out.write(line + "\n")
            protocol_out.flush()
        except OSError:
            pass

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params") or {}
            result = handler(method, params, emit)
            resp = {"id": req_id, "result": result}
        except Exception as exc:  # noqa: BLE001 - report any model error back to the worker
            traceback.print_exc(file=sys.stderr)
            resp = {"id": req_id, "error": {"message": f"{type(exc).__name__}: {exc}"}}
        protocol_out.write(json.dumps(resp, ensure_ascii=False) + "\n")
        protocol_out.flush()
