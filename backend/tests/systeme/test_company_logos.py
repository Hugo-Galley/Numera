"""Logos des titres : cherchés par le serveur, gardés sur disque, servis sous une référence indevinable."""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest

from app.core import circuit_breaker
from app.core.config import settings
from app.integrations import company_logos, logos

pytestmark = pytest.mark.usefixtures("frozen_clock")

PNG = b"\x89PNG\r\n\x1a\n-image"


@pytest.fixture(autouse=True)
def logos_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(logos, "LOGOS_DIR", tmp_path / "logos")
    circuit_breaker.reset_all()
    return tmp_path / "logos"


@pytest.fixture
def upstream(monkeypatch):
    """Services de logos simulés : `answer(request)` décide, `urls` garde ce qui a été demandé."""
    class Upstream:
        def __init__(self):
            self.urls: list[str] = []
            self.answer = lambda request: httpx.Response(200, content=PNG, headers={"content-type": "image/png"})

        def handle(self, request: httpx.Request) -> httpx.Response:
            self.urls.append(str(request.url))
            return self.answer(request)

    fake = Upstream()
    monkeypatch.setattr(
        company_logos, "create_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle)))
    return fake


def _refs(client, *securities):
    params = [(key, value) for security in securities
              for key, value in zip(("ticker", "name", "isin"), security, strict=True)]
    res = client.get("/logos/securities", params=params)
    assert res.status_code == 200
    return res.json()["refs"]


def _stored(logos_dir):
    return [path for path in logos_dir.rglob("*") if path.is_file() and path.suffix != ".miss"]


def test_logo_is_fetched_once_then_served_from_disk(client, upstream):
    [ref] = _refs(client, ("ZZZ", "", ""))
    assert re.fullmatch(r"co:[0-9a-f]{32}", ref)
    image = client.get(f"/logos/img/{ref}")
    assert image.status_code == 200
    assert image.content == PNG
    assert image.headers["content-type"] == "image/png"
    assert image.headers["x-content-type-options"] == "nosniff"

    assert _refs(client, ("ZZZ", "", "")) == [ref]
    assert upstream.urls == ["https://assets.parqet.com/logos/symbol/ZZZ?format=png"]


def test_answers_keep_the_order_and_share_downloads(client, upstream):
    refs = _refs(client, ("ZZZ", "", ""), ("", "Boulangerie du Coin", ""), ("ZZZ", "", ""), ("YYY", "", ""))
    assert refs[1] is None
    assert refs[0] == refs[2] != refs[3]
    assert len(upstream.urls) == 2


def test_reference_cannot_be_guessed_from_the_ticker(client, upstream, monkeypatch):
    """La route image est publique : une référence calculable dirait à un inconnu quels titres sont affichés."""
    [ref] = _refs(client, ("AAPL", "", ""))
    digest = ref.removeprefix("co:")
    for text in ("AAPL", "symbol:AAPL", "https://assets.parqet.com/logos/symbol/AAPL?format=png"):
        assert digest not in hashlib.sha256(text.encode()).hexdigest()
    monkeypatch.setattr(settings, "SECRET_KEY", "une-autre-cle-secrete-de-plus-de-32-caracteres")
    assert _refs(client, ("AAPL", "", "")) != [ref]


@pytest.mark.parametrize("ref", ["co:" + "0" * 32, "co:AAPL", "co:../x", "co:", "AAPL", "https:%2F%2Fevil.example%2Fx.png"])
def test_public_route_never_calls_out(client, upstream, ref):
    """Pas de relais ouvert : la route publique ne lit que le disque."""
    assert client.get(f"/logos/img/{ref}").status_code == 404
    assert upstream.urls == []


@pytest.mark.parametrize(("content", "ctype"), [
    (b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>", "image/svg+xml"),
    (b"<html></html>", "text/html"),
    (b"<html></html>", "image/png"),
    (PNG + b"x" * company_logos.MAX_BYTES, "image/png"),
    (b"", "image/png"),
])
def test_only_small_bitmap_images_are_kept(client, upstream, logos_dir, content, ctype):
    upstream.answer = lambda request: httpx.Response(200, content=content, headers={"content-type": ctype})
    assert _refs(client, ("ZZZ", "", "")) == [None]
    assert _stored(logos_dir) == []


def test_redirect_stays_on_known_hosts(client, upstream, logos_dir):
    def answer(request):
        if request.url.host == "www.google.com":
            return httpx.Response(301, headers={"location": "https://t2.gstatic.com/faviconV2?url=x"})
        if request.url.host == "assets.parqet.com":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})

    upstream.answer = answer
    assert _refs(client, ("ZZZ", "", "")) == [None]
    assert _refs(client, ("", "Comgest", ""))[0].startswith("co:")
    assert not any("169.254" in url for url in upstream.urls)


def test_missing_logo_is_remembered_then_retried(client, upstream, frozen_clock):
    upstream.answer = lambda request: httpx.Response(404)
    assert _refs(client, ("ZZZ", "", "")) == [None]
    assert _refs(client, ("ZZZ", "", "")) == [None]
    assert len(upstream.urls) == 1

    frozen_clock.tick(company_logos.MISSING_TTL + timedelta(minutes=1))
    _refs(client, ("ZZZ", "", ""))
    assert len(upstream.urls) == 2


def test_outage_is_remembered_briefly_and_opens_the_breaker(client, upstream, frozen_clock):
    def down(request):
        raise httpx.ConnectTimeout("lent", request=request)

    upstream.answer = down
    for ticker in ("AAA", "BBB", "CCC", "DDD", "AAA"):
        assert _refs(client, (ticker, "", "")) == [None]
    assert len(upstream.urls) == 3  # trois échecs, puis le service n'est plus interrogé

    frozen_clock.tick(company_logos.OUTAGE_TTL + timedelta(minutes=1))
    upstream.answer = lambda request: httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    assert _refs(client, ("AAA", "", ""))[0] is not None


def test_cache_size_is_bounded(client, upstream, logos_dir, monkeypatch):
    monkeypatch.setattr(company_logos, "MAX_FILES", 3)
    for ticker in ("AAA", "BBB", "CCC", "DDD", "EEE"):
        assert _refs(client, (ticker, "", ""))[0] is not None
    assert len(_stored(logos_dir)) <= 3


def test_unpaired_lists_are_refused(client, upstream):
    assert client.get("/logos/securities", params=[("ticker", "A"), ("ticker", "B"), ("name", ""), ("isin", "")]).status_code == 422
    assert upstream.urls == []


def test_full_disk_gives_no_logo_instead_of_an_error(client, upstream, monkeypatch):
    def full(*_args):
        raise OSError("disque plein")

    monkeypatch.setattr(company_logos.os, "replace", full)
    assert _refs(client, ("ZZZ", "", "")) == [None]


def test_concurrent_writes_of_the_same_logo_do_not_collide(logos_dir):
    with ThreadPoolExecutor(8) as pool:
        written = list(pool.map(lambda _: company_logos._write("a" * 32, PNG), range(200)))
    assert all(written)
    assert [path.name for path in _stored(logos_dir)] == ["a" * 32]
