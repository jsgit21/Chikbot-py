import pytest
import requests

from cogs.site_posts import site_client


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
