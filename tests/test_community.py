import sqlite3
from contextlib import closing

import pytest

from app import create_app
from test_api import mutate, new_post


PASSWORD = 'private-test-passphrase'


@pytest.fixture
def community(tmp_path):
    return create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'community.sqlite'),
                       'SECRET_KEY': 'test-secret', 'COMMUNITY_MODE': True})


def register(client, username, password=PASSWORD):
    return mutate(client, 'POST', '/api/register', {
        'username': username, 'name': '测试同学', 'password': password,
    })


def test_demo_mode_cannot_register(tmp_path):
    demo = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'demo.sqlite'), 'SECRET_KEY': 'test-secret'})
    assert register(demo.test_client(), 'member_one').status_code == 404


def test_community_requires_login_to_view_posts(community):
    visitor = community.test_client()
    session = visitor.get('/api/session').json
    assert session['community'] is True
    assert session['user'] is None
    assert visitor.get('/api/posts').status_code == 401
    assert visitor.get('/api/posts/1').status_code == 401


def test_community_rejects_demo_accounts_and_short_passwords(community):
    visitor = community.test_client()
    assert mutate(visitor, 'POST', '/api/login', {'username': 'demo1', 'password': 'ThinkFirst2026!'}).status_code == 401
    assert register(visitor, 'demo1').status_code == 400
    assert register(visitor, 'member_one', password='short').status_code == 400
    assert visitor.get('/api/session').json['user'] is None


def test_registration_without_invite_signs_in_new_member(community):
    visitor = community.test_client()
    response = register(visitor, 'member_one')
    assert response.status_code == 201
    user = response.json['user']
    assert user['username'] == 'member_one'
    assert user['name'] == '测试同学'
    assert visitor.get('/api/session').json['user'] == user
    assert visitor.get('/api/posts').json == {'posts': []}


def test_registration_ignores_invite_sent_by_older_page(community):
    visitor = community.test_client()
    response = mutate(visitor, 'POST', '/api/register', {
        'username': 'member_one', 'name': '测试同学', 'password': PASSWORD,
        'invite': 'obsolete-invitation',
    })
    assert response.status_code == 201


def test_independent_accounts_share_records_without_editing_each_other(community):
    first, second = community.test_client(), community.test_client()
    assert register(first, 'member_one').status_code == 201
    assert register(second, 'MEMBER_ONE').status_code == 409
    assert register(second, 'member_two').status_code == 201
    post = new_post(first)
    assert not post['is_demo']
    url = f"/api/posts/{post['id']}"
    assert second.get(url).json['post']['id'] == post['id']
    assert mutate(second, 'POST', url + '/comments', {'body': '可以先借来试用', 'stance': 'alternative', 'experience': 'not_used'}).status_code == 201
    assert len(first.get(url).json['comments']) == 1
    assert not first.get(url).json['comments'][0]['is_demo']
    assert mutate(second, 'PATCH', url, {'status': 'bought'}).status_code == 403
    assert mutate(first, 'PATCH', url, {'status': 'paused', 'feedback': '先借来试用'}).status_code == 200
    assert mutate(first, 'POST', '/api/logout', {}).status_code == 200
    assert first.get(url).status_code == 401
    restarted = create_app(dict(community.config)).test_client()
    assert mutate(restarted, 'POST', '/api/login', {'username': 'MEMBER_ONE', 'password': PASSWORD}).status_code == 200
    assert restarted.get(url).json['post']['feedback'] == '先借来试用'
    with sqlite3.connect(community.config['DATABASE']) as conn:
        assert conn.execute('SELECT password_hash FROM users LIMIT 1').fetchone()[0].startswith('scrypt:')


def test_modes_cannot_share_database(tmp_path):
    cfg = {'TESTING': True, 'DATABASE': str(tmp_path / 'demo.sqlite'), 'SECRET_KEY': 'test-secret'}
    create_app(cfg)
    with pytest.raises(ValueError, match='database mode'):
        create_app({**cfg, 'COMMUNITY_MODE': True})


def test_limits_repeated_login_attempts(community):
    client = community.test_client()
    for _ in range(10):
        assert mutate(client, 'POST', '/api/login', {'username': 'member_one', 'password': 'incorrect'}).status_code == 401
    assert mutate(client, 'POST', '/api/login', {'username': 'MEMBER_ONE', 'password': 'incorrect'}).status_code == 429


def test_password_reset_is_one_use_and_revokes_old_session(community):
    from password_reset import issue_reset_code

    owner, recovery = community.test_client(), community.test_client()
    assert register(owner, 'member_one').status_code == 201
    post = new_post(owner)
    with closing(sqlite3.connect(community.config['DATABASE'])) as conn:
        code = issue_reset_code(conn, 'member_one')
    payload = {'username': 'MEMBER_ONE', 'code': code, 'password': 'my-new-test-password'}
    assert mutate(recovery, 'POST', '/api/reset-password', {**payload, 'code': 'invalid-reset-code'}).status_code == 400
    assert mutate(recovery, 'POST', '/api/reset-password', payload).status_code == 200
    assert recovery.get('/api/session').json['user'] is None
    assert owner.get('/api/posts').status_code == 401
    assert mutate(recovery, 'POST', '/api/reset-password', payload).status_code == 400
    assert mutate(recovery, 'POST', '/api/login', {'username': 'member_one', 'password': PASSWORD}).status_code == 401
    assert mutate(recovery, 'POST', '/api/login', {'username': 'member_one', 'password': payload['password']}).status_code == 200
    assert recovery.get(f"/api/posts/{post['id']}").json['post']['author_id'] == post['author_id']


def test_password_reset_rejects_replaced_expired_and_wrong_account_codes(community):
    from password_reset import issue_reset_code

    first, second = community.test_client(), community.test_client()
    assert register(first, 'member_one').status_code == 201
    assert register(second, 'member_two').status_code == 201
    with closing(sqlite3.connect(community.config['DATABASE'])) as conn:
        original = issue_reset_code(conn, 'member_one')
        current = issue_reset_code(conn, 'member_one')
    payload = {'username': 'member_one', 'code': current, 'password': 'another-test-password'}
    for invalid in ({**payload, 'code': original}, {**payload, 'username': 'member_two'}):
        assert mutate(second, 'POST', '/api/reset-password', invalid).status_code == 400
    with closing(sqlite3.connect(community.config['DATABASE'])) as conn, conn:
        conn.execute('UPDATE password_resets SET expires_at=0')
    assert mutate(second, 'POST', '/api/reset-password', payload).status_code == 400
