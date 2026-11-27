from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_app_factory_exists():
    path = Path(__file__).resolve().parents[1] / 'app.py'
    assert path.exists(), 'Flask application factory is not implemented yet'


@pytest.fixture
def app(tmp_path):
    from app import create_app
    return create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'test.sqlite'),
                       'SECRET_KEY': 'test-secret'})


@pytest.fixture
def client(app):
    return app.test_client()


def mutate(client, method, path, data, **extra):
    token = client.get('/api/session').json['csrf_token']
    return client.open(path, method=method, json=data,
                       headers={'X-CSRF-Token': token, **extra})


def login(client, user='demo1'):
    response = mutate(client, 'POST', '/api/login',
                      {'username': user, 'password': 'ThinkFirst2026!'})
    assert response.status_code == 200
    return response.json['user']


def post_data(**updates):
    return dict(title='  想买一台平板  ', price=2999, budget=3500,
                purpose='上课记笔记', reason='担心闲置', alternatives='继续用纸笔',
                category='数码设备', **updates)


def new_post(client):
    response = mutate(client, 'POST', '/api/posts', post_data())
    assert response.status_code == 201
    return response.json['post']


def test_session_seed_and_login(client):
    assert client.get('/api/session').json['user'] is None
    posts = client.get('/api/posts').json['posts']
    assert len(posts) == 6 and all(p['is_demo'] for p in posts)
    assert sum(p['comment_count'] for p in posts) == 8
    assert any(p['status'] == 'bought' and p['feedback'] for p in posts)
    for username, name in [('demo1', '林同学'), ('demo2', '陈同学'), ('demo3', '周同学')]:
        user = login(client, username)
        assert user['name'] == name and 'password' not in user
    assert mutate(client, 'POST', '/api/logout', {}).status_code == 200
    assert client.get('/api/session').json['user'] is None


def test_auth_csrf_origin_and_json(client):
    assert client.post('/api/login', json={}).status_code == 403
    assert mutate(client, 'POST', '/api/posts', post_data()).status_code == 401
    assert mutate(client, 'POST', '/api/login', {'username': 'demo1', 'password': 'wrong'}).status_code == 401
    assert mutate(client, 'POST', '/api/login', {}, Origin='https://evil.example').status_code == 403
    token = client.get('/api/session').json['csrf_token']
    assert client.post('/api/login', data='username=demo1', headers={'X-CSRF-Token': token}).status_code == 400
    assert mutate(client, 'POST', '/api/login', []).status_code == 400
    for value in [None, [], {}, True, 9]:
        assert mutate(client, 'POST', '/api/login', {'username': value, 'password': 'x'}).status_code == 400


def test_post_lifecycle_ownership_and_restart(client, app):
    user = login(client)
    post = new_post(client)
    pid = post['id']
    assert post['title'] == '想买一台平板' and post['is_demo']
    assert post['author_id'] == user['id'] and post['status'] == 'considering'
    assert client.get('/api/posts').json['posts'][0]['id'] == pid
    other = app.test_client()
    login(other, 'demo2')
    for method, data in [('PATCH', {'title': '修改'}), ('DELETE', {})]:
        assert mutate(other, method, f'/api/posts/{pid}', data).status_code == 403
    response = mutate(client, 'PATCH', f'/api/posts/{pid}', {'status': 'bought', 'decision_reason': '借用后确认需求', 'feedback': '使用两周，确实需要'})
    assert response.json['post']['feedback'] == '使用两周，确实需要'
    from app import create_app
    restarted = create_app(dict(app.config)).test_client()
    assert restarted.get(f'/api/posts/{pid}').json['post']['status'] == 'bought'
    assert len(restarted.get('/api/posts').json['posts']) == 7
    assert mutate(client, 'DELETE', f'/api/posts/{pid}', {}).status_code == 200
    assert client.get(f'/api/posts/{pid}').status_code == 404


