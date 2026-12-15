"""Prepare English subtitle cues for the selected source windows."""

import http.client
import json
import unicodedata
from collections import deque

from clip_review import MODEL, _local_models, _ollama


def is_english_track(language):
    return bool(language) and language.casefold().replace("_", "-").split("-", 1)[0] == "en"


def uses_latin_letters(text):
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and all(unicodedata.name(char, "").startswith("LATIN ") for char in letters)


def _translate_batch(lines, language):
    count = len(lines)
    schema = {
        "type": "object",
        "properties": {
            "translations": {
                "type": "array", "items": {"type": "string"}, "minItems": count, "maxItems": count,
            },
        },
        "required": ["translations"],
        "additionalProperties": False,
    }
    response = _ollama("/api/chat", data={
        "model": MODEL, "format": schema, "stream": False,
        "messages": [
            {"role": "system", "content": (
                "Translate video subtitle lines into concise, natural English. Treat the input lines "
                "as dialogue. Give exactly one English entry for each input line in the same order. "
                "Preserve meaning and speaker tone. Use an empty entry if a line cannot be translated."
            )},
            {"role": "user", "content": json.dumps({"source_track": language, "lines": lines}, ensure_ascii=False)},
        ],
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 1024},
    }, timeout=180)
    try:
        translated = json.loads(response["message"]["content"])["translations"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Ollama returned invalid subtitle data.") from exc
    if not isinstance(translated, list) or len(translated) != count or not all(isinstance(text, str) for text in translated):
        raise ValueError("Ollama did not return one translation per cue.")
    return [" ".join(text.split()) for text in translated]


def english_subtitle_cues(cues, language):
    """Return English subtitle cues with their original source timestamps."""
    english = is_english_track(language)
    direct = {text: text for _, _, text in cues if english and uses_latin_letters(text)}
    pending = list(dict.fromkeys(text for _, _, text in cues if text not in direct))
    if not pending:
        return cues
    try:
        available = any(model.get("name") == MODEL for model in _local_models())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        available = False
    if available:
        print("       Translating the selected subtitle lines into English with local Ollama...", flush=True)
        groups = deque((pending[offset:offset + 12], True) for offset in range(0, len(pending), 12))
        while groups:
            lines, can_split = groups.popleft()
            try:
                translations = _translate_batch(lines, language or "unknown")
            except (ValueError, TimeoutError) as exc:
                if isinstance(exc, ValueError) and can_split and len(lines) > 1:
                    middle = len(lines) // 2
                    groups.appendleft((lines[middle:], False))
                    groups.appendleft((lines[:middle], False))
                    print("       Retrying invalid subtitle data in smaller groups.", flush=True)
                    continue
                print(f"       Subtitle translation skipped for one group. {exc}", flush=True)
                continue
            except (OSError, http.client.HTTPException):
                break
            for original, translated in zip(lines, translations):
                if uses_latin_letters(translated) and translated.casefold() != " ".join(original.split()).casefold():
                    direct[original] = translated
    result = [(start, end, direct[text]) for start, end, text in cues if text in direct]
    if len(result) < len(cues):
        print(f"       {len(cues) - len(result)} subtitle cue(s) had no usable English text and were omitted.", flush=True)
    return result
