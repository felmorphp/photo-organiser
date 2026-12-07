"""
run.py ? start the photo-organizer Flask server.

Usage:
    python run.py               # http://127.0.0.1:5000
    python run.py --port 8080   # custom port
"""

import argparse
from photo_organizer import create_app

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    app = create_app()
    print(f"\n  Photo Organizer running at  http://{args.host}:{args.port}\n")
    app.run(host=args.host, port=args.port, debug=True, threaded=True)
