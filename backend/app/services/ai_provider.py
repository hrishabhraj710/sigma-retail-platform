from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings


@dataclass
class AIResponse:
    text: str
    ai_mode: str  # "ollama" | "deterministic_fallback"
    model: Optional[str]
    provider: str
    available: bool


def check_ai_health() -> Dict[str, Any]:
    settings = get_settings()
    if not settings.AI_ENABLED:
        return {
            "enabled": False,
            "provider": settings.AI_PROVIDER,
            "status": "disabled_deterministic_fallback",
            "model": None,
        }
    if settings.AI_PROVIDER.lower() == "ollama":
        try:
            with httpx.Client(timeout=min(settings.AI_TIMEOUT_SECONDS, 3.0)) as client:
                resp = client.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags")
                if resp.status_code == 200:
                    return {
                        "enabled": True,
                        "provider": "ollama",
                        "status": "connected",
                        "model": settings.OLLAMA_MODEL,
                    }
        except Exception:
            pass
    return {
        "enabled": True,
        "provider": settings.AI_PROVIDER,
        "status": "unreachable_fallback_active",
        "model": settings.OLLAMA_MODEL,
    }


def generate_ai_explanation(
    *,
    system_prompt: str,
    user_prompt: str,
    fallback_text: str,
) -> AIResponse:
    settings = get_settings()
    if not settings.AI_ENABLED:
        return AIResponse(
            text=fallback_text,
            ai_mode="deterministic_fallback",
            model=None,
            provider="deterministic",
            available=False,
        )

    if settings.AI_PROVIDER.lower() == "ollama":
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
        payload = {
            "model": settings.OLLAMA_MODEL,
            "prompt": f"{system_prompt}\n\n{user_prompt}",
            "stream": False,
        }
        try:
            with httpx.Client(timeout=settings.AI_TIMEOUT_SECONDS) as client:
                resp = client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    txt = (data.get("response") or "").strip()
                    if txt:
                        return AIResponse(
                            text=txt,
                            ai_mode="ollama",
                            model=settings.OLLAMA_MODEL,
                            provider="ollama",
                            available=True,
                        )
        except Exception:
            pass

    return AIResponse(
        text=fallback_text,
        ai_mode="deterministic_fallback",
        model=None,
        provider="deterministic",
        available=False,
    )
