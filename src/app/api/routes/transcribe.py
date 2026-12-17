from fastapi import APIRouter, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile  # el tipo que devuelve request.form()

from src.app.schemas.voice import TranscribeFlowResponse
from src.app.services.executor import execute_instruction
from src.app.services.instruction_router import route_instruction
from src.app.services.speech_to_text import transcribe_audio
from src.app.utils.language import normalize_transcription_language

router = APIRouter(tags=["transcribe"])


@router.get("/")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/transcribe", response_model=TranscribeFlowResponse)
async def transcribe_and_run_flow(request: Request) -> TranscribeFlowResponse:
    # Paso 1: obtener el texto.
    # El frontend puede mandar audio (multipart/form-data) o texto escrito (JSON).
    content_type = request.headers.get("content-type", "")

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        audio = form.get("file")
        if not isinstance(audio, UploadFile):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Falta el archivo de audio en el campo 'file'.",
            )
        language = normalize_transcription_language(form.get("language"))
        audio_bytes = await audio.read()
        transcription = await run_in_threadpool(
            transcribe_audio, audio.filename or "audio.webm", audio_bytes, language
        )

    elif content_type.startswith("application/json"):
        body = await request.json()
        transcription = str(body.get("transcription", "")).strip() if isinstance(body, dict) else ""
        if not transcription:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Falta el campo 'transcription'.",
            )

    else:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Envía audio (multipart/form-data) o JSON con 'transcription'.",
        )

    # Paso 2: misma lógica que POST /instruction (el LLM decide la ruta).
    # (run_in_threadpool: la llamada a Groq es lenta y así no bloquea el servidor)
    instruction = await run_in_threadpool(route_instruction, transcription)

    # Paso 3: ejecutar la acción sobre la lista en memoria.
    result = execute_instruction(instruction)

    # Paso 4: devolver todo al frontend.
    return TranscribeFlowResponse(
        transcription=transcription,
        instruction=instruction,
        result=result,
    )
