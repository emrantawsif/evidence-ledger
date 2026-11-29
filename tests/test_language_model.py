"""
Tests for the language-model client: parsing, retries, fallbacks, caching and rate limits.
"""

import types

import httpx2
import openai
import pytest

from evidence_ledger import language_model
from evidence_ledger import schemas


VALID_REPLY = '{"questions": [{"target_identifier": "THEME-1", "question": "Tell me about the last time."}]}'



class RecordingCompletion:
    """
    A chat-completions stand-in that returns or raises queued outcomes and records requests.
    """

    def __init__(self, outcomes):

        self.outcomes = list(outcomes)
        self.requests = []


    def __call__(self, **request):

        self.requests.append(request)
        outcome = self.outcomes.pop(0)

        if isinstance(outcome, Exception):
            raise outcome

        return types.SimpleNamespace(
            choices = [types.SimpleNamespace(message = types.SimpleNamespace(content = outcome))],
            usage = types.SimpleNamespace(prompt_tokens = 100, completion_tokens = 20)
        )



def build_client(tmp_path, completion_function, sleep_calls = None, client_parameters = None):

    parameters = {
        "cache_directory": str(tmp_path / "cache"),
        "minimum_seconds_between_calls": 0.0,
        "primary_model": "primary-model",
        "fallback_models": ["fallback-model"]
    }
    parameters.update(client_parameters or {})
    sleep_calls = sleep_calls if sleep_calls is not None else []

    return language_model.LanguageModelClient(
        client_parameters = parameters,
        completion_function = completion_function,
        sleep_function = sleep_calls.append
    )


def build_status_error(error_class, status_code: int, message: str, headers = None):

    request = httpx2.Request("POST", "https://example.invalid/v1/chat/completions")
    response = httpx2.Response(status_code, headers = headers or {}, request = request)
    return error_class(message, response = response, body = None)


def ask(client):

    return client.complete_json(
        step_name = "next_questions",
        system_prompt = "Reply with JSON.",
        user_prompt = "Targets: THEME-1",
        reply_model = schemas.NextQuestionsReply
    )



