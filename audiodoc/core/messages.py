# Copyright (c) 2026 Nikolai Zelensky
"""Russian public messages shared by both engines and displayed to clients."""

ERROR_MESSAGES: dict[str, str] = {
    "internal_error": "Внутренняя ошибка сервиса",
    "server_busy": "Сервис занят. Повторите запрос позже",
    "engine_disabled": "Эта функция отключена на сервере",
    "payload_too_large": "Файл слишком большой",
    "upload_too_large": "Файл слишком большой. Максимальный размер: {limit}.",
    "invalid_request": "Некорректный запрос",
}

SIZE_UNITS: dict[str, str] = {
    "mebibytes": "{size} МБ",
    "kibibytes": "{size} КБ",
    "bytes": "{size} байт",
}
