# audiodoc

Самостоятельный HTTP-сервис: распознавание аудио через Whisper и извлечение текста из документов.

FastAPI-сервис с версионированным HTTP-контрактом. Он предоставляет `/transcribe` для аудио и `/process-document` для извлечения текста из документов любому клиенту, который следует [HTTP API](docs/api.md).

Эта документация описывает ветку `main`, в которой могут быть изменения из раздела `[Unreleased]` файла [CHANGELOG.md](CHANGELOG.md), ещё не вошедшие ни в один релиз. Установщик ставит последний релиз, поэтому читайте документацию его тега, например `https://github.com/WhlteAdmln/audiodoc/tree/v0.4.0`.

## Возможности

- Распознавание речи с помощью `faster-whisper`.
- Извлечение текста в формате Markdown из PDF (включая OCR), DOCX, XLSX, PPTX, ODT, ODS, ODP, EPUB, FB2, DJVU (включая OCR), TXT, Markdown, HTML, XML, CSV и RTF.
- Отдельные Bearer-ключи для Whisper и Document Engine.
- Ограничения размера загрузок, времени обработки, извлечённого текста и очередей задач.
- Диагностика зависимостей через `/ready`, корреляция логов через `X-Request-ID`, фильтрация секретов.

Старые форматы Office (`.doc`, `.xls`, `.ppt`) и отдельные изображения не поддерживаются. Обработка изображений, анимаций и видео в этот сервис не входит.

## Требования

Требуется Python 3.11.5 или новее. Для Debian/Ubuntu установите системные инструменты OCR и DJVU:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng djvulibre-bin
```

## Установка

### 1. Установщик релиза

Установщик проверяет контрольные суммы релиза и по умолчанию устанавливает audiodoc в `~/audiodoc/.venv`. Требуются Linux с glibc, Python 3.11.5+, `venv`, `curl` и `sha256sum` (Alpine не поддерживается). Перед запуском скачайте установщик и проверьте его содержимое:

```bash
curl -fsSLo install.sh https://raw.githubusercontent.com/WhlteAdmln/audiodoc/main/install.sh
less install.sh
sh install.sh --no-model --systemd
```

Параметры `--model`, `--device`, `--compute-type`, `--host` и `--port` настраивают установку; `--no-model` пропускает скачивание модели. `--systemd` создаёт пользовательский юнит, но не включает и не запускает его. `--os-packages` выполняет команду системного пакетного менеджера (apt, dnf или pacman), которую печатает `audiodoc doctor`, если не хватает системной зависимости. `--upgrade` заменяет виртуальное окружение существующей установки последним релизом и сохраняет `.env`, `models/`, `tmp/` и юнит systemd; этот параметр нельзя сочетать с параметрами настройки. Для другого каталога задайте `AUDIODOC_HOME`. `AUDIODOC_RELEASE_URL` и `AUDIODOC_RELEASE_TAG` указывают установщику зеркало релизов, `AUDIODOC_GITHUB_REPOSITORY` выбирает другой репозиторий GitHub, а `GITHUB_TOKEN` авторизует запрос к GitHub API за последним релизом. Инструкции по обновлению приведены в [руководстве по эксплуатации](docs/operations.md#9-upgrade).

### 2. Установка wheel релиза

Скачайте wheel и `constraints.txt` из одного GitHub Release. `constraints.txt` фиксирует каждую зависимость вместе с её хешами SHA-256, поэтому в виртуальном окружении сначала установите зависимости с проверкой хешей, а затем wheel без зависимостей:

```bash
python -m pip install --require-hashes -r constraints.txt
python -m pip install --no-deps ./audiodoc-*.whl
python -m pip check
audiodoc init
audiodoc doctor
```

`audiodoc init` создаёт `$AUDIODOC_HOME/.env` с правами `600` и двумя новыми случайными ключами. `--model` (по умолчанию `small`), `--device` (`cpu` или `cuda`), `--compute-type` (по умолчанию `int8` на CPU и `float16` на CUDA), `--host` (по умолчанию `127.0.0.1`) и `--port` (по умолчанию `8000`) задают записываемые значения; существующий `.env` команда заменяет только с `--force`, и тогда ключи тоже заменяются. `audiodoc doctor` проверяет установку; с `--offline` он также требует, чтобы настроенная модель была доступна локально, как при `WHISPER_OFFLINE=true`.

### 3. Установка из исходников

```bash
git clone https://github.com/WhlteAdmln/audiodoc.git
cd audiodoc
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --constraint requirements-lock.txt .
cp .env.example .env
chmod 600 .env
```

## Настройка

Задайте разные случайные значения длиной не меньше 16 символов для `AUDIODOC_AUDIO_KEY` и `AUDIODOC_DOCUMENT_KEY` только из ASCII-символов (с более коротким или не-ASCII ключом сервис не запустится); вне локальной разработки оставляйте `ALLOW_UNAUTHENTICATED=false`. Ключ можно создать командой `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Все настройки, значения по умолчанию, примеры и команду `audiodoc pair` см. в [руководстве по конфигурации](docs/configuration.md). Значения, нужные клиенту, описаны в [руководстве подключения клиента](docs/connecting-a-client.ru.md).

## Запуск и проверка

Для локального запуска из исходников:

```bash
audiodoc run --host 127.0.0.1 --port 8000
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/ready
```

`/health` и `/ready` не требуют ключа. `/ready` показывает установленные языки OCR и системные инструменты, поэтому держите его в приватной сети, как и остальной API. Привязывайте сервис к приватному/VPN-адресу или loopback за TLS reverse proxy; не открывайте его в недоверенной сети. Для автономного запуска заранее подготовьте локальную модель и задайте `WHISPER_MODEL_PATH` и `WHISPER_OFFLINE=true`; см. [руководство по эксплуатации](docs/operations.md).

## Тесты

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q -m "not integration and not e2e"
python -m pytest -q -m integration
```

Первая команда запускает contract- и unit-тесты, как `make test`; просто `python -m pytest -q` запускает ещё и интеграционные и сквозные тесты. Интеграционные тесты требуют Tesseract с языками `rus` и `eng`, а также DjVuLibre; они проверяют OCR и извлечение DjVu и не используют Whisper. Сквозной тест (`make test-e2e`) распознаёт речь, синтезированную eSpeak NG, настоящей моделью Whisper `tiny`, которую `make test-e2e` предварительно скачивает в закреплённой ревизии.

## Документация

- [Архитектура (EN)](docs/architecture.md) · [Архитектура (RU)](docs/architecture.ru.md)
- [HTTP API](docs/api.md) · [Настройка](docs/configuration.md)
- [Подключение клиента](docs/connecting-a-client.ru.md)
- [Эксплуатация и production-развёртывание](docs/operations.md)
- [Движок транскрипции](docs/transcription-engine.md) · [Движок документов](docs/document-engine.md)
- [Добавление формата](docs/adding-a-format.md) · [Чек-лист безопасности](docs/security-checklist.md)
