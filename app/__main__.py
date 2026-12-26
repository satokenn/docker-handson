"""アプリケーションの起動（python -m app）．DBが無くても起動する．"""

from __future__ import annotations

from . import create_app


def main() -> None:
    app = create_app()
    config = app.config["APP_CONFIG"]
    app.run(host="0.0.0.0", port=config.app_port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
