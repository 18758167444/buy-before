"""Generate a password reset code on the host computer for a verified member."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import ApiError, normalized_username
from community_server import create_community
from db import get_db
from password_reset import RESET_MINUTES, issue_reset_code


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('username', nargs='?')
    args = parser.parse_args()
    try:
        username = normalized_username(args.username if args.username is not None else input('请输入注册时的用户名: '))
        with create_community().app_context():
            code = issue_reset_code(get_db(), username)
    except (ApiError, LookupError) as error:
        raise SystemExit(str(error.message if isinstance(error, ApiError) else error)) from None
    print(f'一次性重置码（{RESET_MINUTES} 分钟内有效）')
    print(code)
    print('请仅交给已核实身份的账号本人。')
