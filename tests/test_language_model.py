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

        # an outcome given as (content, finish_reason) also sets why the reply ended
        content, finish_reason = outcome if isinstance(outcome, tuple) else (outcome, "stop")

        return types.SimpleNamespace(
            choices = [types.SimpleNamespace(message = types.SimpleNamespace(content = content), finish_reason = finish_reason)],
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
    assert client.trace[0].invalid_reply_count == 1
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
    assert "no valid reply" in client.trace[0].failure_reason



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



def test_disabled_cache_writes_leave_no_files(tmp_path):

    client = build_client(
        tmp_path = tmp_path,
        completion_function = RecordingCompletion(outcomes = [VALID_REPLY]),
        client_parameters = {"is_cache_write_enabled": False}
    )

    ask(client = client)

    cache_directory = tmp_path / "cache"
    assert not cache_directory.exists() or not any(cache_directory.iterdir())



def test_a_fallback_models_cache_is_used_before_any_live_call(tmp_path):

    first_client = build_client(tmp_path = tmp_path, completion_function = RecordingCompletion(outcomes = ["bad", "bad", "bad", VALID_REPLY]))
    ask(client = first_client)

    second_completion = RecordingCompletion(outcomes = [])
    second_client = build_client(tmp_path = tmp_path, completion_function = second_completion)
    reply = ask(client = second_client)

    assert reply.questions[0].target_identifier == "THEME-1"
    assert second_completion.requests == []
    assert (second_client.trace[0].model_name, second_client.trace[0].is_cache_hit) == ("fallback-model", True)



def test_recording_copies_exactly_the_replies_a_run_used(tmp_path):

    live_client = build_client(
        tmp_path = tmp_path,
        completion_function = RecordingCompletion(outcomes = [VALID_REPLY]),
        client_parameters = {"recording_directory": str(tmp_path / "recording_live")}
    )
    ask(client = live_client)

    replay_client = build_client(
        tmp_path = tmp_path,
        completion_function = RecordingCompletion(outcomes = []),
        client_parameters = {"recording_directory": str(tmp_path / "recording_replay")}
    )
    ask(client = replay_client)

    live_files = sorted(path.name for path in (tmp_path / "recording_live").iterdir())
    replay_files = sorted(path.name for path in (tmp_path / "recording_replay").iterdir())
    assert len(live_files) == 1
    assert live_files == replay_files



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
    assert client.trace[0].rate_limit_wait_seconds == 1.5



def test_retry_time_is_read_from_the_error_message(tmp_path):

    rate_limit_error = build_status_error(error_class = openai.RateLimitError, status_code = 429, message = "Limit reached. Please try again in 0m45.5s.")
    completion = RecordingCompletion(outcomes = [rate_limit_error, VALID_REPLY])
    sleep_calls = []
    client = build_client(tmp_path = tmp_path, completion_function = completion, sleep_calls = sleep_calls)

    ask(client = client)

    assert sleep_calls == [45.5]



def test_rejected_request_is_retried_without_json_mode_and_seed(tmp_path):

    bad_request_error = build_status_error(error_class = openai.BadRequestError, status_code = 400, message = "response_format is not supported")
    completion = RecordingCompletion(outcomes = [bad_request_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    ask(client = client)

    assert "response_format" in completion.requests[0]
    assert "response_format" not in completion.requests[1]
    assert "seed" not in completion.requests[1]



def test_request_too_large_is_retried_with_a_smaller_output_allowance(tmp_path):

    too_large_error = build_status_error(error_class = openai.APIStatusError, status_code = 413, message = "Request too large for model")
    completion = RecordingCompletion(outcomes = [too_large_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion, client_parameters = {"maximum_output_tokens": 16_000})

    ask(client = client)

    assert [request["max_tokens"] for request in completion.requests] == [16_000, 8_000]



def test_request_too_large_is_retried_with_an_allowance_that_fits_the_reported_limit(tmp_path):

    too_large_error = build_status_error(
        error_class = openai.APIStatusError,
        status_code = 413,
        message = "Request too large for model `primary-model` on tokens per minute (TPM): Limit 8000, Requested 17349, please reduce your message size and try again."
    )
    completion = RecordingCompletion(outcomes = [too_large_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion, client_parameters = {"maximum_output_tokens": 16_000})

    ask(client = client)

    # the prompt took 17,349 - 16,000 = 1,349 tokens, so 8,000 - 1,349 - 200 are left for the reply
    assert [request["max_tokens"] for request in completion.requests] == [16_000, 6_451]



def test_request_too_large_moves_to_the_fallback_model_when_too_little_allowance_would_be_left(tmp_path):

    too_large_error = build_status_error(
        error_class = openai.APIStatusError,
        status_code = 413,
        message = "Request too large for model `primary-model` on tokens per minute (TPM): Limit 8000, Requested 21000, please reduce your message size and try again."
    )
    completion = RecordingCompletion(outcomes = [too_large_error, VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion, client_parameters = {"maximum_output_tokens": 16_000})

    ask(client = client)

    assert [request["model"] for request in completion.requests] == ["primary-model", "fallback-model"]
    assert completion.requests[1]["max_tokens"] == 16_000



def test_a_reply_cut_off_at_the_output_allowance_moves_to_the_fallback_model(tmp_path):

    completion = RecordingCompletion(outcomes = [("", "length"), VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion)

    ask(client = client)

    assert [request["model"] for request in completion.requests] == ["primary-model", "fallback-model"]
    assert "cut off" in client.trace[0].failure_reason



def test_a_long_per_minute_wait_is_waited_out_instead_of_switching_models(tmp_path):

    per_minute_error = build_status_error(
        error_class = openai.RateLimitError,
        status_code = 429,
        message = "Rate limit reached for model `primary-model` on tokens per minute (TPM): Limit 8000, Used 9000, Requested 2000. Please try again in 1m30s."
    )
    completion = RecordingCompletion(outcomes = [per_minute_error, VALID_REPLY])
    sleep_calls = []
    client = build_client(tmp_path = tmp_path, completion_function = completion, sleep_calls = sleep_calls)

    ask(client = client)

    assert [request["model"] for request in completion.requests] == ["primary-model", "primary-model"]
    assert sleep_calls == [60.0]



def test_per_model_request_options_are_sent_and_change_the_cache_key(tmp_path):

    first_completion = RecordingCompletion(outcomes = [VALID_REPLY])
    first_client = build_client(tmp_path = tmp_path, completion_function = first_completion)
    ask(client = first_client)

    second_completion = RecordingCompletion(outcomes = [VALID_REPLY])
    second_client = build_client(
        tmp_path = tmp_path,
        completion_function = second_completion,
        client_parameters = {"model_request_options": {"primary-model": {"reasoning_effort": "low"}}}
    )
    ask(client = second_client)

    assert second_completion.requests[0]["reasoning_effort"] == "low"
    assert second_client.trace[0].is_cache_hit is False



def test_a_used_up_daily_quota_switches_models_at_once_and_is_remembered(tmp_path):

    quota_error = build_status_error(
        error_class = openai.RateLimitError,
        status_code = 429,
        message = "Rate limit reached on tokens per day (TPD). Please try again in 7m25.392s."
    )
    completion = RecordingCompletion(outcomes = [quota_error, VALID_REPLY, VALID_REPLY])
    sleep_calls = []
    client = build_client(tmp_path = tmp_path, completion_function = completion, sleep_calls = sleep_calls, client_parameters = {"is_cache_enabled": False})

    ask(client = client)
    ask(client = client)

    assert sleep_calls == []
    assert [request["model"] for request in completion.requests] == ["primary-model", "fallback-model", "fallback-model"]
    assert "free quota" in client.trace[0].failure_reason



def test_a_step_can_use_its_own_models_first(tmp_path):

    completion = RecordingCompletion(outcomes = [VALID_REPLY])
    client = build_client(tmp_path = tmp_path, completion_function = completion, client_parameters = {"step_models": {"next_questions": ["small-model"]}})

    ask(client = client)

    assert completion.requests[0]["model"] == "small-model"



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
