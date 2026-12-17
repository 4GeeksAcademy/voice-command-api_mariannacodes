from fastapi import APIRouter

from src.app.schemas.voice import InstructionPayload, InstructionRequest
from src.app.services.instruction_router import route_instruction as route_with_llm

router = APIRouter(tags=["instruction"])


@router.post("/instruction", response_model=InstructionPayload)
def route_instruction(payload: InstructionRequest) -> InstructionPayload:
    # Solo devuelve el JSON de routing. NO ejecuta la acción.
    return route_with_llm(payload.transcription)
