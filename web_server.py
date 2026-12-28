"""Локальный сервер + веб-интерфейс в стиле ChatGPT для моделей GGUF (DeepSeek, Gemma, Qwen).

Запуск на Windows:
    python web_server.py

Открыть в браузере:
    http://127.0.0.1:8080

Также работает как OpenAI-совместимый API для nAI:
    /slot 1 http://127.0.0.1:8080/v1
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

MODELS: dict[str, str] = {
    "deepseek": os.getenv("DEEPSEEK_PATH", r"F:\DeepSeek\DeepSeek.gguf"),
    "gemma": os.getenv("GEMMA_PATH", r"F:\Gemma\Gemma.gguf"),
    "qwen": os.getenv("QWEN_PATH", r"F:\Qwen\Qwen.gguf"),
}

N_CTX = int(os.getenv("N_CTX", "4096"))
N_GPU_LAYERS = int(os.getenv("N_GPU_LAYERS", "0"))
N_THREADS = int(os.getenv("N_THREADS", str(os.cpu_count() or 4)))

app = FastAPI(title="nAI Local ChatGPT Server")

_loaded_name: str | None = None
_llm: Any = None


def _get_llm(model_name: str):
    global _loaded_name, _llm
    key = model_name.lower()
    if key not in MODELS:
        # fallback to first existing model
        key = next((k for k, p in MODELS.items() if Path(p).exists()), "deepseek")
    path = MODELS[key]
    if not Path(path).exists():
        raise HTTPException(status_code=404, detail=f"Файл модели не найден: {path}")

    if _loaded_name == key and _llm is not None:
        return key, _llm

    from llama_cpp import Llama  # type: ignore

    _llm = None
    _llm = Llama(
        model_path=path,
        n_ctx=N_CTX,
        n_threads=N_THREADS,
        n_gpu_layers=N_GPU_LAYERS,
        verbose=False,
    )
    _loaded_name = key
    return key, _llm


class ChatRequest(BaseModel):
    model: str = "deepseek"
    messages: list[dict[str, Any]]
    temperature: float = 0.7
    max_tokens: int = 1024


@app.get("/v1/models")
@app.get("/api/models")
def list_models():
    items = []
    for name, path in MODELS.items():
        items.append(
            {
                "id": name,
                "object": "model",
                "path": path,
                "exists": Path(path).exists(),
                "loaded": _loaded_name == name,
            }
        )
    return {"object": "list", "data": items}


@app.post("/v1/chat/completions")
@app.post("/api/chat")
def chat_completions(req: ChatRequest):
    used_model, llm = _get_llm(req.model)
    result = llm.create_chat_completion(
        messages=req.messages,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
    )
    result["model"] = used_model
    result.setdefault("created", int(time.time()))
    return result


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>nAI Chat</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0f172a;
    color: #e2e8f0;
    height: 100vh;
    display: flex;
    flex-direction: column;
  }
  header {
    background: #111827;
    border-bottom: 1px solid #1f2937;
    padding: 12px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  header h1 { font-size: 18px; color: #38bdf8; }
  .controls { display: flex; align-items: center; gap: 10px; }
  select, button {
    background: #1e293b;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 14px;
    cursor: pointer;
  }
  button.primary { background: #0284c7; border-color: #0284c7; font-weight: 600; }
  button.primary:hover { background: #0369a1; }
  #chat {
    flex: 1;
    overflow-y: auto;
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-width: 900px;
    width: 100%;
    margin: 0 auto;
  }
  .msg {
    padding: 12px 16px;
    border-radius: 12px;
    line-height: 1.5;
    white-space: pre-wrap;
    max-width: 82%;
  }
  .msg.user { background: #0284c7; color: #fff; align-self: flex-end; }
  .msg.assistant { background: #1e293b; color: #e2e8f0; align-self: flex-start; border: 1px solid #334155; }
  .msg.meta { font-size: 12px; color: #94a3b8; align-self: center; background: transparent; padding: 2px; }
  footer {
    background: #111827;
    border-top: 1px solid #1f2937;
    padding: 12px 20px;
  }
  .input-row {
    max-width: 900px;
    margin: 0 auto;
    display: flex;
    gap: 10px;
  }
  textarea {
    flex: 1;
    background: #1e293b;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 10px 14px;
    font-size: 15px;
    resize: none;
    height: 48px;
    font-family: inherit;
  }
  textarea:focus { outline: none; border-color: #38bdf8; }
</style>
</head>
<body>
  <header>
    <h1>nAI Chat (локальный)</h1>
    <div class="controls">
      <select id="model">
        <option value="deepseek">DeepSeek</option>
        <option value="gemma">Gemma</option>
        <option value="qwen">Qwen</option>
      </select>
      <button onclick="clearChat()">Новый чат</button>
    </div>
  </header>
  <div id="chat">
    <div class="msg meta">Выберите модель сверху (DeepSeek, Gemma или Qwen) и напишите сообщение.</div>
  </div>
  <footer>
    <div class="input-row">
      <textarea id="input" placeholder="Напишите сообщение... (Enter — отправить, Shift+Enter — новая строка)"></textarea>
      <button class="primary" id="sendBtn" onclick="send()">Отправить</button>
    </div>
  </footer>
<script>
  const chat = document.getElementById('chat');
  const input = document.getElementById('input');
  const modelSel = document.getElementById('model');
  const sendBtn = document.getElementById('sendBtn');
  let history = [{ role: 'system', content: 'Ты полезный ИИ-помощник. Отвечай на языке пользователя.' }];

  function addMsg(role, text) {
    const div = document.createElement('div');
    div.className = 'msg ' + role;
    div.textContent = text;
    chat.appendChild(div);
    chat.scrollTop = chat.scrollHeight;
    return div;
  }

  function clearChat() {
    history = [{ role: 'system', content: 'Ты полезный ИИ-помощник. Отвечай на языке пользователя.' }];
    chat.innerHTML = '<div class="msg meta">Чат очищен.</div>';
  }

  async function send() {
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    addMsg('user', text);
    history.push({ role: 'user', content: text });
    const thinking = addMsg('assistant', 'Думаю...');
    sendBtn.disabled = true;
    try {
      const resp = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: modelSel.value, messages: history })
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || resp.statusText);
      const reply = data.choices?.[0]?.message?.content || '(пустой ответ)';
      thinking.textContent = reply;
      history.push({ role: 'assistant', content: reply });
    } catch (err) {
      thinking.textContent = 'Ошибка: ' + err.message;
    } finally {
      sendBtn.disabled = false;
      input.focus();
    }
  }

  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  });
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE


if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8080"))
    print(f"nAI Web UI: http://127.0.0.1:{port}")
    uvicorn.run(app, host=host, port=port)
