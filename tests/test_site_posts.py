import asyncio
import importlib
import pytest
import requests

from cogs.site_posts import site_client, site_posts_cog


class Response():
    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self.data = data

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code} Error')


def test_client_sends_the_key_as_a_header(monkeypatch):
    calls = []

    def fake_request(url, **kwargs):
        calls.append((url, kwargs))
        return Response(data={'announcements': []})

    monkeypatch.setattr(site_client, 'endpoint', 'http://site/api/v1/announcements')
    monkeypatch.setattr(site_client, 'site_headers', {'Authorization': 'Bearer test'})
    monkeypatch.setattr(requests, 'get', fake_request)
    monkeypatch.setattr(requests, 'put', fake_request)

    assert site_client.fetch_announcements() == []
    site_client.mark_delivered('results-1')

    options = {'headers': {'Authorization': 'Bearer test'}, 'timeout': 10}
    assert calls == [
        ('http://site/api/v1/announcements', options),
        ('http://site/api/v1/announcements/results-1/delivery', options),
    ]


def test_client_raises_on_an_error_status(monkeypatch):
    monkeypatch.setattr(requests, 'get', lambda url, **kwargs: Response(503))
    monkeypatch.setattr(requests, 'put', lambda url, **kwargs: Response(404))

    with pytest.raises(requests.HTTPError):
        site_client.fetch_announcements()
    with pytest.raises(requests.HTTPError):
        site_client.mark_delivered('results-1')


class Channel():
    def __init__(self):
        self.messages = []
        self.mentions = []
        self.broken = False

    async def send(self, content, allowed_mentions=None):
        await asyncio.sleep(0)
        if self.broken:
            raise Exception('Missing Access')
        self.messages.append(content)
        self.mentions.append(allowed_mentions)


class Bot():
    def __init__(self):
        self.channels = {1: Channel(), 2: Channel(), 3: Channel()}

    def get_channel(self, id):
        return self.channels.get(id)


class Site():
    def __init__(self):
        self.posts = []
        self.delivered = []
        self.mark_attempts = 0
        self.mark_failures = 0

    def fetch_announcements(self):
        return [post for post in self.posts if post['key'] not in self.delivered]

    def mark_delivered(self, key):
        self.mark_attempts += 1
        if self.mark_failures > 0:
            self.mark_failures -= 1
            raise requests.ConnectionError('unreachable')
        self.delivered.append(key)


def make_post(key, channel='events', users=()):
    return {'key': key, 'channel': channel, 'content': f'post {key}', 'mentionUserIds': list(users)}


@pytest.fixture
def site(monkeypatch):
    site = Site()
    monkeypatch.setattr(site_posts_cog, 'fetch_announcements', site.fetch_announcements)
    monkeypatch.setattr(site_posts_cog, 'mark_delivered', site.mark_delivered)
    return site


@pytest.fixture
def cog(monkeypatch):
    monkeypatch.setenv('EVENTS_CHANNEL', '1')
    monkeypatch.setenv('MODERATOR_CHANNEL', '2')
    monkeypatch.setenv('PERSONAL_DEV_CHANNEL', '3')
    monkeypatch.setenv('SITE_API_BASE', 'http://site')
    monkeypatch.setenv('SITE_API_KEY', 'test')
    monkeypatch.setattr(site_posts_cog.tasks.Loop, 'start', lambda loop: None)
    return site_posts_cog.Site_Posts(Bot())


def messages(cog, channel_id):
    return cog.bot.get_channel(channel_id).messages


def test_posts_are_sent_to_their_channel_then_marked(site, cog):
    site.posts = [make_post('a'), make_post('b', channel='moderators')]

    assert asyncio.run(cog.send_due_posts()) == (2, 0)
    assert messages(cog, 1) == ['post a']
    assert messages(cog, 2) == ['post b']
    assert messages(cog, 3) == []
    assert site.delivered == ['a', 'b']


def test_failed_send_is_not_marked_and_does_not_stop_the_rest(site, cog):
    site.posts = [make_post('a'), make_post('b', channel='moderators')]
    cog.bot.get_channel(1).broken = True

    assert asyncio.run(cog.send_due_posts()) == (1, 1)
    assert messages(cog, 2) == ['post b']
    assert site.delivered == ['b']
    assert len(messages(cog, 3)) == 1


