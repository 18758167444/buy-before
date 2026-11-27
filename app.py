"""Purchasing discussions, with separate demonstration and community modes."""
import math
import os
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timezone
from pathlib import Path
from flask import Flask, current_app, jsonify, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash
from db import get_db, close_db, init_db
from password_reset import reset_password

POST_FIELDS = {'title', 'price', 'budget', 'purpose', 'reason', 'alternatives', 'category'}
STARTING_STANCES = {'buy', 'wait', 'skip', 'undecided'}
DECISION_FIELDS = {'status', 'decision_reason', 'feedback', 'review_on'}
COMMENT_FIELDS = {'body', 'stance', 'experience', 'sticker'}
TRIAL_PLAN_FIELDS = {'plan', 'expected'}
TRIAL_RESULT_FIELDS = {'actual', 'note'}
STICKER_IDS = {'hold', 'following', 'thanks', 'agree', 'useful', 'trying'}
CATEGORIES = {'数码设备', '宿舍生活', '学习用品', '兴趣爱好', '其他'}


class ApiError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def now():
    return datetime.now(timezone.utc).isoformat()


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return session['csrf_token']


def current_user():
    row = get_db().execute('SELECT id,username,name,auth_version FROM users WHERE id=?',
                           (session.get('user_id'),)).fetchone()
    if not row or row['auth_version'] != session.get('auth_version', 0):
        return None
    return {'id': row['id'], 'username': row['username'], 'name': row['name']}


def require_user():
    user = current_user()
    if not user:
        raise ApiError('请先登录，再参与讨论。', 401)
    return user['id']


def sign_in(user_id, auth_version=0):
    session.clear()
    session['user_id'] = user_id
    session['auth_version'] = auth_version
    user = current_user()
    if user is None:
        session.clear()
        raise ApiError('密码已更新，请重新登录。', 401)
    return jsonify(user=user, csrf_token=csrf_token())


def normalized_username(value):
    username = text_field(value, '用户名', 24).lower()
    if not re.fullmatch(r'[a-z0-9_]{3,24}', username):
        raise ApiError('用户名须为3至24位英文字母、数字或下划线。')
    return username


def validate_new_password(value):
    if not isinstance(value, str) or not 8 <= len(value) <= 128 or not value.strip():
        raise ApiError('请输入8至128个字符的密码。')
    return value


