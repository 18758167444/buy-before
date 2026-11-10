"""Launch the local application and open its page after a readiness check."""
import os
from pathlib import Path
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
PORT = int(os.environ.get('PORT', '8765'))
URL = f'http://127.0.0.1:{PORT}'

def ready():
    try:
        with urllib.request.urlopen(URL, timeout=1) as res:
            return '买前想想'.encode() in res.read()
    except Exception:
        return False

def open_when_ready():
    for _ in range(40):
        if ready():
            webbrowser.open(URL)
            return
        time.sleep(.25)

if __name__ == '__main__':
    if ready():
        print('Application already running: ' + URL)
        webbrowser.open(URL)
    else:
        from app import create_app
        print('Keep this window open while using the application. Press Ctrl+C to stop.')
        threading.Thread(target=open_when_ready, daemon=True).start()
        create_app().run(host='127.0.0.1', port=PORT, debug=False)
