# Copyright (c) 2026 Nikolai Zelensky
"""Russian public messages of the transcription engine displayed to clients."""

ERROR_MESSAGES: dict[str, str] = {
    "invalid_audio": "\u041d\u0435 удалось прочитать аудиофайл",
    "audio_too_long": "Аудио слишком длинное",
    "audio_too_long_with_limit": (
        "Аудио слишком длинное. Максимальная длительность: " + "{limit} \u0441."
    ),
    "model_not_ready": "Модель Whisper ещё не загружена",
    "transcription_timeout": "Превышено время обработки аудио",
}
