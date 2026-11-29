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
            "primary_model": "llama-3.3-70b-versatile",
            "fallback_models": ["llama-3.1-8b-instant"],
            "temperature": 0.0,
            "seed": 69_420,
            "maximum_output_tokens": 2_048,
            "maximum_reply_attempts_per_model": 3,
            "maximum_transient_retries_per_model": 6,
            "minimum_seconds_between_calls": 2.0,
            "initial_backoff_seconds": 2.0,
            "maximum_backoff_seconds": 60.0,
            "request_timeout_seconds": 90.0,
            "is_json_mode_enabled": True,
            "is_cache_enabled": True,
            "cache_directory": "cache/language_model",
            "read_only_cache_directories": []
        }
        self.trace = []
        self.openai_client = None
        self.last_request_time = None
        self.models_without_structured_options = set()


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
        failure_descriptions = []

        for model_name in self.__list_model_names():
            cache_key = self.__build_cache_key(model_name = model_name, messages = messages, reply_model = reply_model)
            cached_reply = self.__read_cached_reply(cache_key = cache_key, reply_model = reply_model, step_name = step_name, model_name = model_name)
            if cached_reply is not None:
                return cached_reply

            try:
                parsed_reply, content, prompt_tokens, completion_tokens, attempt_count, seconds = self.__complete_with_model(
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
                        is_successful = False
                    )
                )
                continue

            self.__write_cache_entry(
                cache_key = cache_key,
                cache_entry = {
                    "step_name": step_name,
                    "model_name": model_name,
                    "content": content,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec = "seconds")
                }
            )
            self.trace.append(
                schemas.TraceEntry(
                    step_name = step_name,
                    model_name = model_name,
                    prompt_tokens = prompt_tokens,
                    completion_tokens = completion_tokens,
                    seconds = round(seconds, 2),
                    attempt_count = attempt_count,
                    is_cache_hit = False
                )
            )
            return parsed_reply

        raise LanguageModelError(f"No model gave a usable reply for the {step_name} step. " + " | ".join(failure_descriptions))


    def __complete_with_model(
            self,
            model_name: str,
            messages: List[dict],
            reply_model: type
    ) -> Tuple[pydantic.BaseModel, str, int, int, int, float]:

        conversation = list(messages)
        reply_attempt_count = 0
        transient_retry_count = 0
        backoff_seconds = self.client_parameters["initial_backoff_seconds"]
        prompt_tokens = 0
        completion_tokens = 0
        last_problem = "no reply was received"
        started_at = time.monotonic()

        while reply_attempt_count < self.client_parameters["maximum_reply_attempts_per_model"]:
            self.__respect_call_spacing()

            try:
                response = self.__send_request(model_name = model_name, messages = conversation)

            except openai.AuthenticationError as error:
                raise ApiKeyError(f"The API key was rejected ({error}). Check the key in the .env file or the app's secrets.")

            except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError) as error:
                transient_retry_count += 1
                if transient_retry_count > self.client_parameters["maximum_transient_retries_per_model"]:
                    raise self.__build_error(message = f"the service stayed unavailable ({type(error).__name__})", prompt_tokens = prompt_tokens, completion_tokens = completion_tokens)
                self.__wait_before_retry(error = error, backoff_seconds = backoff_seconds)
                backoff_seconds = min(backoff_seconds * 2, self.client_parameters["maximum_backoff_seconds"])
                continue

            except openai.BadRequestError as error:
                # some models reject JSON mode or a seed; the request is retried once without them
                if model_name not in self.models_without_structured_options:
                    self.models_without_structured_options.add(model_name)
                    continue
                raise self.__build_error(message = f"the request was rejected ({error})", prompt_tokens = prompt_tokens, completion_tokens = completion_tokens)

            except openai.APIStatusError as error:
                raise self.__build_error(message = f"the API returned status {error.status_code}", prompt_tokens = prompt_tokens, completion_tokens = completion_tokens)

            reply_attempt_count += 1
            content, call_prompt_tokens, call_completion_tokens = self.__read_response(response = response)
            prompt_tokens += call_prompt_tokens
            completion_tokens += call_completion_tokens

            try:
                parsed_reply = self.parse_reply(content = content, reply_model = reply_model)
            except ValueError as error:
                last_problem = str(error)
                conversation = conversation + [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": CORRECTION_TEMPLATE.format(problem = last_problem)}
                ]
                continue

            seconds = time.monotonic() - started_at
            return parsed_reply, content, prompt_tokens, completion_tokens, reply_attempt_count + transient_retry_count, seconds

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


    def __send_request(self, model_name: str, messages: List[dict]):

        request = {
            "model": model_name,
            "messages": messages,
            "temperature": self.client_parameters["temperature"],
            "max_tokens": self.client_parameters["maximum_output_tokens"]
        }

        is_simplified = model_name in self.models_without_structured_options
        if self.client_parameters["is_json_mode_enabled"] and not is_simplified:
            request["response_format"] = {"type": "json_object"}
        if self.client_parameters["seed"] is not None and not is_simplified:
            request["seed"] = self.client_parameters["seed"]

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


    def __read_response(self, response) -> Tuple[str, int, int]:

        choices = getattr(response, "choices", None) or []
        content = choices[0].message.content if choices else ""

        usage = getattr(response, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0

        return content or "", int(prompt_tokens), int(completion_tokens)


    def __respect_call_spacing(self):

        minimum_seconds = self.client_parameters["minimum_seconds_between_calls"]

        if self.last_request_time is not None and minimum_seconds > 0:
            elapsed_seconds = time.monotonic() - self.last_request_time
            if elapsed_seconds < minimum_seconds:
                self.sleep_function(minimum_seconds - elapsed_seconds)

        self.last_request_time = time.monotonic()


    def __wait_before_retry(self, error: Exception, backoff_seconds: float):

        retry_after_seconds = self.__read_retry_after_seconds(error = error)
        wait_seconds = retry_after_seconds if retry_after_seconds is not None else backoff_seconds
        self.sleep_function(min(wait_seconds, self.client_parameters["maximum_backoff_seconds"]))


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


    def __list_model_names(self) -> List[str]:

        model_names = []
        for model_name in [self.client_parameters["primary_model"]] + list(self.client_parameters["fallback_models"]):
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
    ) -> Optional[pydantic.BaseModel]:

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
            return parsed_reply

        return None


    def __write_cache_entry(self, cache_key: str, cache_entry: dict):

        if not self.client_parameters["is_cache_enabled"]:
            return

        cache_directory = pathlib.Path(self.client_parameters["cache_directory"])
        try:
            cache_directory.mkdir(parents = True, exist_ok = True)
            (cache_directory / f"{cache_key}.json").write_text(json.dumps(cache_entry, ensure_ascii = False, indent = 2), encoding = "utf-8")
        except OSError:
            # a read-only file system, as on some free hosts, only disables caching
            pass
