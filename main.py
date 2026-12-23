import sys
import waitress
from src import app, init_db
from src.configman import config, get_master_token

def main():
    """Load config and run the production server."""
    token = get_master_token()
    if not token:
        sys.exit(
            "No master token set, so every request would be rejected. Set one with:\n"
            "  export CRISPY_TOKEN=\"$(openssl rand -hex 32)\""
        )

    # Load configuration from configman into Flask's app.config
    app.config['DB_PATH'] = config.get('path')
    app.config['MASTER_TOKEN'] = token

    # Initialize the database with the loaded config
    init_db()

    host = config.get('host', '127.0.0.1')
    port = config.get('port', 5000)

    print(f"CrispyDB is now running on {host}:{port}")
    try:
        waitress.serve(app, host=host, port=port)
    except (KeyboardInterrupt, EOFError):
        print("\nShutting down server.")
        sys.exit(0)

if __name__ == "__main__":
    main()
