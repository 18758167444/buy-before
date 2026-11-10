"""Separate Flask entry point for the invite-only community."""
import argparse
import os
from pathlib import Path
import secrets

from app import create_app


INSTANCE = Path(__file__).resolve().parent / 'instance'


def create_community(*, https=True, trust_cloudflare=False):
    invite = os.environ.get('BUYBEFORE_INVITE_CODE')
    if invite is None:
        INSTANCE.mkdir(exist_ok=True)
        invite_path = INSTANCE / 'community-invite.txt'
        try:
            with invite_path.open('x', encoding='ascii') as file:
                file.write(secrets.token_urlsafe(18) + '\n')
        except FileExistsError:
            pass
        invite = invite_path.read_text(encoding='ascii').strip()
    return create_app({
        'COMMUNITY_MODE': True,
        'INVITE_CODE': invite,
        'DATABASE': os.environ.get('BUYBEFORE_COMMUNITY_DB', str(INSTANCE / 'community.sqlite')),
        'SECRET_KEY': os.environ.get('BUYBEFORE_COMMUNITY_SECRET'),
        'SESSION_COOKIE_SECURE': https,
        'TRUST_CLOUDFLARE': trust_cloudflare,
    })


if __name__ == '__main__':
    from waitress import serve

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8771)
    parser.add_argument('--cloudflare', action='store_true', help='HTTPS via a trusted local Cloudflare Tunnel')
    args = parser.parse_args()
    community = create_community(https=args.cloudflare, trust_cloudflare=args.cloudflare)
    serve(community, host='127.0.0.1', port=args.port, threads=4,
          url_scheme='https' if args.cloudflare else 'http',
          max_request_body_size=64 * 1024)
