from fastapi import APIRouter, HTTPException, status

from src.app.schemas.voice import Task, TaskCreate, TaskReplace, TaskUpdate
from src.app.services import task_store

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[Task])
def get_tasks() -> list[dict]:
    return task_store.list_tasks()


@router.post("", response_model=Task, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate) -> dict:
    return task_store.create_task(payload.title, payload.done)


@router.put("/{task_id}", response_model=Task)
def replace_task(task_id: int, payload: TaskReplace) -> dict:
    task = task_store.replace_task(task_id, payload.title, payload.done)
    if task is None:
        raise_not_found(task_id)
    return task


@router.patch("/{task_id}", response_model=Task)
def update_task(task_id: int, payload: TaskUpdate) -> dict:
    task = task_store.update_task(task_id, payload.title, payload.done)
    if task is None:
        raise_not_found(task_id)
    return task


@router.delete("/{task_id}")
def delete_task(task_id: int) -> dict[str, str]:
    task = task_store.delete_task(task_id)
    if task is None:
        raise_not_found(task_id)
    return {"message": f"Tarea {task_id} eliminada: {task['title']}"}


def raise_not_found(task_id: int) -> None:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"No existe ninguna tarea con id {task_id}",
    )
