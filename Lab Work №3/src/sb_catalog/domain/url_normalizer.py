from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .errors import InvalidUrlError

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}


@dataclass(frozen=True)
class NormalizedUrl:
    canonical_url: str
    dedup_key: str


class UrlNormalizer:
    def normalize(self, raw_url: str) -> NormalizedUrl:
        if not isinstance(raw_url, str) or not raw_url.strip() or len(raw_url) > 2048:
            raise InvalidUrlError("URL must be nonempty and at most 2048 characters")
        if any(c.isspace() or ord(c) < 32 for c in raw_url):
            raise InvalidUrlError("URL contains whitespace or control characters")
        try:
            parts = urlsplit(raw_url)
            host = parts.hostname
            port = parts.port
        except ValueError as exc:
            raise InvalidUrlError("Malformed URL") from exc
        if parts.scheme.lower() not in {"http", "https"} or not host or parts.username is not None:
            raise InvalidUrlError("URL requires http(s), a host, and no credentials")
        host = host.lower()
        netloc = f"[{host}]" if ":" in host else host
        if port is not None:
            netloc += f":{port}"
        query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                       if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "yclid"})
        canonical = urlunsplit((parts.scheme.lower(), netloc, parts.path, urlencode(query), ""))
        video_id = None
        segments = parts.path.strip("/").split("/")
        if host in YOUTUBE_HOSTS:
            if host == "youtu.be":
                video_id = segments[0]
            elif parts.path == "/watch":
                video_id = dict(query).get("v")
            elif len(segments) == 2 and segments[0] in {"shorts", "live", "embed"}:
                video_id = segments[1]
        return NormalizedUrl(canonical, f"youtube:{video_id}" if video_id else canonical)
