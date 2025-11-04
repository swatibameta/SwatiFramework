from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Protocol, Optional

import httpx

try:
    # OpenAI official SDK (v1.x)
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore


# ---------- Interface ----------

class LLMClient(Protocol):
    def chat(self, messages: List[Dict[str, str]]) -> str: ...


# ---------- Implementations ----------

@dataclass
class OpenAIClient:
    """Uses the official OpenAI SDK; supports optional base_url for compatible servers."""
    api_key: str
    model: str
    temperature: float = 0.2
    base_url: Optional[str] = None  # e.g., custom proxy or OAI-compatible server

    def chat(self, messages: List[Dict[str, str]]) -> str:
        if OpenAI is None:
            raise RuntimeError("openai package not installed")
        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
        )
        return (resp.choices[0].message.content or "").strip()


@dataclass
class OpenAICompatibleHTTPClient:
    """
    Generic HTTP client for OpenAI-compatible endpoints (incl. self-hosted gateways).
    """
    api_key: str
    model: str
    base_url: str  # e.g., "https://api.openai.com/v1"
    temperature: float = 0.2
    api_key_header: str = "Authorization"  # "Authorization: Bearer <key>"

    def chat(self, messages: List[Dict[str, str]]) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Content-Type": "application/json",
            self.api_key_header: f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        with httpx.Client(timeout=60.0) as client:
            r = client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()
        return (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()


@dataclass
class AzureOpenAIHTTPClient:
    """
    Azure OpenAI:
      POST {endpoint}/openai/deployments/{deployment_id}/chat/completions?api-version={ver}
      Header: "api-key": <key>
    """
    api_key: str
    deployment: str           # deployment name in Azure
    endpoint: str             # e.g., "https://YOUR-RESOURCE.openai.azure.com"
    api_version: str          # e.g., "2024-08-01-preview"
    temperature: float = 0.2

    def chat(self, messages: List[Dict[str, str]]) -> str:
        url = (
            self.endpoint.rstrip("/")
            + f"/openai/deployments/{self.deployment}/chat/completions"
            + f"?api-version={self.api_version}"
        )
        headers = {"Content-Type": "application/json", "api-key": self.api_key}
        payload = {"messages": messages, "temperature": self.temperature}
        with httpx.Client(timeout=60.0) as client:
            r = client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()
        return (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()


# ---------- Factory ----------

class LLMClientFactory:
    @staticmethod
    def create(
        *,
        provider: str,
        model: str,
        api_key: str,
        base_url: str | None = None,
        azure_endpoint: str | None = None,
        api_version: str | None = None,
        temperature: float = 0.2,
    ) -> LLMClient:
        p = (provider or "openai").lower()

        if p == "openai":
            return OpenAIClient(api_key=api_key, model=model, base_url=base_url, temperature=temperature)

        if p in ("openai_compatible", "oai_compat"):
            if not base_url:
                base_url = "https://api.openai.com/v1"
            return OpenAICompatibleHTTPClient(
                api_key=api_key, model=model, base_url=base_url, temperature=temperature
            )

        if p in ("azure_openai", "azure"):
            if not (azure_endpoint and api_version):
                raise ValueError("azure_openai requires azure_endpoint and api_version")
            return AzureOpenAIHTTPClient(
                api_key=api_key, deployment=model, endpoint=azure_endpoint, api_version=api_version, temperature=temperature
            )

        # Default → OpenAI-compatible HTTP
        if not base_url:
            base_url = "https://api.openai.com/v1"
        return OpenAICompatibleHTTPClient(
            api_key=api_key, model=model, base_url=base_url, temperature=temperature
        )


# ---------- Back-compat shim (what your current graph.py imports) ----------

def make_client(
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    azure_endpoint: str | None = None,
    api_version: str | None = None,
    temperature: float = 0.2,
) -> LLMClient:
    """Compatibility wrapper so older code can import make_client()."""
    return LLMClientFactory.create(
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        azure_endpoint=azure_endpoint,
        api_version=api_version,
        temperature=temperature,
    )
