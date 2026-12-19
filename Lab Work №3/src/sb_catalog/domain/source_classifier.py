from enum import StrEnum
from typing import Protocol, Sequence
from urllib.parse import urlsplit

from .url_normalizer import YOUTUBE_HOSTS


class SourceType(StrEnum):
    YOUTUBE = "youtube"
    PDF_URL = "pdf_url"
    VIDEO_URL = "video_url"
    AUDIO_URL = "audio_url"
    AUTO = "auto"


class SourceRule(Protocol):
    def match(self, canonical_url: str) -> SourceType | None: ...


class YouTubeRule:
    def match(self, canonical_url: str) -> SourceType | None:
        return SourceType.YOUTUBE if urlsplit(canonical_url).hostname in YOUTUBE_HOSTS else None


class ExtensionRule:
    def match(self, canonical_url: str) -> SourceType | None:
        extension = urlsplit(canonical_url).path.lower().rsplit(".", 1)[-1]
        return {"pdf": SourceType.PDF_URL, **dict.fromkeys(("mp4", "webm", "mkv", "mov"), SourceType.VIDEO_URL),
                **dict.fromkeys(("mp3", "m4a", "wav", "ogg"), SourceType.AUDIO_URL)}.get(extension)


class FallbackAutoRule:
    def match(self, canonical_url: str) -> SourceType:
        return SourceType.AUTO


class SourceClassifier:
    def __init__(self, rules: Sequence[SourceRule]):
        self.rules = tuple(rules)

    @classmethod
    def default(cls) -> "SourceClassifier":
        return cls([YouTubeRule(), ExtensionRule(), FallbackAutoRule()])

    def classify(self, canonical_url: str) -> SourceType:
        for rule in self.rules:
            result = rule.match(canonical_url)
            if result is not None:
                return result
        raise ValueError("No source rule matched; configure a fallback")
