import pytest
from pydantic import ValidationError

from backend.app.schemas.url_schema import AuditRequest


def test_valid_url():
    request = AuditRequest(url="https://example.com")
    assert str(request.url) == "https://example.com/"


def test_invalid_url():
    with pytest.raises(ValidationError):
        AuditRequest(url="not-a-valid-url")


def test_http_url():
    request = AuditRequest(url="http://example.com")
    assert request.url.scheme == "http"


def test_missing_url():
    with pytest.raises(ValidationError):
        AuditRequest()