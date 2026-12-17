"""Audio -> texto con el modelo Whisper de Groq."""

from fastapi import HTTPException, status
from groq import Groq

from src.app.core.config import get_settings


def transcribe_audio(filename: str, audio_bytes: bytes, language: str | None) -> str:
    settings = get_settings()
    client = Groq(api_key=settings.groq_api_key, timeout=settings.request_timeout_seconds)

    options = {}
    if language:  # si no viene idioma, Whisper lo detecta solo
        options["language"] = language

    try:
        result = client.audio.transcriptions.create(
            model=settings.groq_transcription_model,
            file=(filename, audio_bytes),
            **options,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error al transcribir el audio con Groq: {exc}",
        ) from exc

    text = (result.text or "").strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No se entendió nada en el audio. Prueba a hablar más cerca del micrófono.",
        )
    return text
