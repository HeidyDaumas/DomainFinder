"""Accès réseau : HTTP avec cache disque, limiteur par hôte, requêtes DNS.

Tout appel réseau du paquet passe par `Net`, ce qui permet de le remplacer
par un faux dans les tests (voir tests/conftest.py).
"""

from __future__ import annotations

import hashlib
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

def _ssl_context() -> ssl.SSLContext:
    """Magasin de certificats `certifi` quand il est là : le Python d'uv sur
    macOS n'a pas tous les racines (GlobalSign R46 manquait pour api.dynadot.com)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


SSL_CONTEXT = _ssl_context()
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MAX_BODY = 512 * 1024


@dataclass
class Response:
    status: int | None          # None = échec réseau (timeout, DNS, TLS…)
    url: str                    # URL finale, après redirections
    text: str = ""
    error: str | None = None

    def json(self):
        return json.loads(self.text)


class RateLimiter:
    """Intervalle minimal entre deux requêtes vers un même hôte."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._next: dict[str, float] = {}
        self._intervals: dict[str, float] = {}

    def set_interval(self, host: str, seconds: float) -> None:
        self._intervals[host] = seconds

    def wait(self, host: str) -> None:
        interval = self._intervals.get(host, 0.2)
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next.get(host, 0.0))
            self._next[host] = slot + interval
        delay = slot - now
        if delay > 0:
            time.sleep(delay)


class Net:
    def __init__(self, cache_dir: str | Path | None = "~/.cache/wordmark-domains",
                 ttl_days: float = 7, timeout: float = 15) -> None:
        self.cache_dir = Path(cache_dir).expanduser() if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl_days * 86400
        self.timeout = timeout
        self.limiter = RateLimiter()
        self.calls = 0
        self.cache_hits = 0
        self._count_lock = threading.Lock()

    # ------------------------------------------------------------ cache
    def _key(self, method: str, url: str, body: str | None) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(f"{method} {url} {body or ''}".encode()).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def _cache_get(self, path: Path | None, ttl: float | None) -> Response | None:
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if time.time() - data["ts"] > (self.ttl if ttl is None else ttl):
            return None
        with self._count_lock:
            self.cache_hits += 1
        return Response(status=data["status"], url=data["url"], text=data["text"])

    def _cache_put(self, path: Path | None, resp: Response) -> None:
        if not path or resp.status is None:
            return                      # une erreur réseau ne se met jamais en cache
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ts": time.time(), "status": resp.status,
                                   "url": resp.url, "text": resp.text}), encoding="utf-8")
        tmp.replace(path)

    def forget(self, url: str, *, method: str = "GET", json_body: dict | None = None) -> None:
        """Retire une réponse du cache : un 200 dont le contenu n'est pas celui
        attendu (page « Request Rejected » d'un pare-feu) ne doit pas survivre."""
        body = json.dumps(json_body, separators=(",", ":")) if json_body is not None else None
        key = self._key(method, url, body)
        if key is not None and key.exists():
            key.unlink()

    # ------------------------------------------------------------- HTTP
    def request(self, url: str, *, method: str = "GET", json_body: dict | None = None,
                headers: dict | None = None, cache: bool = True,
                ttl: float | None = None, cache_statuses: tuple[int, ...] = (200, 404)) -> Response:
        body = json.dumps(json_body, separators=(",", ":")) if json_body is not None else None
        key = self._key(method, url, body) if cache else None
        if (hit := self._cache_get(key, ttl)) is not None:
            return hit

        self.limiter.wait(urlsplit(url).hostname or "")
        with self._count_lock:
            self.calls += 1
        hdrs = {"User-Agent": BROWSER_UA, "Accept": "*/*"}
        hdrs.update(headers or {})
        data = body.encode() if body is not None else None
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=SSL_CONTEXT) as r:
                resp = Response(status=r.status, url=r.geturl(),
                                text=r.read(MAX_BODY).decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as e:
            try:
                text = e.read(MAX_BODY).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001 — corps illisible, le statut suffit
                text = ""
            resp = Response(status=e.code, url=e.geturl() or url, text=text)
        except Exception as e:  # noqa: BLE001 — timeout, DNS, TLS, connexion refusée
            return Response(status=None, url=url, error=f"{type(e).__name__}: {e}")
        if resp.status in cache_statuses:
            self._cache_put(key, resp)
        return resp

    # ------------------------------------------------- navigateur (curl_cffi)
    def request_browser(self, url: str, *, ttl: float | None = None,
                        min_interval: float = 1.0) -> Response:
        """GET avec une empreinte TLS de navigateur, pour les pages derrière un
        pare-feu anti-robot (Afternic/GoDaddy, Atom). Même cache disque (clé
        « BROWSER »), même limiteur par hôte. Sans curl_cffi : erreur, pas de 200."""
        key = self._key("BROWSER", url, None)
        if (hit := self._cache_get(key, ttl)) is not None:
            return hit
        try:
            from curl_cffi import requests as cffi
        except ImportError:
            return Response(status=None, url=url, error="curl_cffi absent : page non relue")
        host = urlsplit(url).hostname or ""
        self.limiter.set_interval(host, min_interval)
        self.limiter.wait(host)
        with self._count_lock:
            self.calls += 1
        try:
            r = cffi.get(url, impersonate="chrome", timeout=self.timeout, allow_redirects=True,
                         headers={"Accept-Language": "en-US,en;q=0.9"})
        except Exception as e:  # noqa: BLE001 — timeout, TLS, connexion refusée
            return Response(status=None, url=url, error=f"{type(e).__name__}: {e}")
        resp = Response(status=r.status_code, url=str(r.url), text=r.text[:MAX_BODY])
        if resp.status == 200:
            self._cache_put(key, resp)
        return resp

    # -------------------------------------------------------------- DNS
    def nameservers(self, domain: str) -> list[str] | None:
        """Serveurs de noms du domaine. [] = aucun (NXDOMAIN ou pas délégué),
        None = la requête a échoué (on ne conclut rien)."""
        import dns.exception
        import dns.resolver

        try:
            answer = dns.resolver.resolve(domain, "NS", lifetime=6)
            return sorted(str(r.target).rstrip(".").lower() for r in answer)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return []
        except dns.resolver.NoNameservers:
            return None
        except dns.exception.DNSException:
            return None
