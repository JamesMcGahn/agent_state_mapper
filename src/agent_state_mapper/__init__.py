from .app import App
from tomllib import TOMLDecodeError


def main() -> None:
    app = App()
    try:

        app.run()
    except KeyboardInterrupt as e:
        app.cli.print_status("Exiting Application.")
        raise SystemExit(130) from e
    except TOMLDecodeError as e:
        app.cli.print_error(f"Error: {e}")
        raise SystemExit(1) from e
    finally:
        app._http_session.close()