def test_valid_reply_is_parsed_and_traced(tmp_path):

    completion = RecordingCompletion(outcomes = [VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    reply = ask(client = client)

    assert reply.questions[0].target_identifier == "THEME-1"
    assert completion.requests[0]["response_format"] == {"type": "json_object"}
    assert completion.requests[0]["seed"] == 69_420
    assert completion.requests[0]["temperature"] == 0.0
    assert len(client.trace) == 1
    assert client.trace[0].prompt_tokens == 100
    assert client.trace[0].is_cache_hit is False



def test_reply_inside_code_fences_and_thinking_is_parsed(tmp_path):

    completion = RecordingCompletion(outcomes = ["<think>{not json}</think>\nHere it is:\n```json\n" + VALID_REPLY + "\n```"])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    reply = ask(client = client)

    assert reply.questions[0].question == "Tell me about the last time."



def test_invalid_reply_is_corrected_and_retried(tmp_path):

    completion = RecordingCompletion(outcomes = ['{"questions": [{"question": "missing target"}]}', VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    reply = ask(client = client)

    assert len(reply.questions) == 1
    assert len(completion.requests) == 2
    correction_message = completion.requests[1]["messages"][-1]
    assert correction_message["role"] == "user"
    assert "could not be used" in correction_message["content"]
    assert "target_identifier" in correction_message["content"]



def test_fallback_model_is_used_when_the_primary_keeps_failing(tmp_path):

    completion = RecordingCompletion(outcomes = ["no json here", "still no json", "nothing", VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    reply = ask(client = client)

    assert reply.questions[0].target_identifier == "THEME-1"
    assert [request["model"] for request in completion.requests] == ["primary-model"] * 3 + ["fallback-model"]
    assert [(trace_entry.model_name, trace_entry.is_successful) for trace_entry in client.trace] == [("primary-model", False), ("fallback-model", True)]
    assert client.trace[0].prompt_tokens == 300



def test_every_model_failing_raises_a_language_model_error(tmp_path):

    completion = RecordingCompletion(outcomes = ["bad"] * 6)
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    with pytest.raises(language_model.LanguageModelError, match = "No model gave a usable reply"):
        ask(client = client)



def test_cached_reply_needs_no_call(tmp_path):

    first_client = build_client(tmp_path = tmp_path, completion_function = RecordingCompletion(outcomes = [VALID_REPLY]))
    ask(client = first_client)

    second_completion = RecordingCompletion(outcomes = [])
    second_client = build_client(tmp_path = tmp_path, completion_function = second_completion)
    reply = ask(client = second_client)

    assert reply.questions[0].target_identifier == "THEME-1"
    assert second_completion.requests == []
    assert second_client.trace[0].is_cache_hit is True



def test_read_only_cache_directory_is_used(tmp_path):

    first_client = build_client(tmp_path = tmp_path, completion_function = RecordingCompletion(outcomes = [VALID_REPLY]))
    ask(client = first_client)

    second_client = build_client(
        tmp_path = tmp_path,
        completion_function = RecordingCompletion(outcomes = []),
        client_parameters = {"cache_directory": str(tmp_path / "empty"), "read_only_cache_directories": [str(tmp_path / "cache")]}
    )

    assert ask(client = second_client).questions[0].target_identifier == "THEME-1"



def test_missing_api_key_raises_a_clear_error(tmp_path):

    client = language_model.LanguageModelClient(
        client_parameters = {
            "cache_directory": str(tmp_path / "cache"),
            "api_key_environment_variable": "EVIDENCE_LEDGER_TEST_KEY_THAT_IS_NEVER_SET",
            "minimum_seconds_between_calls": 0.0
        }
    )

    assert client.has_api_key() is False
    with pytest.raises(language_model.ApiKeyError, match = "No API key is set"):
        ask(client = client)



def test_rate_limit_waits_for_the_retry_after_time(tmp_path):

    rate_limit_error = build_status_error(error_class = openai.RateLimitError, status_code = 429, message = "Rate limit reached.", headers = {"retry-after": "1.5"})
    completion = RecordingCompletion(outcomes = [rate_limit_error, VALID_REPLY])
    sleep_calls = []
    client = build_client(tmp_path = tmp_path, completion_function = completion, sleep_calls = sleep_calls)

    reply = ask(client = client)

    assert reply.questions[0].target_identifier == "THEME-1"
    assert sleep_calls == [1.5]
    assert client.trace[0].attempt_count == 2



def test_retry_time_is_read_from_the_error_message(tmp_path):

    rate_limit_error = build_status_error(error_class = openai.RateLimitError, status_code = 429, message = "Limit reached. Please try again in 1m2.5s.")
    completion = RecordingCompletion(outcomes = [rate_limit_error, VALID_REPLY])
    sleep_calls = []
    client = build_client(tmp_path = tmp_path, completion_function = completion, sleep_calls = sleep_calls)

    ask(client = client)

    assert sleep_calls == [60.0]



def test_rejected_request_is_retried_without_json_mode_and_seed(tmp_path):

    bad_request_error = build_status_error(error_class = openai.BadRequestError, status_code = 400, message = "response_format is not supported")
    completion = RecordingCompletion(outcomes = [bad_request_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    ask(client = client)

    assert "response_format" in completion.requests[0]
    assert "response_format" not in completion.requests[1]
    assert "seed" not in completion.requests[1]



def test_rejected_api_key_stops_without_trying_fallbacks(tmp_path):

    authentication_error = build_status_error(error_class = openai.AuthenticationError, status_code = 401, message = "Invalid API key")
    completion = RecordingCompletion(outcomes = [authentication_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    with pytest.raises(language_model.ApiKeyError, match = "rejected"):
        ask(client = client)

    assert len(completion.requests) == 1



def test_parse_reply_explains_what_is_wrong():

    client = language_model.LanguageModelClient()

    with pytest.raises(ValueError, match = "no JSON object"):
        client.parse_reply(content = "Sorry, I cannot help.", reply_model = schemas.NextQuestionsReply)

    with pytest.raises(ValueError, match = "questions"):
        client.parse_reply(content = '{"answers": []}', reply_model = schemas.NextQuestionsReply)
