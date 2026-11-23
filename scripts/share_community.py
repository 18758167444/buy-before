"""Run the community and create a temporary HTTPS link."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
INSTANCE = ROOT / 'instance'
URL_RE = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com\b')


def locate_cloudflared():
    binary = shutil.which('cloudflared')
    if binary:
        return binary
    bundled = INSTANCE / 'tools' / 'cloudflared.exe'
    if bundled.is_file():
        return str(bundled)
    raise SystemExit('Install cloudflared from https://developers.cloudflare.com/tunnel/downloads/ first.')


def stop(child):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def run(port):
    binary = locate_cloudflared()
    INSTANCE.mkdir(exist_ok=True)
    origin = f'http://127.0.0.1:{port}'
    tunnel_log = INSTANCE / 'community-tunnel.log'
    url_file = INSTANCE / 'community-url.txt'
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    tunnel = server = None
    with (INSTANCE / 'community-server.log').open('w', encoding='utf-8') as server_log, tunnel_log.open('w', encoding='utf-8') as tunnel_out:
        try:
            server = subprocess.Popen([sys.executable, 'community_server.py', '--port', str(port), '--cloudflare'],
                                      cwd=ROOT, stdout=server_log, stderr=server_log, creationflags=flags)
            for _ in range(40):
                if server.poll() is not None:
                    raise RuntimeError('Community server failed. See instance/community-server.log.')
                try:
                    with urlopen(origin + '/api/session', timeout=1) as response:
                        if b'"community":true' in response.read():
                            break
                except OSError:
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError('Community server did not respond.')

            tunnel = subprocess.Popen([binary, 'tunnel', '--no-autoupdate', '--protocol', 'http2', '--url', origin],
                                      cwd=ROOT, stdout=tunnel_out, stderr=tunnel_out, creationflags=flags)
            for _ in range(120):
                if tunnel.poll() is not None:
                    raise RuntimeError('Tunnel exited. See instance/community-tunnel.log.')
                match = URL_RE.search(tunnel_log.read_text(encoding='utf-8', errors='replace'))
                if match:
                    url = match.group()
                    url_file.write_text(url + '\n', encoding='ascii')
                    print(f'Temporary community URL: {url}', flush=True)
                    print('Visitors can register or sign in to browse the community. Press Ctrl+C to stop sharing.',
                          flush=True)
                    break
                time.sleep(.5)
            else:
                raise RuntimeError('Tunnel did not return a URL. See instance/community-tunnel.log.')
            while tunnel.poll() is None and server.poll() is None:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            stop(tunnel)
            stop(server)
            url_file.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8771)
    run(parser.parse_args().port)
