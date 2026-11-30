"""python -m api [--port 8000] [--reload]: serve the API and the built frontend."""

import argparse

import uvicorn

if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m api")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")  # local only by default; nothing is published
    ap.add_argument("--reload", action="store_true")
    args = ap.parse_args()
    uvicorn.run("api.main:app", host=args.host, port=args.port, reload=args.reload)
