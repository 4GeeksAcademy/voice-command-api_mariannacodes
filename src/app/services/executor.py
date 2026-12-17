"""Ejecuta una instrucción de routing ({endpoint, method, params}) sobre las tareas.

Reutiliza las mismas funciones de los endpoints de /tasks, así las
validaciones (título obligatorio, 404 si no existe...) son idénticas.
"""

from typing import Any

from fastapi import HTTPException, status
from pydantic import ValidationError

from src.app.api.routes import tasks as task_routes
from src.app.schemas.voice import InstructionPayload, TaskCreate, TaskReplace, TaskUpdate


def execute_instruction(instruction: InstructionPayload) -> Any:
    method = instruction.method
    params = instruction.params

    try:
        if method == "GET":
            return task_routes.get_tasks()

        if method == "POST":
            return task_routes.create_task(TaskCreate(**params))

        task_id = int(instruction.endpoint.rsplit("/", 1)[1])

        if method == "PUT":
            return task_routes.replace_task(task_id, TaskReplace(**params))
        if method == "PATCH":
            return task_routes.update_task(task_id, TaskUpdate(**params))
        if method == "DELETE":
            return task_routes.delete_task(task_id)

    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Parámetros no válidos para {method} {instruction.endpoint}: {params}",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Método no soportado: {method}",
    )