def test_unknown_channel_is_skipped_and_reported(site, cog):
    site.posts = [make_post('a', channel='general'), make_post('b')]

    assert asyncio.run(cog.send_due_posts()) == (1, 1)
    assert site.delivered == ['b']
    assert 'Unknown channel general' in messages(cog, 3)[0]


def test_failed_mark_is_retried(site, cog):
    site.posts = [make_post('a')]
    site.mark_failures = 2

    asyncio.run(cog.send_due_posts())
    assert site.delivered == ['a']
    assert messages(cog, 3) == []


def test_unmarked_post_is_not_sent_again(site, cog):
    site.posts = [make_post('a')]
    site.mark_failures = 3

    async def run_twice():
        return await cog.send_due_posts(), await cog.send_due_posts()

    assert asyncio.run(run_twice()) == ((1, 0), (0, 0))
    assert messages(cog, 1) == ['post a']
    assert len(messages(cog, 3)) == 1
    assert site.mark_attempts == 4
    assert site.delivered == ['a']


@pytest.mark.parametrize('users', [['10', '20'], []])
def test_only_listed_users_can_be_pinged(site, cog, users):
    site.posts = [make_post('a', users=users)]

    asyncio.run(cog.send_due_posts())
    mentions = cog.bot.get_channel(1).mentions[0].to_dict()
    assert mentions['parse'] == []
    assert mentions['users'] == [int(user) for user in users]


def test_overlapping_runs_send_once(site, cog):
    site.posts = [make_post('a')]

    async def run_together():
        return await asyncio.gather(cog.send_due_posts(), cog.send_due_posts())

    assert asyncio.run(run_together()) == [(1, 0), (0, 0)]
    assert messages(cog, 1) == ['post a']


def test_nothing_due_sends_nothing(site, cog):
    assert asyncio.run(cog.send_due_posts()) == (0, 0)
    assert all(channel.messages == [] for channel in cog.bot.channels.values())


def test_missing_env_leaves_the_daily_job_off(site, cog, monkeypatch):
    started = []
    monkeypatch.setattr(site_posts_cog.tasks.Loop, 'start', lambda loop: started.append(loop))
    site_posts_cog.Site_Posts(Bot())
    assert len(started) == 1

    monkeypatch.delenv('EVENTS_CHANNEL')
    assert site_posts_cog.Site_Posts(Bot()).missing_env == ['EVENTS_CHANNEL']
    assert len(started) == 1


def test_unreachable_site_tells_the_mods_once(site, cog, monkeypatch):
    def unreachable():
        raise requests.ConnectionError('unreachable')

    monkeypatch.setattr(site_posts_cog, 'fetch_announcements', unreachable)

    asyncio.run(cog.daily_site_posts())
    assert messages(cog, 2) == [site_posts_cog.FAILURE_MESSAGE]


def test_format_counts(cog):
    assert cog.format_counts(0, 0) == 'Nothing to post.'
    assert cog.format_counts(1, 0) == 'Sent 1 post.'
    assert cog.format_counts(2, 1) == 'Sent 2 posts. 1 failed.'


def test_failed_dev_report_still_returns_the_counts(site, cog):
    site.posts = [make_post('a')]
    site.mark_failures = 3
    cog.bot.get_channel(3).broken = True

    assert asyncio.run(cog.send_due_posts()) == (1, 0)


def test_daily_job_survives_a_failed_mod_message(site, cog, monkeypatch):
    def unreachable():
        raise requests.ConnectionError('unreachable')

    monkeypatch.setattr(site_posts_cog, 'fetch_announcements', unreachable)
    cog.bot.get_channel(2).broken = True

    asyncio.run(cog.daily_site_posts())


def test_key_is_stripped(monkeypatch):
    monkeypatch.setenv('SITE_API_KEY', 'test\n')
    try:
        importlib.reload(site_client)
        assert site_client.site_headers == {'Authorization': 'Bearer test'}
    finally:
        monkeypatch.undo()
        importlib.reload(site_client)
