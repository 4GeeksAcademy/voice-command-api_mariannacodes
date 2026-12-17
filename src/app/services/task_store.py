"""Almacén de tareas en memoria.

Las tareas viven en una lista de Python a nivel de módulo.
Se borran cada vez que se reinicia el servidor (comportamiento esperado).
"""

# Lista a nivel de módulo: nuestro "almacén de datos".
# Cada tarea es un diccionario: {"id": int, "title": str, "done": bool}
tasks: list[dict] = []

# Contador para dar IDs únicos e incrementales.
# Nunca se reutiliza un ID, aunque se borre una tarea.
_next_id = 1


def list_tasks() -> list[dict]:
    return tasks


def create_task(title: str, done: bool = False) -> dict:
    global _next_id
    new_task = {"id": _next_id, "title": title, "done": done}
    tasks.append(new_task)
    _next_id += 1
    return new_task


def find_task(task_id: int) -> dict | None:
    for task in tasks:
        if task["id"] == task_id:
            return task
    return None


def replace_task(task_id: int, title: str, done: bool) -> dict | None:
    task = find_task(task_id)
    if task is None:
        return None
    task["title"] = title
    task["done"] = done
    return task


def update_task(task_id: int, title: str | None = None, done: bool | None = None) -> dict | None:
    task = find_task(task_id)
    if task is None:
        return None
    if title is not None:
        task["title"] = title
    if done is not None:
        task["done"] = done
    return task


def delete_task(task_id: int) -> dict | None:
    task = find_task(task_id)
    if task is None:
        return None
    tasks.remove(task)
    return task


def reset() -> None:
    """Vacía el almacén (lo usan los tests)."""
    global _next_id
    tasks.clear()
    _next_id = 1
