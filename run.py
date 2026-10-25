"""Start the bench simulator: python run.py, then open http://127.0.0.1:5000"""
import argparse
import webbrowser

from benchsim.app import create_app

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="P1 conveyor-drive bench simulator")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--db", default=None, help="SQLite file (default: bench.db next to run.py)")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    print(f"Bench simulator running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    create_app(args.db).run(host="127.0.0.1", port=args.port, threaded=True)
