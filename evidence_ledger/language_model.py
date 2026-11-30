"""
A small, provider-agnostic client for structured replies from free language models.

The client talks to any endpoint that follows the OpenAI chat-completions
interface, which covers Groq's free tier, a local Ollama server and the free
models on OpenRouter. It adds what a free tier needs: spacing between calls,
waiting on rate limits, retries with a correction message when a reply does not
match the required structure, fallback models, a response cache and a trace of
every call for the AI Disclosure Statement.
"""

import datetime
import hashlib
import json
import os
import pathlib
import re
import time
from typing import Callable, List, Optional, Tuple

import openai
import pydantic

from evidence_ledger import schemas


CORRECTION_TEMPLATE = (
    "Your previous reply could not be used. {problem} "
    "Reply again with a single JSON object only, following the structure described in the instructions, with no other text."
)
RETRY_AFTER_PATTERN = re.compile(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)(ms|s)", flags = re.IGNORECASE)
REQUEST_SIZE_PATTERN = re.compile(r"Limit\s+(\d+),\s*Requested\s+(\d+)", flags = re.IGNORECASE)
DAILY_LIMIT_PATTERN = re.compile(r"per day|\((?:TPD|RPD)\)", flags = re.IGNORECASE)
THINKING_PATTERN = re.compile(r"<think>.*?</think>", flags = re.DOTALL | re.IGNORECASE)
CODE_FENCE_PATTERN = re.compile(r"```(?:json)?\s*(.*?)```", flags = re.DOTALL | re.IGNORECASE)



class LanguageModelError(RuntimeError):
    """
    Raised when no configured model produces a usable reply.
    """

    prompt_tokens = 0
    completion_tokens = 0



class ApiKeyError(LanguageModelError):
    """
    Raised when the API key is missing or rejected, which no fallback model can fix.
    """



