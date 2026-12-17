"""Convierte una frase del usuario en un JSON de routing usando Groq.

Toda la decisión de "qué endpoint llamar" la toma el LLM.
Aquí NO hay reglas tipo `if "añade" in text`: solo
1) el system prompt, 2) la llamada a Groq y 3) la validación del JSON.
"""

import json
import re

from fastapi import HTTPException, status
from groq import Groq
from pydantic import ValidationError

from src.app.core.config import get_settings
from src.app.schemas.voice import InstructionPayload
from src.app.services import task_store

SYSTEM_PROMPT = """You are the routing engine of a voice-controlled to-do list API.
You receive what the user said (already transcribed to text, usually in Spanish or English)
and the CURRENT list of tasks. You must decide which API call fulfils the request.

Respond ONLY with ONE JSON object with EXACTLY these three keys:
{"endpoint": "...", "method": "...", "params": {...}}
No explanations, no markdown, no extra keys, no text before or after the JSON.

Available API calls (these are the ONLY valid options):
1. List all tasks      -> {"endpoint": "/tasks", "method": "GET", "params": {}}
2. Create a task       -> {"endpoint": "/tasks", "method": "POST", "params": {"title": "<title>"}}
   (add "done": true only if the user says the new task is already done)
3. Replace a task      -> {"endpoint": "/tasks/<id>", "method": "PUT", "params": {"title": "<new title>", "done": <true|false>}}
   (use when the user wants to completely rewrite a task; PUT always needs BOTH title and done)
4. Partially update    -> {"endpoint": "/tasks/<id>", "method": "PATCH", "params": {...}}
   - mark as done:      {"done": true}
   - mark as not done:  {"done": false}
   - rename:            {"title": "<new title>"}
5. Delete a task       -> {"endpoint": "/tasks/<id>", "method": "DELETE", "params": {}}

Rules:
- <id> must be the integer id of an EXISTING task taken from the current task list.
  Identify the task by its title (or by its position if the user says "the first one", "la segunda"...).
- If no existing task matches what the user refers to, return the "List all tasks" call.
- If the request is unclear or not about tasks, return the "List all tasks" call.
- Titles: short, clean, in the same language the user spoke, first letter capitalized,
  without filler words like "añade", "add", "a mi lista", "to my list".
- method must be one of: GET, POST, PUT, PATCH, DELETE (uppercase).

Examples (current tasks: [{"id": 1, "title": "Comprar leche", "done": false}, {"id": 2, "title": "Llamar al fontanero", "done": false}]):
User: "añade comprar pan a mi lista"
{"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar pan"}}
User: "qué tengo pendiente"
{"endpoint": "/tasks", "method": "GET", "params": {}}
User: "ya compré la leche"
{"endpoint": "/tasks/1", "method": "PATCH", "params": {"done": true}}
User: "cambia llamar al fontanero por llamar al electricista"
{"endpoint": "/tasks/2", "method": "PATCH", "params": {"title": "Llamar al electricista"}}
User: "borra la tarea del fontanero"
{"endpoint": "/tasks/2", "method": "DELETE", "params": {}}
User: "replace task 1 with walk the dog, not done"
{"endpoint": "/tasks/1", "method": "PUT", "params": {"title": "Walk the dog", "done": false}}
"""

# Formatos válidos de endpoint: "/tasks" o "/tasks/<número>"
ENDPOINT_PATTERN = re.compile(r"^/tasks(?:/(\d+))?$")
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def build_user_message(transcription: str) -> str:
    current_tasks = json.dumps(task_store.list_tasks(), ensure_ascii=False)
    return f"Current tasks: {current_tasks}\nUser said: {transcription}"


def ask_llm(transcription: str) -> str:
    """Llama a Groq y devuelve el texto crudo de la respuesta (debería ser JSON)."""
    settings = get_settings()
    client = Groq(api_key=settings.groq_api_key, timeout=settings.request_timeout_seconds)
    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(transcription)},
        ],
        temperature=0,  # misma frase -> misma respuesta
        response_format={"type": "json_object"},  # modo JSON de Groq
    )
    return completion.choices[0].message.content or ""


def route_instruction(transcription: str) -> InstructionPayload:
    """Frase del usuario -> JSON de routing validado. NO ejecuta nada."""
    try:
        raw = ask_llm(transcription)
    except Exception as exc:  # error de red, API key inválida, etc.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error al llamar a Groq: {exc}",
        ) from exc

    return parse_and_validate(raw)


def parse_and_validate(raw: str) -> InstructionPayload:
    """Comprueba que lo que devolvió el LLM tiene el formato exacto que esperamos."""
    try:
        instruction = InstructionPayload.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise invalid_llm_response(raw) from exc

    instruction.method = instruction.method.upper()
    match = ENDPOINT_PATTERN.match(instruction.endpoint)

    if match is None or instruction.method not in ALLOWED_METHODS:
        raise invalid_llm_response(raw)

    has_id = match.group(1) is not None
    # GET y POST van a /tasks; PUT, PATCH y DELETE necesitan /tasks/<id>
    if instruction.method in {"GET", "POST"} and has_id:
        raise invalid_llm_response(raw)
    if instruction.method in {"PUT", "PATCH", "DELETE"} and not has_id:
        raise invalid_llm_response(raw)

    return instruction


def invalid_llm_response(raw: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"El LLM no devolvió un JSON de routing válido: {raw}",
    )
