"""Tests de la Voice Command API.

Groq se simula (mock): los tests no gastan créditos ni necesitan internet.
Ejecutar con:  uv run pytest -v
"""

import json
import os

os.environ.setdefault("GROQ_API_KEY", "test-key")  # clave falsa solo para los tests

import pytest
from fastapi.testclient import TestClient

from src.app.main import app
from src.app.services import instruction_router, task_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def empty_store():
    task_store.reset()
    yield
    task_store.reset()


def fake_llm(response: dict | str):
    """Sustituye la llamada real a Groq por una respuesta fija."""
    raw = response if isinstance(response, str) else json.dumps(response)
    return lambda transcription: raw


# ---------- CRUD /tasks ----------

def test_get_tasks_empty():
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_create_task_defaults_done_false():
    response = client.post("/tasks", json={"title": "Comprar leche"})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "title": "Comprar leche", "done": False}


def test_create_task_requires_title():
    assert client.post("/tasks", json={}).status_code == 422
    assert client.post("/tasks", json={"title": ""}).status_code == 422


def test_ids_are_unique_even_after_delete():
    client.post("/tasks", json={"title": "A"})
    client.post("/tasks", json={"title": "B"})
    client.delete("/tasks/2")
    new = client.post("/tasks", json={"title": "C"}).json()
    assert new["id"] == 3


def test_put_replaces_whole_task():
    client.post("/tasks", json={"title": "Vieja"})
    response = client.put("/tasks/1", json={"title": "Nueva", "done": True})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "title": "Nueva", "done": True}


def test_put_requires_title_and_done():
    client.post("/tasks", json={"title": "Vieja"})
    assert client.put("/tasks/1", json={"title": "Solo título"}).status_code == 422


def test_patch_marks_done_and_keeps_title():
    client.post("/tasks", json={"title": "Comprar leche"})
    response = client.patch("/tasks/1", json={"done": True})
    assert response.json() == {"id": 1, "title": "Comprar leche", "done": True}


def test_delete_returns_confirmation():
    client.post("/tasks", json={"title": "Comprar leche"})
    response = client.delete("/tasks/1")
    assert response.status_code == 200
    assert "message" in response.json()
    assert client.get("/tasks").json() == []


@pytest.mark.parametrize(
    "method, kwargs",
    [
        ("put", {"json": {"title": "x", "done": False}}),
        ("patch", {"json": {"done": True}}),
        ("delete", {}),
    ],
)
def test_missing_task_returns_404(method, kwargs):
    response = getattr(client, method)("/tasks/99", **kwargs)
    assert response.status_code == 404


# ---------- POST /instruction ----------

def test_instruction_returns_routing_json_without_executing(monkeypatch):
    routing = {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}}
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm(routing))

    response = client.post("/instruction", json={"transcription": "añade comprar leche a mi lista"})

    assert response.status_code == 200
    assert response.json() == routing
    assert client.get("/tasks").json() == []  # NO se creó la tarea


def test_instruction_rejects_free_text_from_llm(monkeypatch):
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm("Claro, voy a añadir la tarea"))
    response = client.post("/instruction", json={"transcription": "añade pan"})
    assert response.status_code == 502


@pytest.mark.parametrize(
    "bad",
    [
        {"endpoint": "/users", "method": "GET", "params": {}},
        {"endpoint": "/tasks", "method": "FETCH", "params": {}},
        {"endpoint": "/tasks", "method": "DELETE", "params": {}},
        {"endpoint": "/tasks/1", "method": "POST", "params": {"title": "x"}},
    ],
)
def test_instruction_rejects_invalid_routes(monkeypatch, bad):
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm(bad))
    response = client.post("/instruction", json={"transcription": "algo"})
    assert response.status_code == 502


def test_llm_receives_current_tasks_as_context():
    task_store.create_task("Comprar leche")
    message = instruction_router.build_user_message("ya compré la leche")
    assert '"Comprar leche"' in message
    assert "ya compré la leche" in message


# ---------- POST /transcribe ----------

def test_transcribe_with_audio_runs_full_flow(monkeypatch):
    from src.app.api.routes import transcribe as transcribe_route

    # Simulamos Whisper: el "audio" se convierte siempre en esta frase

    monkeypatch.setattr(
        transcribe_route, "transcribe_audio", lambda name, data, lang: "añade comprar leche a mi lista"
    )
    routing = {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}}
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm(routing))

    response = client.post(
        "/transcribe",
        files={"file": ("audio.webm", b"fake-audio", "audio/webm")},
        data={"language": "es"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "transcription": "añade comprar leche a mi lista",
        "instruction": routing,
        "result": {"id": 1, "title": "Comprar leche", "done": False},
    }


def test_transcribe_with_text_marks_task_done(monkeypatch):
    task_store.create_task("Comprar leche")
    routing = {"endpoint": "/tasks/1", "method": "PATCH", "params": {"done": True}}
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm(routing))

    response = client.post("/transcribe", json={"transcription": "ya compré la leche"})

    assert response.status_code == 200
    assert response.json()["result"] == {"id": 1, "title": "Comprar leche", "done": True}


def test_transcribe_delete_flow(monkeypatch):
    task_store.create_task("Comprar leche")
    routing = {"endpoint": "/tasks/1", "method": "DELETE", "params": {}}
    monkeypatch.setattr(instruction_router, "ask_llm", fake_llm(routing))

    response = client.post("/transcribe", json={"transcription": "borra comprar leche"})

    assert response.status_code == 200
    assert task_store.list_tasks() == []
