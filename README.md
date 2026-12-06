# 1С + Python + MCP — обработка заявок

Учебное портфолио на синтетических данных. Два демо используют общий HTTP-контракт с 1С.

| Демо | Сценарий |
| --- | --- |
| [Шлюз заявок](onec_demo/gateway.py) | Текст → сопоставление с каталогом → проверка черновика → запись заказа |
| [MCP-коннектор](onec_demo/mcp_server.py) | Чтение каталога и остатков, подготовка черновика, запись при включённом инструменте |

Быстрый запуск использует эмулятор API с 24 товарами, 5 клиентами и SQLite. Оба сценария также проверены на настоящей файловой базе 1С:Предприятия 8.3.27.1508, опубликованной локально через 32-разрядный IIS Express. Для повторения доступны [готовая конфигурация DemoTrade.cf](https://github.com/sergdev-workplace/1c-ai-gateway/releases/download/v1.0.0/DemoTrade.cf) и [инструкция для Конфигуратора](1c/README.md).

[Короткое видео обоих демо на учебной платформе 1С](https://github.com/sergdev-workplace/1c-ai-gateway/releases/tag/v1.0.0)

## Быстрый запуск

Нужны Python 3.12 и [uv](https://docs.astral.sh/uv/getting-started/installation/). Все команды выполняются из корня репозитория.

```sh
uv sync --locked
```

В первом терминале запустите эмулятор 1С, во втором — шлюз.

```sh
uv run --locked uvicorn onec_demo.emulator:app --host 127.0.0.1 --port 8001
uv run --locked uvicorn onec_demo.gateway:app --host 127.0.0.1 --port 8000
```

[Swagger UI](http://127.0.0.1:8000/docs) позволяет вручную показать обработку заявки и запись. Команда ниже запускает оба сценария, включая вызовы MCP через stdio.

```sh
uv run --locked python -m examples.smoke
```

Вариант с Docker Compose запускает эмулятор и шлюз одной командой.

```sh
docker compose up --build -d
```

Для контейнерной Ollama запустите `docker compose --profile llm up --build -d` с переменной
`EXTRACTOR=ollama`, затем загрузите модель командой
`docker compose exec ollama ollama pull qwen2.5:3b`.

### Демо 1. Заявка → черновик

1. В `POST /v1/preview` отправьте `{"customer_code":"DEMO-1","text":"2 кабель ВВГ 3х2.5; 4 автомат C16"}`.
2. Проверьте два артикула и количества. Неизвестные позиции возвращаются в `unresolved`. Если нужны уточнения, `draft` равен `null`.
3. Отправьте поле `draft` как тело `POST /v1/orders` и передайте новый UUID в заголовке `Idempotency-Key`. Сохранение вернёт статус `201` и номер черновика.
4. Повтор с тем же черновиком и ключом вернёт `200` и тот же номер. Изменение состава при том же ключе вернёт `409`.

### Демо 2. MCP

Для MCP-клиента укажите абсолютный путь к Python из `.venv` и команды ниже. Эмулятор должен оставаться запущенным. Формат конфигурации для клиента, поддерживающего `mcpServers`:

```json
{
  "mcpServers": {
    "onec-demo": {
      "command": "C:/path/to/1c-ai-gateway/.venv/Scripts/python.exe",
      "args": ["-m", "onec_demo.mcp_server"],
      "cwd": "C:/path/to/1c-ai-gateway",
      "env": {"ONEC_BASE_URL": "http://127.0.0.1:8001/v1"}
    }
  }
}
```

Если клиент не поддерживает `cwd`, запустите сервер через `uv --directory <абсолютный путь к репозиторию> run --locked python -m onec_demo.mcp_server`. На Linux и macOS интерпретатор находится в `.venv/bin/python`.

По умолчанию доступны `get_catalog`, `get_stock`, `preview_request` и шаблон `order_intake`. Переменная `MCP_ENABLE_DRAFTS=1` включает `create_draft`. При таком запуске используйте подтверждение инструментов в клиенте. Запись черновика не резервирует остаток и не проводит документ.

### Локальная LLM

Режим по умолчанию использует артикулы и словарь синонимов. При включённой Ollama в модель поступают оставшиеся строки заявки и каталог товаров. Позиции, которые сопоставили правила, сохраняются. Код клиента задаётся отдельным полем. Примеры рассчитаны на синтетический текст.

```powershell
ollama pull qwen2.5:3b
$env:EXTRACTOR = 'ollama'
$env:OLLAMA_MODEL = 'qwen2.5:3b'
uv run --locked uvicorn onec_demo.gateway:app --port 8000
```

При другом локальном адресе задайте `OLLAMA_URL`. Валидатор проверяет схему и наличие артикулов в каталоге. Количество и смысл сопоставления проверяет оператор. Интеграционный тест подставляет ответ Ollama, метрика ниже относится только к режиму правил. [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs)

## Схема

```mermaid
flowchart LR
    form["Заявка"] --> api["FastAPI"]
    host["MCP-клиент"] --> mcp["MCP-сервер · stdio"]
    api --> intake["Разбор по каталогу"]
    mcp --> intake
    intake -. "При включении" .-> ollama["Ollama · JSON Schema"]
    intake --> review["Черновик для проверки"]
    api --> contract["HTTP API /v1"]
    mcp --> contract
    contract --> emulator["Эмулятор · SQLite"]
    contract --> onec["1С · BSL-модуль"]
```

- [OpenAPI HTTP-сервиса](docs/openapi.json) и [архитектурные решения](docs/architecture.md).
- [Модуль 1С и настройка демонстрационной базы](1c/README.md).
- [Синтетические заявки и скрипт оценки](eval).

## Проверки

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m pytest -q
uv run --locked python -m eval.run --strict
```

На синтетическом наборе правила полностью сопоставили **30 из 30** заявок по ожидаемым позициям и числу строк, требующих уточнения. В наборе есть незнакомые, неполные и неоднозначные позиции. pytest проверяет HTTP, MCP через stdio, валидацию и параллельный повтор записи. GitHub Actions также прогоняет BSL Language Server.

## Объём демо

Показана интеграция через HTTP и подготовка непроведённого заказа. Остатки информационные. Портирование в УТ 11.5, обработка очереди регламентным заданием, pgvector, резервирование, YAxUnit и Vanessa Automation относятся к следующим этапам. Данные и конфигурацию для действующей учётной базы подставляйте только после отдельного тестирования.

Код распространяется под [PolyForm Noncommercial 1.0.0](LICENSE).
