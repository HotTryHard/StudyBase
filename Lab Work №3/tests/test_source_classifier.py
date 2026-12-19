import pytest
from sb_catalog.domain.errors import InvalidTransitionError, InvalidUrlError
from sb_catalog.domain.source_classifier import FallbackAutoRule, SourceClassifier, SourceType
from sb_catalog.domain.url_normalizer import UrlNormalizer
from sb_catalog.domain.models import MaterialStatus
from tests.test_material_store_contract import material, NOW


@pytest.mark.parametrize("url,expected", [
    ("https://www.youtube.com/watch?v=abc", "youtube"), ("https://youtu.be/abc", "youtube"),
    ("https://m.youtube.com/shorts/abc", "youtube"), ("https://x/a.PDF?q=1", "pdf_url"),
    *[(f"https://x/a.{ext}", "video_url") for ext in ("mp4", "webm", "mkv", "mov")],
    *[(f"https://x/a.{ext}", "audio_url") for ext in ("mp3", "m4a", "wav", "ogg")],
    ("https://x/article", "auto"), ("https://youtube.com.evil/a", "auto")])
def test_builtin_rules(url, expected):
    assert SourceClassifier.default().classify(url) == expected


def test_custom_rule():
    class ArXivRule:
        def match(self, canonical_url):
            return SourceType.PDF_URL if canonical_url.startswith("https://arxiv.org/abs/") else None
    classifier = SourceClassifier([ArXivRule(), FallbackAutoRule()])
    assert classifier.classify("https://arxiv.org/abs/123") == SourceType.PDF_URL
    assert classifier.classify("https://example.org") == SourceType.AUTO


def test_normalization():
    result = UrlNormalizer().normalize("HTTPS://Example.COM/a?z=2&utm_source=x&a=3&fbclid=x&gclid=y&yclid=z#part")
    assert result.canonical_url == result.dedup_key == "https://example.com/a?a=3&z=2"


@pytest.mark.parametrize("path", ["https://youtu.be/abc", "https://youtube.com/watch?v=abc",
    "https://www.youtube.com/shorts/abc", "https://m.youtube.com/live/abc", "https://youtube.com/embed/abc"])
def test_youtube_dedup(path):
    assert UrlNormalizer().normalize(path).dedup_key == "youtube:abc"


@pytest.mark.parametrize("url", ["", " ", "ftp://x/a", "https:///a", "https://x/" + "a" * 2048,
    "https://[bad", "https://x:bad", "https://x/a\n", "https://user:pass@x/a"])
def test_invalid_urls(url):
    with pytest.raises(InvalidUrlError):
        UrlNormalizer().normalize(url)


def test_model_transitions():
    row = material()
    with pytest.raises(InvalidTransitionError):
        row.transition_to(MaterialStatus.READY, NOW)
    row.transition_to(MaterialStatus.FETCHING, NOW)
    row.transition_to(MaterialStatus.DELETED, NOW)
    assert row.deleted_at == NOW
    with pytest.raises(InvalidTransitionError):
        row.transition_to(MaterialStatus.FETCHING, NOW)
