"""Start the QuizRush server and open this computer's host/player window."""
import socket
import subprocess
import sys
import time
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
SERVER_FILE = FOLDER / "server.py"
PORT = 5055


def wait_for_server(process):
    """Wait until the local TCP server is ready, or report startup failure."""
    for _ in range(50):
        if process.poll() is not None:
            raise RuntimeError("The server stopped before it became ready. Check the server message above.")
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("The server did not start. Port 5055 may already be in use.")


def main():
    print("Starting QuizRush server...")
    server = subprocess.Popen([sys.executable, str(SERVER_FILE)], cwd=FOLDER)
    try:
        wait_for_server(server)
        print("Server is ready. Opening your host/player window...")
        # Import after starting the server; client.main() opens the Tkinter game window.
        import client
        client.main()
    except (OSError, RuntimeError) as error:
        print("Could not start QuizRush:", error)
        input("Press Enter to close...")
    finally:
        if server.poll() is None:
            print("Stopping QuizRush server...")
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    main()