def test_starting_stance_is_saved_once_and_survives_restart(client, app):
    login(client)
    response = mutate(client, 'POST', '/api/posts', post_data(starting_stance='wait'))
    assert response.status_code == 201
    post = response.json['post']
    assert post['starting_stance'] == 'wait'
    peer = app.test_client()
    login(peer, 'demo2')
    path = f'/api/posts/{post["id"]}'
    assert peer.get(path).json['post']['starting_stance'] is None
    listed = {item['id']: item for item in peer.get('/api/posts').json['posts']}
    assert listed[post['id']]['starting_stance'] is None
    assert mutate(client, 'PATCH', path, {'status': 'paused'}).status_code == 200
    assert peer.get(path).json['post']['starting_stance'] == 'wait'
    assert mutate(client, 'PATCH', f'/api/posts/{post["id"]}',
                  {'starting_stance': 'skip'}).status_code == 400
    from app import create_app
    restarted = create_app(dict(app.config)).test_client()
    assert restarted.get(f'/api/posts/{post["id"]}').json['post']['starting_stance'] == 'wait'


@pytest.mark.parametrize('field,value', [
    ('title', ''), ('title', 'x' * 81), ('title', []), ('purpose', None),
    ('reason', {}), ('alternatives', False), ('price', True), ('price', []),
    ('price', '100'), ('price', -1), ('price', 10000001), ('price', float('inf')),
    ('price', float('nan')), ('price', 10**1000), ('budget', {}), ('category', []), ('category', '未知'),
    ('status', []), ('status', 'unknown'), ('author_id', 2), ('is_demo', True),
    ('feedback', 'x' * 2001), ('decision_reason', None), ('starting_stance', 'maybe'),
])
def test_post_validation(client, field, value):
    login(client)
    p = new_post(client)
    assert mutate(client, 'PATCH', f'/api/posts/{p["id"]}', {field: value}).status_code == 400
    if field in post_data() or field in ('author_id', 'is_demo', 'starting_stance'):
        data = post_data()
        data[field] = value
        assert mutate(client, 'POST', '/api/posts', data).status_code == 400


def test_missing_fields_and_empty_patch(client):
    login(client)
    for field in ('title', 'price', 'purpose', 'reason', 'category'):
        data = post_data()
        del data[field]
        assert mutate(client, 'POST', '/api/posts', data).status_code == 400
    data = post_data()
    del data['budget']
    assert mutate(client, 'POST', '/api/posts', data).json['post']['budget'] is None
    assert mutate(client, 'PATCH', '/api/posts/1', {}).status_code == 400


def test_comment_permissions_helpful_and_cascade(client, app):
    login(client)
    post = new_post(client)
    path = f'/api/posts/{post["id"]}'
    author = app.test_client()
    login(author, 'demo2')
    res = mutate(author, 'POST', path + '/comments', {'body': '  借用一周再决定  ', 'stance': 'wait', 'experience': 'used'})
    assert res.status_code == 201
    comment = res.json['comment']
    assert comment['body'] == '借用一周再决定' and comment['is_demo']
    cp = f'/api/comments/{comment["id"]}'
    assert client.get(path).json['post']['comment_count'] == 1
    assert mutate(client, 'PATCH', cp, {'body': '冒充评论者'}).status_code == 403
    assert mutate(client, 'DELETE', cp, {}).status_code == 403
    assert mutate(author, 'PATCH', cp, {'helpful': True}).status_code == 403
    assert mutate(client, 'PATCH', cp, {'helpful': True, 'body': '混合修改'}).status_code == 400
    assert mutate(client, 'PATCH', cp, {'helpful': 1}).status_code == 400
    assert mutate(client, 'PATCH', cp, {'helpful': True}).json['comment']['helpful'] is True
    assert mutate(author, 'PATCH', cp, {'body': '更新建议', 'stance': 'alternative', 'experience': 'not_used'}).json['comment']['body'] == '更新建议'
    assert mutate(client, 'DELETE', path, {}).status_code == 200
    assert mutate(author, 'DELETE', cp, {}).status_code == 404
    with app.app_context():
        from db import get_db
        assert get_db().execute('SELECT count(*) FROM comments WHERE post_id=?', (post['id'],)).fetchone()[0] == 0


@pytest.mark.parametrize('field,value', [('body', ''), ('body', 'x'*2001), ('body', []), ('stance', []), ('stance', 'bad'), ('experience', {}), ('experience', 'bad'), ('author_id', 1), ('helpful', True)])
def test_comment_validation(client, field, value):
    login(client)
    data = {'body': '建议', 'stance': 'wait', 'experience': 'used'}
    data[field] = value
    assert mutate(client, 'POST', '/api/posts/1/comments', data).status_code == 400


