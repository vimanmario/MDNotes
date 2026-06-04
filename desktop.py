"""
MDNotes – Desktop launcher cu pywebview
Ruleaza: python desktop.py

Dependente:
  pip install fastapi uvicorn pywebview
"""

import threading
import time
import webbrowser
import sys
import subprocess
import socket

PORT = 8765


def find_free_port():
    with socket.socket() as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def start_server(port: int):
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=port, log_level="warning")


def wait_for_server(port: int, timeout: float = 10.0):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def run_desktop():
    """Incearca sa deschida fereastra nativa cu pywebview."""
    try:
        import webview  # pip install pywebview
    except ImportError:
        print("[desktop] pywebview nu este instalat. Deschid in browser...")
        return False

    url = f"http://127.0.0.1:{PORT}"
    window = webview.create_window(
        "MDNotes",
        url,
        width=1200,
        height=780,
        min_size=(800, 500),
        background_color="#0c0e14",
    )
    webview.start(debug=False)
    return True


def run_browser():
    """Fallback – deschide in browser sistem."""
    url = f"http://127.0.0.1:{PORT}"
    print(f"\n  MDNotes ruleaza la: {url}")
    print("  Apasa Ctrl+C pentru a opri.\n")
    time.sleep(0.5)
    webbrowser.open(url)


if __name__ == "__main__":
    port = PORT

    # Porneste serverul FastAPI intr-un thread separat
    server_thread = threading.Thread(
        target=start_server, args=(port,), daemon=True
    )
    server_thread.start()

    if not wait_for_server(port):
        print("Serverul nu a pornit. Verifica instalarea.")
        sys.exit(1)

    # Incearca pywebview, altfel browser
    if not run_desktop():
        run_browser()
        server_thread.join()
