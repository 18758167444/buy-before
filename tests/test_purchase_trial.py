from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from test_api import app, client, login, mutate, new_post, post_data


PLAN = {'plan': '借平板上三节课，记下实际打开的次数', 'expected': 3}
RESULT = {'actual': 0, 'note': '三节课都用纸笔完成'}
ADVICE = {'body': '可以先借一台平板试试', 'stance': 'alternative', 'experience': 'used'}


def test_optional_alternatives_can_be_added_preserved_and_cleared(client):
    login(client)
    data = post_data()
    data.pop('alternatives')
    response = mutate(client, 'POST', '/api/posts', data)
    assert response.status_code == 201
    post = response.json['post']
    assert post['alternatives'] == ''
    path = f"/api/posts/{post['id']}"
    assert mutate(client, 'PATCH', path, {'alternatives': '借用'}).json['post']['alternatives'] == '借用'
    assert mutate(client, 'PATCH', path, {'budget': 100}).json['post']['alternatives'] == '借用'
    assert mutate(client, 'PATCH', path, {'alternatives': ''}).json['post']['alternatives'] == ''


def test_trial_lifecycle_and_restart_preserve_decision_and_history(app, client):
    from app import create_app
    from db import get_db

    login(client)
    post = new_post(client)
    path = f"/api/posts/{post['id']}"
    endpoint = path + '/trial'
    peer = app.test_client()
    login(peer, 'demo2')
    source = mutate(peer, 'POST', path + '/comments', ADVICE).json['comment']
    assert peer.get(path).json['trial'] is None
    assert mutate(client, 'POST', endpoint + '/result', RESULT).status_code == 409
    started = mutate(client, 'POST', endpoint, {**PLAN, 'source_comment_id': source['id']})
    assert started.status_code == 201
    expected = {**PLAN, 'source_comment_id': source['id'], 'actual': None, 'note': ''}
    assert started.json == {'trial': expected}
    assert peer.get(path).json['trial'] == expected
    assert mutate(client, 'POST', endpoint, PLAN).status_code == 409
    assert mutate(peer, 'DELETE', f"/api/comments/{source['id']}", {}).status_code == 200
    expected['source_comment_id'] = None
    assert client.get(path).json['trial'] == expected
    finished = mutate(client, 'POST', endpoint + '/result', RESULT)
    assert finished.status_code == 200
    assert finished.json['trial'] == {**expected, **RESULT}
    restarted = create_app(dict(app.config))
    detail = restarted.test_client().get(path).json
    assert detail['trial'] == finished.json['trial']
    assert detail['post'] == post
    assert 'trial' not in client.get('/api/posts').json['posts'][0]
    assert mutate(client, 'POST', endpoint + '/result', {**RESULT, 'actual': 5}).status_code == 409
    assert mutate(client, 'DELETE', path, {}).status_code == 200
    with restarted.app_context():
        assert get_db().execute('SELECT count(*) FROM purchase_trials WHERE post_id=?', (post['id'],)).fetchone()[0] == 0


def test_trial_checks_input_permissions_and_comment_source(app, client):
    login(client)
    post = new_post(client)
    path = f"/api/posts/{post['id']}"
    endpoint = path + '/trial'
    peer, guest = app.test_client(), app.test_client()
    login(peer, 'demo2')
    for suffix, data in [('', PLAN), ('/result', RESULT)]:
        assert client.post(endpoint + suffix, json=data).status_code == 403
        assert mutate(guest, 'POST', endpoint + suffix, data).status_code == 401
        assert mutate(peer, 'POST', endpoint + suffix, data).status_code == 403
    own_id = mutate(client, 'POST', path + '/comments', ADVICE).json['comment']['id']
    foreign_id = mutate(peer, 'POST', '/api/posts/1/comments', ADVICE).json['comment']['id']
    sticker_id = mutate(peer, 'POST', path + '/comments', {**ADVICE, 'body': '', 'sticker': 'trying'}).json['comment']['id']
    for source in [own_id, foreign_id, sticker_id, True, 2**64, 999999]:
        assert mutate(client, 'POST', endpoint, {**PLAN, 'source_comment_id': source}).status_code == 400
    for invalid in [{'expected': n} for n in (0, -1, 1000, True, 2.5, '3')] + [
            {'plan': '  '}, {'plan': 'x' * 301}, {'actual': 1}]:
        assert mutate(client, 'POST', endpoint, {**PLAN, **invalid}).status_code == 400
    assert mutate(client, 'POST', endpoint, PLAN).status_code == 201
    for invalid in [{'actual': n} for n in (-1, 1000, True, 2.5, '0')] + [
            {'note': ' '}, {'note': 'x' * 501}, {'expected': 1}]:
        assert mutate(client, 'POST', endpoint + '/result', {**RESULT, **invalid}).status_code == 400
    assert client.get(path).json['trial']['actual'] is None
    assert mutate(client, 'POST', endpoint + '/result', {**RESULT, 'actual': 999}).status_code == 200


