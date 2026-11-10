"""Local organizer issues codes. Community members redeem them once."""
import hashlib
import secrets
import time

from werkzeug.security import generate_password_hash


RESET_MINUTES = 15


def _code_hash(code):
    return hashlib.sha256(code.encode('utf-8')).hexdigest()


def issue_reset_code(connection, username):
    code = secrets.token_urlsafe(18)
    expires = int(time.time()) + RESET_MINUTES * 60
    with connection:
        result = connection.execute('''INSERT INTO password_resets (user_id, code_hash, expires_at)
            SELECT id, ?, ? FROM users WHERE username=?
            ON CONFLICT(user_id) DO UPDATE SET code_hash=excluded.code_hash, expires_at=excluded.expires_at''',
            (_code_hash(code), expires, username))
        if result.rowcount != 1:
            raise LookupError('未找到该用户名。')
    return code


def reset_password(connection, username, code, password):
    digest = _code_hash(code)
    row = connection.execute('''SELECT r.user_id, r.code_hash, r.expires_at FROM password_resets r
        JOIN users u ON u.id=r.user_id WHERE u.username=?''', (username,)).fetchone()
    if not row or row['expires_at'] <= int(time.time()) or not secrets.compare_digest(row['code_hash'], digest):
        return False
    password_hash = generate_password_hash(password)
    with connection:
        claimed = connection.execute('DELETE FROM password_resets WHERE user_id=? AND code_hash=? AND expires_at>?',
                                     (row['user_id'], digest, int(time.time())))
        if claimed.rowcount != 1:
            return False
        connection.execute('UPDATE users SET password_hash=?, auth_version=auth_version+1 WHERE id=?',
                           (password_hash, row['user_id']))
    return True