class LanguageModelClient:

    def __init__(
            self,
            client_parameters: Optional[dict] = None,
            api_key: Optional[str] = None,
            completion_function: Optional[Callable] = None,
            sleep_function: Optional[Callable] = None
    ):
        """
        Initialise the client with its default parameters and any overrides.

        Parameters
        ----------
        client_parameters : dict, optional
            Overrides for the default endpoint, models, retry and cache settings.
        api_key : str, optional
            The API key. If omitted, it is read from the environment variable
            named in ``client_parameters["api_key_environment_variable"]``.
        completion_function : callable, optional
            A replacement for the chat-completions call, used in tests.
        sleep_function : callable, optional
            A replacement for ``time.sleep``, used in tests.
        """

        self.api_key = api_key
        self.completion_function = completion_function
        self.sleep_function = sleep_function or time.sleep

        self.__initialize_variables()
        self.update_client_parameters(client_parameters)


    def __initialize_variables(self):

        self.client_parameters = {
            "base_url": "https://api.groq.com/openai/v1",
            "api_key_environment_variable": "GROQ_API_KEY",
            "is_api_key_required": True,
            "primary_model": "openai/gpt-oss-120b",
            "fallback_models": ["qwen/qwen3.8-27b", "openai/gpt-oss-20b"],
            "model_request_options": {},
            "temperature": 0.0,
            "seed": 69_420,
            "maximum_output_tokens": 16_000,
            "minimum_output_tokens": 4_000,
            "output_token_margin": 200,
            "step_models": {
                "extraction": ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
            },
            "maximum_reply_attempts_per_model": 3,
            "maximum_transient_retries_per_model": 6,
            "minimum_seconds_between_calls": 2.0,
            "initial_backoff_seconds": 2.0,
            "maximum_backoff_seconds": 60.0,
            "maximum_worthwhile_wait_seconds": 300.0,
            "request_timeout_seconds": 90.0,
            "is_json_mode_enabled": True,
            "is_cache_enabled": True,
            "is_cache_write_enabled": True,
            "cache_directory": "cache/language_model",
            "read_only_cache_directories": [],
            "recording_directory": None
        }
        self.trace = []
        self.openai_client = None
        self.last_request_time = None
        self.models_without_structured_options = set()
        self.exhausted_models = {}


    def update_client_parameters(self, client_parameters: dict):

        if client_parameters:
            self.client_parameters.update(client_parameters)

        # a changed endpoint or key needs a new connection
        self.openai_client = None


    def has_api_key(self) -> bool:
        """
        Return whether an API key is available, or not needed, for live calls.
        """

        if not self.client_parameters["is_api_key_required"] or self.completion_function is not None:
            return True

        return bool(self.__read_api_key())


    def list_available_models(self) -> List[str]:
        """
        Return the identifiers of the models the configured endpoint offers.

        Returns
        -------
        list of str
            The model identifiers, sorted alphabetically.

        Raises
        ------
        ApiKeyError
            If no API key is configured.
        """

        model_page = self.__get_openai_client().models.list()
        return sorted(model.id for model in model_page)


    def complete_json(
            self,
            step_name: str,
            system_prompt: str,
            user_prompt: str,
            reply_model: type
    ) -> pydantic.BaseModel:
        """
        Ask for a structured reply and return it once it validates.

        The cache is consulted first for each model. A live reply that fails
        validation is answered with a correction message and retried; if a
        model keeps failing, the next fallback model is tried.

        Parameters
        ----------
        step_name : str
            The pipeline step, recorded in the trace.
        system_prompt : str
            The instructions, including the required JSON structure.
        user_prompt : str
            The material to work on.
        reply_model : type
            The pydantic model the reply must validate against.

        Returns
        -------
        pydantic.BaseModel
            The validated reply.

        Raises
        ------
        ApiKeyError
            If a live call is needed but the API key is missing or rejected.
        LanguageModelError
            If no model produced a valid reply.
        """

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        model_names = self.__list_model_names(step_name = step_name)
        failure_descriptions = []

        # every model's cache is searched before any live call, so that a recorded run replays without a key
        for model_name in model_names:
            cache_key = self.__build_cache_key(model_name = model_name, messages = messages, reply_model = reply_model)
            cached_result = self.__read_cached_reply(cache_key = cache_key, reply_model = reply_model, step_name = step_name, model_name = model_name)
            if cached_result is not None:
                parsed_reply, cache_entry = cached_result
                self.__record_entry(cache_key = cache_key, cache_entry = cache_entry)
                return parsed_reply

        for model_name in model_names:
            cache_key = self.__build_cache_key(model_name = model_name, messages = messages, reply_model = reply_model)

            if time.monotonic() < self.exhausted_models.get(model_name, 0.0):
                failure_descriptions.append(f"{model_name}: skipped because its free quota is used up")
                continue

            try:
                parsed_reply, content, call_statistics = self.__complete_with_model(
                    model_name = model_name,
                    messages = messages,
                    reply_model = reply_model
                )
            except ApiKeyError:
                raise
            except LanguageModelError as error:
                failure_descriptions.append(f"{model_name}: {error}")
                self.trace.append(
                    schemas.TraceEntry(
                        step_name = step_name,
                        model_name = model_name,
                        prompt_tokens = error.prompt_tokens,
                        completion_tokens = error.completion_tokens,
                        seconds = 0.0,
                        attempt_count = 0,
                        is_cache_hit = False,
                        is_successful = False,
                        failure_reason = str(error)[:300]
                    )
                )
                continue

            cache_entry = {
                "step_name": step_name,
                "model_name": model_name,
                "content": content,
                "prompt_tokens": call_statistics["prompt_tokens"],
                "completion_tokens": call_statistics["completion_tokens"],
                "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec = "seconds")
            }
            self.__write_cache_entry(cache_key = cache_key, cache_entry = cache_entry)
            self.__record_entry(cache_key = cache_key, cache_entry = cache_entry)
            self.trace.append(schemas.TraceEntry(step_name = step_name, model_name = model_name, is_cache_hit = False, **call_statistics))
            return parsed_reply

        raise LanguageModelError(f"No model gave a usable reply for the {step_name} step. " + " | ".join(failure_descriptions))


    def __complete_with_model(
            self,
            model_name: str,
            messages: List[dict],
            reply_model: type
    ) -> Tuple[pydantic.BaseModel, str, dict]:

        conversation = list(messages)
        reply_attempt_count = 0
        transient_retry_count = 0
        invalid_reply_count = 0
        rate_limit_wait_seconds = 0.0
        backoff_seconds = self.client_parameters["initial_backoff_seconds"]
        output_tokens = self.client_parameters["maximum_output_tokens"]
        prompt_tokens = 0
        completion_tokens = 0
        last_problem = "no reply was received"
        started_at = time.monotonic()

        while reply_attempt_count < self.client_parameters["maximum_reply_attempts_per_model"]:
            self.__respect_call_spacing()

            try:
                response = self.__send_request(model_name = model_name, messages = conversation, output_tokens = output_tokens)

            except openai.AuthenticationError as error:
                raise ApiKeyError(f"The API key was rejected ({error}). Check the key in the .env file or the app's secrets.")

            except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError) as error:
                retry_after_seconds = self.__read_retry_after_seconds(error = error)

                # a used-up quota (for example tokens per day) is not worth waiting for: the next free model takes over
                if isinstance(error, openai.RateLimitError) and self.__is_quota_used_up(error = error, retry_after_seconds = retry_after_seconds):
                    frees_up_seconds = retry_after_seconds if retry_after_seconds is not None else self.client_parameters["maximum_worthwhile_wait_seconds"]
                    self.exhausted_models[model_name] = time.monotonic() + frees_up_seconds
                    raise self.__build_error(
                        message = f"the free quota for this model is used up and frees up in about {max(frees_up_seconds / 60, 1):.0f} minutes",
                        prompt_tokens = prompt_tokens,
                        completion_tokens = completion_tokens
                    )

                transient_retry_count += 1
                if transient_retry_count > self.client_parameters["maximum_transient_retries_per_model"]:
                    raise self.__build_error(message = f"the service stayed unavailable ({type(error).__name__})", prompt_tokens = prompt_tokens, completion_tokens = completion_tokens)
                rate_limit_wait_seconds += self.__wait_before_retry(error = error, backoff_seconds = backoff_seconds)
                backoff_seconds = min(backoff_seconds * 2, self.client_parameters["maximum_backoff_seconds"])
                continue

            except openai.BadRequestError as error:
                # some models reject JSON mode or a seed; the request is retried once without them
                if model_name not in self.models_without_structured_options:
                    self.models_without_structured_options.add(model_name)
                    continue
                raise self.__build_error(message = f"the request was rejected ({error})", prompt_tokens = prompt_tokens, completion_tokens = completion_tokens)

            except openai.APIStatusError as error:
                # a request that is too large for the free tier's per-minute limit is retried with an output allowance that fits
                fitted_output_tokens = self.__fit_output_tokens(error = error, output_tokens = output_tokens) if error.status_code == 413 else None
                if fitted_output_tokens is not None:
                    output_tokens = fitted_output_tokens
                    continue
                raise self.__build_error(
                    message = f"the API returned status {error.status_code} ({str(error)[:200]})",
                    prompt_tokens = prompt_tokens,
                    completion_tokens = completion_tokens
                )

            reply_attempt_count += 1
            content, call_prompt_tokens, call_completion_tokens, finish_reason = self.__read_response(response = response)
            prompt_tokens += call_prompt_tokens
            completion_tokens += call_completion_tokens

            try:
                parsed_reply = self.parse_reply(content = content, reply_model = reply_model)
            except ValueError as error:
                invalid_reply_count += 1
                last_problem = str(error)

                # a reply cut off at the output allowance would be cut off again, so the next model takes over
                if finish_reason == "length":
                    raise self.__build_error(
                        message = f"the reply was cut off at the output allowance of {output_tokens} tokens",
                        prompt_tokens = prompt_tokens,
                        completion_tokens = completion_tokens
                    )

                conversation = conversation + [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": CORRECTION_TEMPLATE.format(problem = last_problem)}
                ]
                continue

            call_statistics = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "seconds": round(time.monotonic() - started_at, 2),
                "attempt_count": reply_attempt_count + transient_retry_count,
                "rate_limit_wait_seconds": round(rate_limit_wait_seconds, 2),
                "invalid_reply_count": invalid_reply_count
            }
            return parsed_reply, content, call_statistics

        raise self.__build_error(
            message = f"no valid reply after {reply_attempt_count} attempts ({last_problem})",
            prompt_tokens = prompt_tokens,
            completion_tokens = completion_tokens
        )


    def parse_reply(self, content: str, reply_model: type) -> pydantic.BaseModel:
        """
        Extract the JSON object from a reply and validate it.

        Parameters
        ----------
        content : str
            The raw reply text.
        reply_model : type
            The pydantic model the reply must validate against.

        Returns
        -------
        pydantic.BaseModel
            The validated reply.

        Raises
        ------
        ValueError
            If the reply holds no JSON object, or the object does not match
            ``reply_model``. The message describes the problem so that it can
            be sent back to the model.
        """

        text = THINKING_PATTERN.sub("", content or "").strip()
        fence_match = CODE_FENCE_PATTERN.search(text)
        if fence_match:
            text = fence_match.group(1).strip()

        object_start = text.find("{")
        object_end = text.rfind("}")
        if object_start < 0 or object_end <= object_start:
            raise ValueError("The reply contained no JSON object.")

        try:
            reply_data = json.loads(text[object_start:object_end + 1])
        except json.JSONDecodeError as error:
            raise ValueError(f"The reply was not valid JSON ({error.msg} at character {error.pos}).")

        try:
            return reply_model.model_validate(reply_data)
        except pydantic.ValidationError as error:
            problem_descriptions = [
                ".".join(str(location_part) for location_part in error_detail["loc"]) + ": " + error_detail["msg"]
                for error_detail in error.errors()[:5]
            ]
            raise ValueError("The reply did not match the required structure (" + "; ".join(problem_descriptions) + ").")


    def __send_request(self, model_name: str, messages: List[dict], output_tokens: int):

        request = {
            "model": model_name,
            "messages": messages,
            "temperature": self.client_parameters["temperature"],
            "max_tokens": output_tokens
        }

        is_simplified = model_name in self.models_without_structured_options
        if self.client_parameters["is_json_mode_enabled"] and not is_simplified:
            request["response_format"] = {"type": "json_object"}
        if self.client_parameters["seed"] is not None and not is_simplified:
            request["seed"] = self.client_parameters["seed"]
        if not is_simplified:
            # options such as a reasoning effort apply to some models only, so they are set per model
            request.update(self.client_parameters["model_request_options"].get(model_name, {}))

        if self.completion_function is not None:
            return self.completion_function(**request)

        return self.__get_openai_client().chat.completions.create(**request, timeout = self.client_parameters["request_timeout_seconds"])


    def __get_openai_client(self) -> openai.OpenAI:

        if self.openai_client is None:
            api_key = self.__read_api_key()

            if not api_key and self.client_parameters["is_api_key_required"]:
                raise ApiKeyError(
                    f"No API key is set. Put a free key in the {self.client_parameters['api_key_environment_variable']} "
                    "line of the .env file, or in the app's secrets."
                )

            self.openai_client = openai.OpenAI(
                api_key = api_key or "not-needed",
                base_url = self.client_parameters["base_url"],
                max_retries = 0
            )

        return self.openai_client


    def __read_api_key(self) -> str:

        if self.api_key:
            return self.api_key.strip()

        return os.environ.get(self.client_parameters["api_key_environment_variable"], "").strip()


    def __read_response(self, response) -> Tuple[str, int, int, Optional[str]]:

        choices = getattr(response, "choices", None) or []
        content = choices[0].message.content if choices else ""
        finish_reason = getattr(choices[0], "finish_reason", None) if choices else None

        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0

        return content or "", int(prompt_tokens), int(completion_tokens), finish_reason


    def __fit_output_tokens(self, error: Exception, output_tokens: int) -> Optional[int]:
        """
        Return a smaller output allowance after a "request too large" reply, or None if none is worth trying.

        Groq's free tier reports the per-minute limit and the size of the
        rejected request, which is the prompt plus the output allowance. The
        new allowance then fills the limit, less a margin. Without those
        figures, the allowance is halved.
        """

        size_match = REQUEST_SIZE_PATTERN.search(str(error))
        if size_match:
            token_limit = int(size_match.group(1))
            requested_tokens = int(size_match.group(2))
            estimated_prompt_tokens = max(requested_tokens - output_tokens, 0)
            fitted_output_tokens = token_limit - estimated_prompt_tokens - self.client_parameters["output_token_margin"]
        else:
            fitted_output_tokens = output_tokens // 2

        # below the minimum, a reasoning model would be cut off before it answers
        if fitted_output_tokens < self.client_parameters["minimum_output_tokens"] or fitted_output_tokens >= output_tokens:
            return None

        return fitted_output_tokens


    def __is_quota_used_up(self, error: Exception, retry_after_seconds: Optional[float]) -> bool:

        # a daily limit frees up only after hours; a per-minute limit is worth waiting for unless the wait is very long
        if DAILY_LIMIT_PATTERN.search(str(error)):
            return True

        return retry_after_seconds is not None and retry_after_seconds > self.client_parameters["maximum_worthwhile_wait_seconds"]


    def __respect_call_spacing(self):

        minimum_seconds = self.client_parameters["minimum_seconds_between_calls"]

        if self.last_request_time is not None and minimum_seconds > 0:
            elapsed_seconds = time.monotonic() - self.last_request_time
            if elapsed_seconds < minimum_seconds:
                self.sleep_function(minimum_seconds - elapsed_seconds)

        self.last_request_time = time.monotonic()


    def __wait_before_retry(self, error: Exception, backoff_seconds: float) -> float:

        retry_after_seconds = self.__read_retry_after_seconds(error = error)
        wait_seconds = retry_after_seconds if retry_after_seconds is not None else backoff_seconds
        wait_seconds = min(wait_seconds, self.client_parameters["maximum_backoff_seconds"])
        self.sleep_function(wait_seconds)
        return wait_seconds


    def __read_retry_after_seconds(self, error: Exception) -> Optional[float]:

        response = getattr(error, "response", None)
        headers = getattr(response, "headers", None)

        if headers is not None and hasattr(headers, "get"):
            header_value = headers.get("retry-after")
            if header_value:
                try:
                    return float(header_value)
                except ValueError:
                    pass

        message_match = RETRY_AFTER_PATTERN.search(str(error))
        if message_match:
            minutes = float(message_match.group(1) or 0)
            value = float(message_match.group(2))
            seconds = value / 1_000 if message_match.group(3).lower() == "ms" else value
            return minutes * 60 + seconds

        return None


    def __build_error(self, message: str, prompt_tokens: int, completion_tokens: int) -> LanguageModelError:

        error = LanguageModelError(message)
        error.prompt_tokens = prompt_tokens
        error.completion_tokens = completion_tokens
        return error


    def __list_model_names(self, step_name: str = "") -> List[str]:

        # a step can name its own models, for example a smaller model for the simple per-interview step
        step_kind = step_name.split(":")[0]
        step_model_names = list(self.client_parameters["step_models"].get(step_kind, []))
        default_model_names = [self.client_parameters["primary_model"]] + list(self.client_parameters["fallback_models"])

        model_names = []
        for model_name in step_model_names + default_model_names:
            if model_name and model_name not in model_names:
                model_names.append(model_name)

        return model_names


    def __build_cache_key(self, model_name: str, messages: List[dict], reply_model: type) -> str:

        key_material = json.dumps(
            {
                "base_url": self.client_parameters["base_url"],
                "model_name": model_name,
                "messages": messages,
                "temperature": self.client_parameters["temperature"],
                "seed": self.client_parameters["seed"],
                "maximum_output_tokens": self.client_parameters["maximum_output_tokens"],
                "request_options": self.client_parameters["model_request_options"].get(model_name, {}),
                "reply_model": reply_model.__name__
            },
            sort_keys = True,
            ensure_ascii = False
        )

        return hashlib.sha256(key_material.encode("utf-8")).hexdigest()


    def __read_cached_reply(
            self,
            cache_key: str,
            reply_model: type,
            step_name: str,
            model_name: str
    ) -> Optional[Tuple[pydantic.BaseModel, dict]]:

        if not self.client_parameters["is_cache_enabled"]:
            return None

        cache_directories = [self.client_parameters["cache_directory"]] + list(self.client_parameters["read_only_cache_directories"])
        for cache_directory in cache_directories:
            cache_path = pathlib.Path(cache_directory) / f"{cache_key}.json"
            if not cache_path.is_file():
                continue

            try:
                cache_entry = json.loads(cache_path.read_text(encoding = "utf-8"))
                parsed_reply = self.parse_reply(content = cache_entry["content"], reply_model = reply_model)
            except (ValueError, KeyError, OSError):
                # a damaged or outdated cache entry is ignored rather than trusted
                continue

            self.trace.append(
                schemas.TraceEntry(
                    step_name = step_name,
                    model_name = model_name,
                    prompt_tokens = int(cache_entry.get("prompt_tokens", 0)),
                    completion_tokens = int(cache_entry.get("completion_tokens", 0)),
                    seconds = 0.0,
                    attempt_count = 0,
                    is_cache_hit = True
                )
            )
            return parsed_reply, cache_entry

        return None


    def __record_entry(self, cache_key: str, cache_entry: dict):

        # recording copies exactly the replies a run used, for example to ship a replayable sample run
        recording_directory = self.client_parameters["recording_directory"]
        if not recording_directory:
            return

        recording_path = pathlib.Path(recording_directory)
        recording_path.mkdir(parents = True, exist_ok = True)
        (recording_path / f"{cache_key}.json").write_text(json.dumps(cache_entry, ensure_ascii = False, indent = 2), encoding = "utf-8")


    def __write_cache_entry(self, cache_key: str, cache_entry: dict):

        # replies quote the transcripts, so a founder's own interviews are never written to disk
        if not self.client_parameters["is_cache_enabled"] or not self.client_parameters["is_cache_write_enabled"]:
            return

        cache_directory = pathlib.Path(self.client_parameters["cache_directory"])
        try:
            cache_directory.mkdir(parents = True, exist_ok = True)
            (cache_directory / f"{cache_key}.json").write_text(json.dumps(cache_entry, ensure_ascii = False, indent = 2), encoding = "utf-8")
        except OSError:
            # a read-only file system, as on some free hosts, only disables caching
            pass
