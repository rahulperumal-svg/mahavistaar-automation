"""Use Pydantic AI to grade chatbot evidence through the AgriNet vLLM API."""

import asyncio
import os
import ssl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from openai import APIError, APITimeoutError, AsyncOpenAI, DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict, StringConstraints
from pydantic_ai import Agent, NativeOutput
from pydantic_ai.exceptions import AgentRunError, ModelConnectionError, ModelHTTPError, ModelTimeoutError
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider


class JudgeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["Pass", "Fail", "Review"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


async def _request(
    model: str, endpoint: str, instructions: str, evidence: str,
    api_key: str, verify: bool | ssl.SSLContext,
) -> JudgeOutput:
    async with AsyncOpenAI(
        base_url=endpoint,
        api_key=api_key,
        organization="",
        project="",
        timeout=45.0,
        max_retries=0,
        http_client=DefaultAsyncHttpxClient(verify=verify, trust_env=False, follow_redirects=False),
    ) as client:
        agent = Agent(
            OpenAIChatModel(
                model,
                provider=OpenAIProvider(openai_client=client),
                profile=OpenAIModelProfile(supports_json_schema_output=True),
            ),
            system_prompt=instructions,
            output_type=NativeOutput(JudgeOutput, strict=True),
            model_settings={"temperature": 0, "max_tokens": 512},
            retries=1,
        )
        async with asyncio.timeout(75):
            return (await agent.run(evidence)).output


def _run(
    model: str, endpoint: str, instructions: str, evidence: str,
    api_key: str, verify: bool | ssl.SSLContext,
) -> JudgeOutput:
    return asyncio.run(_request(model, endpoint, instructions, evidence, api_key, verify))


def evaluate(model: str, endpoint: str, instructions: str, evidence: str) -> dict[str, str]:
    if not model or not endpoint:
        return {
            "verdict": "Not Evaluated",
            "reason": "Set LLM_AGRINET_MODEL_NAME and VLLM_AGRINET_MODEL_URL for the AgriNet judge.",
            "model": model,
        }

    try:
        url = urlsplit(endpoint)
        valid_url = (
            url.scheme in {"http", "https"}
            and bool(url.hostname)
            and url.port != 0
            and url.username is None
            and not (url.query or url.fragment)
        )
    except ValueError:
        valid_url = False
    if not valid_url:
        return {
            "verdict": "Not Evaluated",
            "reason": "VLLM_AGRINET_MODEL_URL must be an HTTP(S) base URL without credentials or query parameters.",
            "model": model,
        }

    api_key = os.getenv("H200_API_KEY", "").strip()
    ca_file = os.getenv("H200_CA", "").strip()
    if (api_key or ca_file) and url.scheme != "https":
        return {
            "verdict": "Not Evaluated",
            "reason": "H200_API_KEY and H200_CA require an HTTPS AgriNet URL.",
            "model": model,
        }

    verify: bool | ssl.SSLContext = True
    if ca_file:
        try:
            ca_path = Path(ca_file).expanduser()
            if not ca_path.is_absolute():
                ca_path = Path(__file__).resolve().parents[2] / ca_path
            verify = ssl.create_default_context(cafile=str(ca_path))
            # The H200 CA omits the X.509 Key Usage extension.
            verify.verify_flags &= ~ssl.VERIFY_X509_STRICT
        except (OSError, RuntimeError, ValueError):
            return {
                "verdict": "Not Evaluated",
                "reason": "H200_CA could not be loaded as a CA certificate.",
                "model": model,
            }

    request_args = (model, endpoint, instructions, evidence, api_key or "not-required", verify)
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            output = _run(*request_args)
        else:
            # Sync Playwright already has an event loop on the calling thread.
            with ThreadPoolExecutor(max_workers=1) as worker:
                output = worker.submit(_run, *request_args).result()
    except ModelHTTPError as error:
        reason = f"AgriNet judge returned HTTP {error.status_code}."
    except (TimeoutError, APITimeoutError, ModelTimeoutError):
        reason = "The AgriNet judge timed out."
    except ModelConnectionError:
        reason = "Cannot connect to the AgriNet judge."
    except APIError as error:
        reason = f"AgriNet judge request failed ({type(error).__name__})."
    except AgentRunError:
        reason = "AgriNet did not return a valid structured verdict."
    else:
        return {"verdict": output.verdict, "reason": output.reason, "model": model}

    return {"verdict": "Not Evaluated", "reason": reason, "model": model}
