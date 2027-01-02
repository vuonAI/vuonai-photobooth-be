from types import SimpleNamespace

import pytest

from photobooth.services import sepay


def test_lists_sandbox_bank_accounts_with_bearer_token(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.setenv("SEPAY_API_TOKEN", "sandbox-token")
    monkeypatch.setenv("SEPAY_TIMEOUT_MS", "10000")
    calls = []

    def get(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(status_code=200, json=lambda: {"data": []})

    monkeypatch.setattr(sepay.requests, "get", get)

    mode, accounts = sepay.list_bank_accounts()

    assert mode == "sandbox"
    assert accounts == {"data": []}
    assert calls[0][0] == "https://userapi-sandbox.sepay.vn/v2/bank-accounts"
    assert calls[0][1]["headers"] == {"Authorization": "Bearer sandbox-token", "Accept": "application/json"}
    assert calls[0][1]["timeout"] == 10
    assert calls[0][1]["allow_redirects"] is False


def test_missing_api_token_does_not_make_a_request(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.delenv("SEPAY_API_TOKEN", raising=False)
    monkeypatch.setattr(sepay.requests, "get", lambda *args, **kwargs: pytest.fail("unexpected request"))

    with pytest.raises(sepay.SepayAPIError, match="SEPAY_API_TOKEN is not configured"):
        sepay.list_bank_accounts()


def test_invalid_mode_does_not_fall_back_to_live_or_sandbox(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "other")
    monkeypatch.setenv("SEPAY_API_TOKEN", "sandbox-token")
    monkeypatch.setattr(sepay.requests, "get", lambda *args, **kwargs: pytest.fail("unexpected request"))

    with pytest.raises(sepay.SepayAPIError, match="SEPAY_MODE must be sandbox or live"):
        sepay.list_bank_accounts()


def test_retries_temporary_server_errors_a_bounded_number_of_times(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.setenv("SEPAY_API_TOKEN", "sandbox-token")
    attempts = []
    responses = [SimpleNamespace(status_code=503), SimpleNamespace(status_code=503), SimpleNamespace(status_code=200, json=lambda: [])]

    def get(*args, **kwargs):
        attempts.append(1)
        return responses.pop(0)

    monkeypatch.setattr(sepay.requests, "get", get)
    monkeypatch.setattr(sepay.time, "sleep", lambda _: None)

    mode, accounts = sepay.list_bank_accounts()

    assert mode == "sandbox"
    assert accounts == []
    assert len(attempts) == 3


def test_does_not_retry_authentication_errors(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.setenv("SEPAY_API_TOKEN", "invalid-token")
    attempts = []

    def get(*args, **kwargs):
        attempts.append(1)
        return SimpleNamespace(status_code=401)

    monkeypatch.setattr(sepay.requests, "get", get)

    with pytest.raises(sepay.SepayAPIError, match="HTTP 401"):
        sepay.list_bank_accounts()
    assert len(attempts) == 1


def test_retries_network_errors_and_returns_sanitized_message(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.setenv("SEPAY_API_TOKEN", "do-not-log-this-token")
    attempts = []

    def get(*args, **kwargs):
        attempts.append(1)
        raise sepay.requests.Timeout("request with secret header")

    monkeypatch.setattr(sepay.requests, "get", get)
    monkeypatch.setattr(sepay.time, "sleep", lambda _: None)

    with pytest.raises(sepay.SepayAPIError, match="Could not connect") as error:
        sepay.list_bank_accounts()
    assert "do-not-log-this-token" not in str(error.value)
    assert len(attempts) == 3


def test_rejects_invalid_json_response(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SEPAY_MODE", "sandbox")
    monkeypatch.setenv("SEPAY_API_TOKEN", "sandbox-token")

    def invalid_json():
        raise ValueError("not json")

    monkeypatch.setattr(sepay.requests, "get", lambda *args, **kwargs: SimpleNamespace(status_code=200, json=invalid_json))

    with pytest.raises(sepay.SepayAPIError, match="invalid JSON"):
        sepay.list_bank_accounts()
