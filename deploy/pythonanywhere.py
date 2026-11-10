"""WSGI entry point for a verified PythonAnywhere subdomain."""
import re

from werkzeug.middleware.proxy_fix import ProxyFix

from community_server import create_community


def create_application(hostname):
    hostname = hostname.strip().lower()
    if not re.fullmatch(r'[a-z0-9-]+(?:\.eu)?\.pythonanywhere\.com', hostname):
        raise ValueError('Enter the hostname shown in the PythonAnywhere Web tab.')
    app = create_community()
    app.config.update(PUBLIC_ORIGIN=f'https://{hostname}', TRUSTED_HOSTS=[hostname])
    # PythonAnywhere documents that the last X-Forwarded-For value is its peer address.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=0)
    return app
