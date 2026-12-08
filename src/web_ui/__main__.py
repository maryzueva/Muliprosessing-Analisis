"""Run the local interface: python -m web_ui."""
import argparse
from .app import create_app


def main():
    parser = argparse.ArgumentParser(description="Локальний вебінтерфейс аналізу WAV")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", default=".mlt-web")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    create_app(args.data_dir).run(host="127.0.0.1", port=args.port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
