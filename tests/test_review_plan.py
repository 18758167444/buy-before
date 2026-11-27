"""Review scheduling is an owner action, persisted across upgrades and restarts."""
from test_api import app, client, login, mutate, new_post
import pytest


def test_review_date_saved_and_survives_restart(client, app):
    login(client)
    post = new_post(client)
    assert post.get('review_on') is None
    path = f"/api/posts/{post['id']}"
    response = mutate(client, 'PATCH', path, {'status': 'paused', 'review_on': '2026-11-19'})
    assert response.status_code == 200
    assert response.json['post']['review_on'] == '2026-11-19'
    from app import create_app
    restarted = create_app(dict(app.config)).test_client()
    assert restarted.get(path).json['post']['review_on'] == '2026-11-19'
    assert mutate(client, 'PATCH', path, {'review_on': None}).json['post']['review_on'] is None


@pytest.mark.parametrize('value', ['2026-02-30', '2026-1-2', '20261112', '1999-12-31',
                                  '2101-01-01', '', 20261112, True, [], '2026-11-12T00:00:00'])
def test_review_date_rejects_invalid_input(client, value):
    login(client)
    post = new_post(client)
    response = mutate(client, 'PATCH', f"/api/posts/{post['id']}", {'review_on': value})
    assert response.status_code == 400
    assert '回访日期' in response.json['error']


def test_review_date_requires_owner(client, app):
    login(client)
    post = new_post(client)
    peer = app.test_client()
    login(peer, 'demo2')
    assert mutate(peer, 'PATCH', f"/api/posts/{post['id']}", {'review_on': '2026-11-12'}).status_code == 403


def test_review_date_migrates_existing_database_without_losing_records(app):
    from app import create_app
    from db import get_db
    with app.app_context():
        db = get_db()
        columns = {row['name'] for row in db.execute('PRAGMA table_info(posts)')}
        if 'review_on' in columns:
            db.execute('ALTER TABLE posts DROP COLUMN review_on')
        if 'starting_stance' in columns:
            db.execute('ALTER TABLE posts DROP COLUMN starting_stance')
        db.commit()
        before = [tuple(row) for row in db.execute('SELECT id,title,feedback FROM posts')]
    upgraded = create_app(dict(app.config))
    with upgraded.app_context():
        db = get_db()
        columns = {row['name'] for row in db.execute('PRAGMA table_info(posts)')}
        assert 'review_on' in columns
        assert 'starting_stance' in columns
        assert [tuple(row) for row in db.execute('SELECT id,title,feedback FROM posts')] == before
        assert db.execute('SELECT count(*) FROM posts WHERE review_on IS NOT NULL').fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM posts WHERE starting_stance != 'unrecorded'").fetchone()[0] == 0