def limit_auth_attempt(key, limit):
    window = int(time.time() // 300)
    conn = get_db()
    with conn:
        conn.execute('DELETE FROM auth_attempts WHERE window < ?', (window - 1,))
        count = conn.execute('''INSERT INTO auth_attempts VALUES (?, ?, 1)
            ON CONFLICT(key) DO UPDATE SET window=excluded.window,
            count=CASE WHEN auth_attempts.window=excluded.window THEN auth_attempts.count+1 ELSE 1 END
            RETURNING count''', (key, window)).fetchone()['count']
    if count > limit:
        raise ApiError('尝试次数过多，请等待几分钟后再试。', 429)


def body(allowed, required=()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError('请求内容必须是 JSON 对象。')
    if set(data) - set(allowed):
        raise ApiError('请求包含不允许修改的字段。')
    if set(required) - set(data):
        raise ApiError('请填写所有必填项。')
    return data


def text_field(value, label, maximum, optional=False):
    if not isinstance(value, str):
        raise ApiError(f'{label}必须是文本。')
    value = value.strip()
    if (not optional and not value) or len(value) > maximum:
        raise ApiError(f'{label}请填写{"0" if optional else "1"}—{maximum}个字符。')
    return value


def choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise ApiError(f'请选择有效的{label}。')
    return value


def validate_post(data):
    result = {}
    for key, value in data.items():
        if key in ('price', 'budget'):
            if key == 'budget' and value is None:
                result[key] = None
                continue
            if type(value) not in (int, float) or not 0 <= value <= 10000000 or not math.isfinite(value):
                raise ApiError('金额必须是 0—10000000 之间的有效数字。')
            result[key] = value
        elif key == 'category':
            result[key] = choice(value, CATEGORIES, '分类')
        elif key == 'starting_stance':
            result[key] = choice(value, STARTING_STANCES, '发起时倾向')
        elif key == 'status':
            result[key] = choice(value, {'considering', 'bought', 'paused', 'skipped'}, '决定状态')
        elif key == 'review_on':
            if value is None:
                result[key] = None
                continue
            if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ApiError('回访日期须为 YYYY-MM-DD 格式。')
            try:
                parsed = date.fromisoformat(value)
            except ValueError as exc:
                raise ApiError('请选择有效的回访日期。') from exc
            if not date(2000, 1, 1) <= parsed <= date(2100, 12, 31):
                raise ApiError('回访日期须在 2000 至 2100 年之间。')
            result[key] = value
        else:
            labels = {'title': '标题', 'purpose': '使用场景', 'reason': '犹豫原因', 'alternatives': '替代方案', 'decision_reason': '决定理由', 'feedback': '使用反馈'}
            maximum = 80 if key == 'title' else (2000 if key in DECISION_FIELDS else 1000)
            result[key] = text_field(value, labels[key], maximum, key == 'alternatives' or key in DECISION_FIELDS)
    return result


def validate_comment(data):
    result = {}
    for key, value in data.items():
        if key == 'body':
            result[key] = text_field(value, '建议内容', 2000, optional=True)
        elif key == 'stance':
            result[key] = choice(value, {'buy', 'wait', 'alternative', 'question'}, '建议方向')
        elif key == 'experience':
            result[key] = choice(value, {'used', 'not_used'}, '使用经历')
        elif key == 'sticker':
            result[key] = None if value is None else choice(value, STICKER_IDS, '表情包')
    return result


def require_comment_content(message, sticker):
    if not message and sticker is None:
        raise ApiError('请写一点内容，或者选一个表情包。')


POST_SELECT = '''SELECT p.*,u.name AS author_name,
    (SELECT count(*) FROM comments c WHERE c.post_id=p.id) AS comment_count
    FROM posts p JOIN users u ON u.id=p.author_id'''
COMMENT_SELECT = '''SELECT c.*,u.name AS author_name FROM comments c
    JOIN users u ON u.id=c.author_id'''


def serialize(row):
    result = dict(row)
    for key in ('is_demo', 'helpful'):
        if key in result:
            result[key] = bool(result[key])
    return result


def conceal_unresolved_stance(post, viewer_id):
    if post['starting_stance'] in STARTING_STANCES and post['author_id'] != viewer_id and post['status'] == 'considering':
        post['starting_stance'] = None
    return post


def get_post(post_id):
    row = get_db().execute(POST_SELECT + ' WHERE p.id=?', (post_id,)).fetchone()
    if not row:
        raise ApiError('这条讨论不存在或已被删除。', 404)
    return serialize(row)


def get_comment(comment_id):
    row = get_db().execute(COMMENT_SELECT + ' WHERE c.id=?', (comment_id,)).fetchone()
    if not row:
        raise ApiError('这条建议不存在或已被删除。', 404)
    return serialize(row)


def get_trial(post_id):
    row = get_db().execute('''SELECT plan, expected, actual, note, source_comment_id
        FROM purchase_trials WHERE post_id=?''', (post_id,)).fetchone()
    return dict(row) if row else None


def trial_count(value, label, minimum):
    if type(value) is not int or not minimum <= value <= 999:
        raise ApiError(f'{label}须为 {minimum}—999 之间的整数。')
    return value


def trial_previous(value, fields):
    if not isinstance(value, dict) or value.keys() != fields:
        raise ApiError('请刷新并重新打开表单，确认要更改的记录。')
    if fields == TRIAL_PLAN_FIELDS:
        text_field(value['plan'], '原试验方法', 300)
        trial_count(value['expected'], '原预计次数', 1)
    else:
        text_field(value['note'], '原试验发现', 500)
        trial_count(value['actual'], '原实际次数', 0)
    return value


def require_current_trial(trial, previous):
    if any(trial[key] != value for key, value in previous.items()):
        raise ApiError('小实验已在其他页面更新，请刷新后核对并重新填写。', 409)


def require_owner(author_id, user_id):
    if author_id != user_id:
        raise ApiError('只有内容作者可以执行此操作。', 403)


def update_record(table, record_id, data):
    # Keys are exclusively server-validated field names, never raw request keys.
    assignments = ','.join(f'{key}=?' for key in data)
    get_db().execute(f'UPDATE {table} SET {assignments} WHERE id=?', (*data.values(), record_id))


def create_app(test_config=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config.update(DATABASE=os.environ.get('BUYBEFORE_DB', str(Path(app.instance_path) / 'buybefore.sqlite')),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      MAX_CONTENT_LENGTH=64 * 1024, COMMUNITY_MODE=False,
                      TRUST_CLOUDFLARE=False)
    if test_config:
        app.config.update(test_config)
    community = app.config['COMMUNITY_MODE']
    if community:
        app.config['SESSION_COOKIE_NAME'] = 'buybefore_community'
    if not app.config.get('SECRET_KEY'):
        secret_name = 'community-session-secret' if community else 'session-secret'
        secret_path = Path(app.instance_path) / secret_name
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with secret_path.open('x', encoding='ascii') as file:
                file.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        app.config['SECRET_KEY'] = secret_path.read_text(encoding='ascii').strip()
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    @app.errorhandler(ApiError)
    def api_error(error):
        return jsonify(error=error.message), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {400: '请求格式不正确。', 404: '页面或内容不存在。', 405: '不支持此操作方式。', 413: '提交内容过大。'}
        return jsonify(error=messages.get(error.code, '请求无法完成。')), error.code

    @app.before_request
    def protect_mutations():
        if request.path.startswith('/api/') and request.method in {'POST', 'PATCH', 'PUT', 'DELETE'}:
            origin = request.headers.get('Origin')
            allowed_origin = app.config.get('PUBLIC_ORIGIN') or request.host_url.rstrip('/')
            if origin and origin != allowed_origin:
                raise ApiError('不允许跨站提交。', 403)
            expected, supplied = session.get('csrf_token'), request.headers.get('X-CSRF-Token')
            if not expected or not supplied or not supplied.isascii() or not secrets.compare_digest(expected, supplied):
                raise ApiError('会话验证已失效，请刷新页面后重试。', 403)
            if not request.is_json:
                raise ApiError('请使用 JSON 格式提交。')

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        if community:
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        if request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    def index():
        return app.send_static_file('index.html')

    @app.get('/api/session')
    def get_session():
        return jsonify(user=current_user(), csrf_token=csrf_token(), community=community)

    def client_address():
        if current_app.config['TRUST_CLOUDFLARE']:
            return (request.headers.get('CF-Connecting-IP') or request.remote_addr or 'unknown')[:64]
        return request.remote_addr or 'unknown'

    @app.post('/api/register')
    def register():
        if not community:
            raise ApiError('请从社区入口注册。', 404)
        fields = {'username', 'name', 'password'}
        # Older open tabs may still send the retired field.
        data = body(fields | {'invite'}, fields)
        limit_auth_attempt(f'register-ip:{client_address()}', 20)
        username = normalized_username(data['username'])
        if re.fullmatch(r'demo\d+', username):
            raise ApiError('此用户名不可用。')
        name = text_field(data['name'], '昵称', 24)
        password = validate_new_password(data['password'])
        password_hash = generate_password_hash(password)
        connection = get_db()
        try:
            with connection:
                cursor = connection.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)',
                                            (username, name, password_hash))
        except sqlite3.IntegrityError as exc:
            raise ApiError('这个用户名已被使用。', 409) from exc
        return sign_in(cursor.lastrowid), 201

    @app.post('/api/login')
    def login():
        data = body({'username', 'password'}, {'username', 'password'})
        if community:
            username = normalized_username(data['username'])
            limit_auth_attempt(f'login-ip:{client_address()}', 60)
            limit_auth_attempt(f'login-user:{username}', 10)
            password = data['password']
            if not isinstance(password, str) or not 1 <= len(password) <= 128:
                raise ApiError('请输入有效密码。')
        else:
            username = text_field(data['username'], '用户名', 80)
            password = text_field(data['password'], '密码', 200)
        user = get_db().execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if not user or not check_password_hash(user['password_hash'], password):
            raise ApiError('用户名或密码不正确。', 401)
        return sign_in(user['id'], user['auth_version'])

    @app.post('/api/reset-password')
    def recover_account():
        if not community:
            raise ApiError('请从社区入口重置密码。', 404)
        fields = {'username', 'code', 'password'}
        data = body(fields, fields)
        username = normalized_username(data['username'])
        limit_auth_attempt(f'reset-ip:{client_address()}', 30)
        code = text_field(data['code'], '重置码', 128)
        password = validate_new_password(data['password'])
        if not reset_password(get_db(), username, code, password):
            raise ApiError('重置码无效或已过期，请联系管理员重新领取。')
        session.clear()
        return jsonify(ok=True, csrf_token=csrf_token())

    @app.post('/api/logout')
    def logout():
        body(set())
        session.clear()
        return jsonify(ok=True, csrf_token=csrf_token())

    @app.get('/api/posts')
    def posts():
        viewer = require_user() if community else current_user()
        viewer_id = viewer if community else (viewer['id'] if viewer else None)
        rows = get_db().execute(POST_SELECT + ' ORDER BY p.created_at DESC,p.id DESC').fetchall()
        return jsonify(posts=[conceal_unresolved_stance(serialize(row), viewer_id) for row in rows])

    @app.get('/api/posts/<int:post_id>')
    def post_detail(post_id):
        viewer = require_user() if community else current_user()
        viewer_id = viewer if community else (viewer['id'] if viewer else None)
        post = conceal_unresolved_stance(get_post(post_id), viewer_id)
        rows = get_db().execute(COMMENT_SELECT + ' WHERE c.post_id=? ORDER BY c.created_at,c.id', (post_id,)).fetchall()
        return jsonify(post=post, comments=[serialize(row) for row in rows], trial=get_trial(post_id))

    @app.post('/api/posts')
    def create_post():
        uid = require_user()
        data = validate_post(body(POST_FIELDS | {'starting_stance'}, POST_FIELDS - {'budget', 'alternatives'}))
        data.setdefault('starting_stance', 'unrecorded')
        stamp = now()
        connection = get_db()
        with connection:
            cursor = connection.execute('''INSERT INTO posts
                (author_id,title,price,budget,purpose,reason,alternatives,category,starting_stance,created_at,updated_at,is_demo)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''', (uid, data['title'], data['price'], data.get('budget'), data['purpose'], data['reason'], data.get('alternatives', ''), data['category'], data['starting_stance'], stamp, stamp, not community))
        return jsonify(post=get_post(cursor.lastrowid)), 201

    @app.patch('/api/posts/<int:post_id>')
    def edit_post(post_id):
        uid = require_user()
        post = get_post(post_id)
        require_owner(post['author_id'], uid)
        data = validate_post(body(POST_FIELDS | DECISION_FIELDS))
        if not data:
            raise ApiError('请提供要修改的内容。')
        data['updated_at'] = now()
        with get_db():
            update_record('posts', post_id, data)
        return jsonify(post=get_post(post_id))

    @app.delete('/api/posts/<int:post_id>')
    def delete_post(post_id):
        uid = require_user()
        require_owner(get_post(post_id)['author_id'], uid)
        body(set())
        connection = get_db()
        with connection:
            connection.execute('DELETE FROM posts WHERE id=?', (post_id,))
        return jsonify(ok=True)

    @app.post('/api/posts/<int:post_id>/trial')
    def start_trial(post_id):
        uid = require_user()
        data = body(TRIAL_PLAN_FIELDS | {'source_comment_id'}, TRIAL_PLAN_FIELDS)
        plan = text_field(data['plan'], '试验方法', 300)
        expected = trial_count(data['expected'], '预计次数', 1)
        source = data.get('source_comment_id')
        if source is not None and (type(source) is not int or not 0 < source < 2**63):
            raise ApiError('建议来源无效。')
        connection = get_db()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            require_owner(get_post(post_id)['author_id'], uid)
            if source is not None:
                advice = connection.execute('''SELECT 1 FROM comments
                    WHERE id=? AND post_id=? AND author_id<>? AND length(body)>0''',
                    (source, post_id, uid)).fetchone()
                if not advice:
                    raise ApiError('请选择本帖中其他成员留下的文字建议。')
            cursor = connection.execute('''INSERT INTO purchase_trials
                (post_id, plan, expected, source_comment_id) VALUES (?, ?, ?, ?)
                ON CONFLICT(post_id) DO NOTHING''', (post_id, plan, expected, source))
            if cursor.rowcount == 0:
                raise ApiError('这条讨论已经有小实验，刷新即可查看。', 409)
            trial = get_trial(post_id)
        return jsonify(trial=trial), 201

    @app.patch('/api/posts/<int:post_id>/trial')
    def edit_trial_plan(post_id):
        uid = require_user()
        fields = TRIAL_PLAN_FIELDS | {'previous'}
        data = body(fields, fields)
        plan = text_field(data['plan'], '试验方法', 300)
        expected = trial_count(data['expected'], '预计次数', 1)
        previous = trial_previous(data['previous'], TRIAL_PLAN_FIELDS)
        connection = get_db()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            require_owner(get_post(post_id)['author_id'], uid)
            trial = get_trial(post_id)
            if trial is None or trial['actual'] is not None:
                raise ApiError('只有进行中的小实验可以修改计划。请刷新查看。', 409)
            require_current_trial(trial, previous)
            connection.execute('UPDATE purchase_trials SET plan=?, expected=? WHERE post_id=?',
                               (plan, expected, post_id))
            trial = get_trial(post_id)
        return jsonify(trial=trial)

    @app.route('/api/posts/<int:post_id>/trial/result', methods=['POST', 'PATCH'])
    def save_trial_result(post_id):
        uid = require_user()
        editing = request.method == 'PATCH'
        fields = TRIAL_RESULT_FIELDS | {'previous'}
        data = body(fields, fields if editing else TRIAL_RESULT_FIELDS)
        actual = trial_count(data['actual'], '实际次数', 0)
        note = text_field(data['note'], '试验发现', 500)
        previous = {}
        if 'previous' in data:
            previous = trial_previous(data['previous'], TRIAL_RESULT_FIELDS if editing else TRIAL_PLAN_FIELDS)
        connection = get_db()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            require_owner(get_post(post_id)['author_id'], uid)
            trial = get_trial(post_id)
            if trial is None:
                raise ApiError('请先创建小实验。', 409)
            if editing and trial['actual'] is None:
                raise ApiError('小实验还没有记录结果。请刷新查看。', 409)
            if not editing and trial['actual'] is not None:
                raise ApiError('已经填过结果，请刷新后使用更正入口。', 409)
            require_current_trial(trial, previous)
            connection.execute('UPDATE purchase_trials SET actual=?, note=? WHERE post_id=?',
                               (actual, note, post_id))
            trial = get_trial(post_id)
        return jsonify(trial=trial)

    @app.post('/api/posts/<int:post_id>/comments')
    def create_comment(post_id):
        uid = require_user()
        payload = body(COMMENT_FIELDS | {'parent_id'}, {'stance', 'experience'})
        parent_id = payload.pop('parent_id', None)
        if parent_id is not None and (type(parent_id) is not int or not 0 < parent_id < 2**63):
            raise ApiError('回复对象无效。')
        data = validate_comment(payload)
        message, sticker = data.get('body', ''), data.get('sticker')
        require_comment_content(message, sticker)
        connection = get_db()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            get_post(post_id)
            if parent_id is not None:
                parent = connection.execute('SELECT post_id FROM comments WHERE id=?', (parent_id,)).fetchone()
                if parent is None or parent['post_id'] != post_id:
                    raise ApiError('这条回复已删除，或不属于当前讨论。')
            cursor = connection.execute('''INSERT INTO comments
                (post_id,author_id,body,stance,experience,created_at,parent_id,sticker,is_demo) VALUES (?,?,?,?,?,?,?,?,?)''',
                (post_id, uid, message, data['stance'], data['experience'], now(), parent_id, sticker, not community))
        return jsonify(comment=get_comment(cursor.lastrowid)), 201

    @app.patch('/api/comments/<int:comment_id>')
    def edit_comment(comment_id):
        uid = require_user()
        data = body(COMMENT_FIELDS | {'helpful'})
        if not data:
            raise ApiError('请提供要修改的内容。')
        connection = get_db()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            comment = get_comment(comment_id)
            if 'helpful' in data:
                if len(data) != 1 or type(data['helpful']) is not bool:
                    raise ApiError('有帮助标记必须单独提交布尔值。')
                require_owner(get_post(comment['post_id'])['author_id'], uid)
            else:
                require_owner(comment['author_id'], uid)
                data = validate_comment(data)
                require_comment_content(data.get('body', comment['body']), data.get('sticker', comment['sticker']))
            update_record('comments', comment_id, data)
        return jsonify(comment=get_comment(comment_id))

    @app.delete('/api/comments/<int:comment_id>')
    def delete_comment(comment_id):
        uid = require_user()
        require_owner(get_comment(comment_id)['author_id'], uid)
        body(set())
        connection = get_db()
        with connection:
            connection.execute('DELETE FROM comments WHERE id=?', (comment_id,))
        return jsonify(ok=True)

    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=int(os.environ.get('PORT', '8765')), debug=False)
