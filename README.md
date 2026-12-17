# 🎙️ Voice Command API — Habla con tu Lista de Tareas

Backend en **FastAPI** para una app de tareas controlada por voz. El usuario habla, el backend transcribe el audio con **Whisper (Groq)**, un **LLM (Groq)** decide qué endpoint llamar y la acción se ejecuta sobre una lista de tareas **en memoria**.

> "Añade comprar leche a mi lista" → `POST /tasks {"title": "Comprar leche"}` → la tarea aparece en pantalla.

---

## 🧭 Cómo funciona

```
🎤 Audio (frontend)
   │  POST /transcribe  (multipart/form-data)
   ▼
1. Whisper (Groq)       audio → "añade comprar leche a mi lista"
   ▼
2. LLM (Groq)           texto + tareas actuales → {"endpoint": "/tasks", "method": "POST", "params": {"title": "Comprar leche"}}
   ▼
3. Validación           ¿endpoint y método permitidos? ¿JSON con el formato exacto?
   ▼
4. Ejecución            se llama a la misma lógica que POST /tasks
   ▼
📋 Respuesta            { transcription, instruction, result }
```

**No hay reglas manuales** del tipo `if "añade" in text`: toda la decisión de routing la toma el LLM.

---

## 🔌 Endpoints

| Método | Ruta | Qué hace | Código OK |
|---|---|---|---|
| `GET` | `/tasks` | Lista todas las tareas | 200 |
| `POST` | `/tasks` | Crea una tarea (`title` obligatorio, `done` opcional, por defecto `false`) | 201 |
| `PUT` | `/tasks/{task_id}` | Reemplaza la tarea completa (`title` y `done` obligatorios) | 200 |
| `PATCH` | `/tasks/{task_id}` | Actualiza `title` y/o `done` | 200 |
| `DELETE` | `/tasks/{task_id}` | Elimina la tarea y devuelve un mensaje de confirmación | 200 |
| `POST` | `/instruction` | Recibe `{"transcription": "..."}` y devuelve **solo** el JSON de routing (no ejecuta nada) | 200 |
| `POST` | `/transcribe` | Recibe audio (o JSON con `transcription`), transcribe, enruta, ejecuta y devuelve todo | 200 |

Errores: `404` si la tarea no existe · `422` si faltan datos · `502` si Groq falla o el LLM no devuelve un JSON válido.

Documentación interactiva: **`/docs`** (Swagger).

---

## 🧠 Ingeniería de prompt

El system prompt (`src/app/services/instruction_router.py`) obliga al LLM a responder **solo** con:

```json
{ "endpoint": "/tasks", "method": "POST", "params": { "title": "Comprar leche" } }
```

Técnicas usadas para que la respuesta sea **consistente**:

1. **Lista cerrada de llamadas válidas**: las 5 operaciones posibles, con su formato exacto.
2. **Contexto de las tareas actuales**: el LLM recibe la lista de tareas con sus `id`, así puede resolver frases como *"ya compré la leche"* → `PATCH /tasks/1 {"done": true}`.
3. **Ejemplos (few-shot)**: una frase de ejemplo por operación, en español y en inglés.
4. **Regla por defecto**: si la petición no es clara, devuelve `GET /tasks` en lugar de inventar.
5. **`temperature=0`** y **modo JSON de Groq** (`response_format={"type": "json_object"}`).
6. **Validación en el backend**: aunque el LLM se equivoque, el backend rechaza endpoints o métodos no permitidos (`502`).

---

## 📁 Estructura

```
src/app/
├── main.py                    # App FastAPI + CORS + routers
├── core/config.py             # Variables de entorno (.env)
├── schemas/voice.py           # Contratos Pydantic (Task, InstructionPayload...)
├── api/routes/
│   ├── tasks.py               # CRUD /tasks
│   ├── instruction.py         # POST /instruction
│   └── transcribe.py          # POST /transcribe (flujo completo)
└── services/
    ├── task_store.py          # Lista `tasks` en memoria + IDs incrementales
    ├── instruction_router.py  # System prompt + llamada a Groq + validación
    ├── speech_to_text.py      # Audio → texto con Whisper
    └── executor.py            # Ejecuta el JSON de routing sobre las tareas
tests/test_api.py              # Tests con Groq simulado
frontend/                      # Interfaz de voz (ya incluida, no modificada)
```

---

## 🚀 Cómo ejecutarlo

### 1. Variables de entorno

```bash
cp .env.example .env                    # y pon tu GROQ_API_KEY
cp frontend/.env.example frontend/.env
```

> ⚠️ `.env` está en `.gitignore`. **Nunca** subas tu API key al repositorio.

### 2. Backend

```bash
uv sync
uv run uvicorn src.main:app --reload
```

API en `http://127.0.0.1:8000` · Swagger en `http://127.0.0.1:8000/docs`

### 3. Frontend (otra terminal)

```bash
cd frontend
npm install
npm run dev
```

App en `http://localhost:5173`

### 4. Tests

```bash
uv add --dev pytest
uv run pytest -v
```

Los tests simulan las respuestas de Groq: no necesitan internet ni gastan créditos.

---

## 🗣️ Frases de prueba

| Dices | Instrucción generada |
|---|---|
| "Añade comprar leche a mi lista" | `POST /tasks` `{"title": "Comprar leche"}` |
| "¿Qué tengo pendiente?" | `GET /tasks` |
| "Ya compré la leche" | `PATCH /tasks/1` `{"done": true}` |
| "Cambia comprar leche por comprar pan" | `PATCH /tasks/1` `{"title": "Comprar pan"}` |
| "Borra la tarea de la leche" | `DELETE /tasks/1` |

> Las tareas viven en memoria: se borran al reiniciar el servidor (comportamiento esperado).