def test_concurrent_submissions_preserve_first_plan_and_result(app, client):
    login(client)
    post = new_post(client)
    path = f"/api/posts/{post['id']}"
    other_session = app.test_client()
    login(other_session)
    for suffix, first, second, success in [
            ('/trial', PLAN, {**PLAN, 'expected': 5}, 201),
            ('/trial/result', RESULT, {**RESULT, 'actual': 5}, 200)]:
        barrier = Barrier(2, timeout=10)

        def send(session, data):
            barrier.wait()
            return mutate(session, 'POST', path + suffix, data)

        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = [workers.submit(send, session, data)
                        for session, data in [(client, first), (other_session, second)]]
            responses = [attempt.result() for attempt in attempts]
        assert sorted(response.status_code for response in responses) == [success, 409]
        winner = next(response for response in responses if response.status_code == success)
        assert client.get(path).json['trial'] == winner.json['trial']


def test_trial_upgrade_keeps_existing_posts(app, client):
    from app import create_app
    from db import get_db

    login(client)
    post = new_post(client)
    with app.app_context():
        with get_db() as connection:
            connection.execute('DROP TABLE IF EXISTS purchase_trials')
    restarted = create_app(dict(app.config))
    path = f"/api/posts/{post['id']}"
    detail = restarted.test_client().get(path).json
    assert detail['post'] == post
    assert detail['trial'] is None



def test_trial_plan_and_result_corrections_preserve_original_expectation(client, app):
    login(client)
    path = f"/api/posts/{new_post(client)['id']}"
    trial_path = path + '/trial'
    peer = app.test_client()
    login(peer, 'demo2')
    source_id = mutate(peer, 'POST', path + '/comments', ADVICE).json['comment']['id']
    revised = {**PLAN, 'plan': '借来听四节课', 'expected': 4}
    assert mutate(client, 'POST', trial_path, {**PLAN, 'source_comment_id': source_id}).status_code == 201
    result_path = trial_path + '/result'
    assert mutate(client, 'PATCH', result_path, {**RESULT, 'previous': RESULT}).status_code == 409
    response = mutate(client, 'PATCH', trial_path, {**revised, 'previous': PLAN})
    assert response.status_code == 200
    assert response.json['trial']['source_comment_id'] == source_id
    assert mutate(client, 'PATCH', trial_path, {**PLAN, 'previous': PLAN}).status_code == 409
    assert mutate(client, 'POST', result_path, {**RESULT, 'previous': PLAN}).status_code == 409
    assert mutate(client, 'POST', result_path, {**RESULT, 'previous': revised}).status_code == 200
    assert mutate(client, 'PATCH', trial_path, {**PLAN, 'previous': revised}).status_code == 409
    corrected = {'actual': 1, 'note': '重新核对，借来用过一次'}
    assert mutate(client, 'PATCH', result_path, {**corrected, 'previous': RESULT}).status_code == 200
    assert mutate(client, 'PATCH', result_path, {**RESULT, 'previous': RESULT}).status_code == 409
    detail = client.get(path).json
    assert detail['trial'] == {**revised, **corrected, 'source_comment_id': source_id}
    assert detail['post']['status'] == 'considering'


def test_trial_correction_rejects_malformed_and_unauthorized_edits(app, client):
    login(client)
    path = f"/api/posts/{new_post(client)['id']}/trial"
    assert mutate(client, 'POST', path, PLAN).status_code == 201
    peer, guest = app.test_client(), app.test_client()
    login(peer, 'demo2')
    for suffix, data, wrong_previous in [('', PLAN, {**PLAN, 'expected': True}),
                                          ('/result', RESULT, {**RESULT, 'actual': False})]:
        edit = {**data, 'previous': data}
        assert client.patch(path + suffix, json=edit).status_code == 403
        assert mutate(peer, 'PATCH', path + suffix, edit).status_code == 403
        assert mutate(guest, 'PATCH', path + suffix, edit).status_code == 401
        assert mutate(client, 'PATCH', path + suffix, data).status_code == 400
        for invalid in [None, {}, [], wrong_previous, {**data, 'extra': 1}]:
            assert mutate(client, 'PATCH', path + suffix, {**data, 'previous': invalid}).status_code == 400
        assert mutate(client, 'PATCH', path + suffix, {**edit, 'source_comment_id': 3}).status_code == 400
    assert mutate(client, 'POST', path + '/result', {**RESULT, 'previous': None}).status_code == 400
