import pytest
from google.genai import errors, types

import src.generation.generator as gen


class TimeoutException(Exception):
    pass


class ReadTimeout(TimeoutException):
    pass


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "config": config})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(gen.time, "sleep", lambda seconds: None)


def config():
    return types.GenerateContentConfig(max_output_tokens=10)


def api_error(code):
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": "x", "status": "X"}})


def test_timeout_is_set_on_every_request():
    client = FakeClient(["ok"])
    gen.call_with_retry(client, "m", "hi", config())
    sent = client.models.calls[0]["config"]
    assert sent.http_options.timeout == gen.REQUEST_TIMEOUT_MS


def test_a_caller_supplied_http_options_is_kept():
    client = FakeClient(["ok"])
    custom = types.GenerateContentConfig(http_options=types.HttpOptions(timeout=5))
    gen.call_with_retry(client, "m", "hi", custom)
    assert client.models.calls[0]["config"].http_options.timeout == 5


def test_timeout_is_retried_then_succeeds():
    client = FakeClient([ReadTimeout("lent"), "ok"])
    assert gen.call_with_retry(client, "m", "hi", config()) == "ok"
    assert len(client.models.calls) == 2


def test_persistent_timeouts_become_a_retryable_api_error():
    client = FakeClient([ReadTimeout("a"), ReadTimeout("b"), ReadTimeout("c")])
    with pytest.raises(errors.APIError) as caught:
        gen.call_with_retry(client, "m", "hi", config(), attempts=3)
    assert caught.value.code == 503
    assert len(client.models.calls) == 3


def test_builtin_timeout_counts_as_transient():
    client = FakeClient([TimeoutError("socket"), "ok"])
    assert gen.call_with_retry(client, "m", "hi", config()) == "ok"


def test_unrelated_exceptions_are_not_retried():
    client = FakeClient([ValueError("bug")])
    with pytest.raises(ValueError):
        gen.call_with_retry(client, "m", "hi", config())
    assert len(client.models.calls) == 1


def test_non_retryable_api_error_is_not_retried():
    client = FakeClient([api_error(404)])
    with pytest.raises(errors.APIError) as caught:
        gen.call_with_retry(client, "m", "hi", config())
    assert caught.value.code == 404
    assert len(client.models.calls) == 1


def test_fallback_model_is_used_after_timeouts():
    client = FakeClient([ReadTimeout("a")] * 3 + ["from fallback"])
    result = gen.generate_with_fallback(client, ["primary", "secours"], "hi", config())
    assert result == "from fallback"
    assert [call["model"] for call in client.models.calls] == ["primary"] * 3 + ["secours"]


def test_fallback_does_not_hide_a_bad_model_name():
    client = FakeClient([api_error(404)])
    with pytest.raises(errors.APIError):
        gen.generate_with_fallback(client, ["primary", "secours"], "hi", config())
    assert len(client.models.calls) == 1


def test_transient_detection_uses_class_names_so_any_http_library_works():
    assert gen.is_transient_network_error(ReadTimeout("x"))
    assert not gen.is_transient_network_error(ValueError("x"))


def test_deadline_exceeded_goes_straight_to_the_fallback_model():
    client = FakeClient([api_error(504), "ok"])
    result = gen.generate_with_fallback(client, ["primary", "secours"], "hi", config())
    assert result == "ok"
    assert [call["model"] for call in client.models.calls] == ["primary", "secours"]


def test_deadline_exceeded_everywhere_raises_the_last_error():
    client = FakeClient([api_error(504), api_error(504)])
    with pytest.raises(errors.APIError) as caught:
        gen.generate_with_fallback(client, ["primary", "secours"], "hi", config())
    assert caught.value.code == 504
    assert len(client.models.calls) == 2