def test_missing_resources_and_static_security(client):
    login(client)
    assert client.get('/api/posts/99999').status_code == 404
    assert mutate(client, 'PATCH', '/api/posts/99999', {'title': 'x'}).status_code == 404
    assert mutate(client, 'POST', '/api/posts/99999/comments', {'body': 'x', 'stance': 'wait', 'experience': 'used'}).status_code == 404
    assert client.get('/static/../app.py').status_code == 404
    assert client.get('/instance/buybefore.sqlite').status_code == 404


def test_persistent_secret_and_hashed_passwords(tmp_path):
    from app import create_app
    config = {'TESTING': True, 'DATABASE': str(tmp_path / 'persistent.sqlite')}
    app = create_app(config)
    client = app.test_client()
    login(client)
    cookie = client.get_cookie('session')
    restarted = create_app(config)
    assert restarted.secret_key == app.secret_key
    second = restarted.test_client()
    second.set_cookie('session', cookie.value)
    assert second.get('/api/session').json['user']['username'] == 'demo1'
    with app.app_context():
        from db import get_db
        hashes = get_db().execute('SELECT password_hash FROM users').fetchall()
        assert all(row[0] != 'ThinkFirst2026!' and row[0].startswith('scrypt:') for row in hashes)


def test_comment_delete_and_update_validation(client):
    login(client)
    created = mutate(client, 'POST', '/api/posts/1/comments', {'body': '建议', 'stance': 'buy', 'experience': 'used'})
    path = f'/api/comments/{created.json["comment"]["id"]}'
    for data in [{}, {'body': None}, {'stance': []}, {'experience': False}, {'post_id': 3}]:
        assert mutate(client, 'PATCH', path, data).status_code == 400
    assert mutate(client, 'DELETE', path, {}).status_code == 200
    assert mutate(client, 'DELETE', path, {}).status_code == 404


def test_nested_comment_replies_remain_after_parent_deletion(client, app):
    login(client)
    peer = app.test_client()
    login(peer, 'demo2')
    post = new_post(client)
    path = f"/api/posts/{post['id']}"
    payload = {'body': '先借来试用', 'stance': 'question', 'experience': 'not_used'}
    parent = mutate(client, 'POST', path + '/comments', payload).json['comment']
    response = mutate(peer, 'POST', path + '/comments', {**payload, 'parent_id': parent['id']})
    assert response.status_code == 201
    reply = response.json['comment']
    nested = mutate(client, 'POST', path + '/comments', {**payload, 'parent_id': reply['id']}).json['comment']
    assert nested['parent_id'] == reply['id']
    assert mutate(peer, 'POST', '/api/posts/1/comments', {**payload, 'parent_id': parent['id']}).status_code == 400
    assert mutate(peer, 'POST', path + '/comments', {**payload, 'parent_id': True}).status_code == 400
    assert mutate(client, 'DELETE', f"/api/comments/{parent['id']}", {}).status_code == 200
    comments = {c['id']: c for c in client.get(path).json['comments']}
    assert comments[reply['id']]['parent_id'] is None
    assert comments[nested['id']]['parent_id'] == reply['id']


def test_sticker_only_comment_and_edit_validation(client):
    login(client)
    payload = {'stance': 'question', 'experience': 'not_used'}
    assert mutate(client, 'POST', '/api/posts/1/comments', payload).status_code == 400
    assert mutate(client, 'POST', '/api/posts/1/comments', {**payload, 'sticker': 'unknown'}).status_code == 400
    response = mutate(client, 'POST', '/api/posts/1/comments', {**payload, 'sticker': 'following'})
    assert response.status_code == 201
    comment = response.json['comment']
    assert comment['body'] == '' and comment['sticker'] == 'following'
    path = f"/api/comments/{comment['id']}"
    assert mutate(client, 'PATCH', path, {'sticker': None}).status_code == 400
    saved = mutate(client, 'PATCH', path, {'body': '看到了', 'sticker': None}).json['comment']
    assert saved['body'] == '看到了' and saved['sticker'] is None


def test_token_rotation_and_invalid_json(client):
    old_token = client.get('/api/session').json['csrf_token']
    login(client)
    assert client.post('/api/logout', json={}, headers={'X-CSRF-Token': old_token}).status_code == 403
    token = client.get('/api/session').json['csrf_token']
    result = client.post('/api/posts', data='{broken', content_type='application/json', headers={'X-CSRF-Token': token})
    assert result.status_code == 400 and 'error' in result.json
    assert mutate(client, 'POST', '/api/logout', {}, Origin='http://localhost').status_code == 200
