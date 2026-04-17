import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import webbrowser
import urllib.request


HOST = "127.0.0.1"
PORT = 5000
URL = f"http://{HOST}:{PORT}/"
CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]


def find_chrome():
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        CHROME_CANDIDATES.append(Path(local_appdata) / "Google/Chrome/Application/chrome.exe")

    for path in CHROME_CANDIDATES:
        if path.exists():
            return path
    return None


def open_url():
    chrome_path = find_chrome()
    if chrome_path:
        subprocess.Popen([str(chrome_path), URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return

    webbrowser.open(URL)


def is_server_running():
    try:
        with socket.create_connection((HOST, PORT), timeout=0.8):
            return True
    except OSError:
        return False


def server_responds():
    try:
        with urllib.request.urlopen(URL, timeout=1.2) as response:
            return response.status == 200
    except Exception:
        return False


def get_listener_pid():
    try:
        output = subprocess.check_output(
            ["netstat", "-ano", "-p", "tcp"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
    except Exception:
        return None

    for line in output.splitlines():
        line = line.strip()
        if f"{HOST}:{PORT}" in line and "LISTENING" in line:
            parts = line.split()
            if parts:
                try:
                    return int(parts[-1])
                except ValueError:
                    return None
    return None


def terminate_listener():
    pid = get_listener_pid()
    if not pid:
        return

    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.8)
    except Exception:
        pass


def main():
    root = Path(__file__).resolve().parent
    os.chdir(root)

    if is_server_running() and server_responds():
        terminate_listener()

    threading.Thread(target=lambda: (time.sleep(1.2), open_url()), daemon=True).start()

    from app import app

    app.run(debug=False, host=HOST, port=PORT, use_reloader=False)


if __name__ == "__main__":
    main()
