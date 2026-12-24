"""Decode CLI result output and salvage truncated candidate files."""

import json
import re

_DIAG = "PowerShell version detection failed for "
_FENCE = re.compile(r"```(?:json|plain)?[ \t]*\r?\n(.*?)\r?\n?```", re.I | re.S)

def _nodup(pairs):
    out = {}
    for key, value in pairs:
        if key in out: raise ValueError("duplicate JSON key")
        out[key] = value
    return out

_DEC = json.JSONDecoder(object_pairs_hook=_nodup)

def _loads(text):
    try: return json.loads(text, object_pairs_hook=_nodup)
    except json.JSONDecodeError: raise ValueError("invalid JSON") from None

def _finish(value):
    if isinstance(value, dict) and "result" in value and value.get("type", "result") == "result":
        return value
    if isinstance(value, list) and value and all(isinstance(e, dict) for e in value):
        sessions = {e.get("session_id") or e.get("sessionId") for e in value}
        sessions.discard(None)
        if len(sessions) > 1 or any(e.get("permission_denials") or e.get("is_error") for e in value):
            raise ValueError("Inconsistent or denied stream.")
        if ("result" in value[-1] and value[-1].get("type") == "result"
                and sum(e.get("type") == "result" for e in value) == 1):
            return value[-1]
    raise ValueError("invalid final result")

def final_result(raw: bytes) -> dict:
    if not isinstance(raw, (bytes, bytearray)): raise ValueError("invalid input")
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: raise ValueError("invalid UTF-8") from None
    while text.startswith(_DIAG):
        text = text.partition("\n")[2]
    text = text.strip()
    if not text: raise ValueError("missing result")
    try: value, end = _DEC.raw_decode(text)
    except json.JSONDecodeError: raise ValueError("invalid JSON") from None
    if not text[end:].strip(): return _finish(value)
    events = []
    for line in text.split("\n"):
        if not line.strip(): raise ValueError("invalid JSON")
        events.append(_loads(line))
    return _finish(events)


def interrupted_answer(raw, session=None):
    """Read only assistant text. Never interpret tool calls, reasoning or metadata as code."""
    parts, full = [], None
    lines = raw.split(b'\n')
    for index, line in enumerate(lines):
        if not line.strip() or line.startswith(_DIAG.encode()):
            continue
        try:
            event = _loads(line.decode('utf-8-sig'))
        except ValueError:
            if index == len(lines)-1:
                break  # Last JSONL record was interrupted, never promote fragments.
            raise
        if (not isinstance(event, dict) or event.get('type') == 'result'
                or event.get('is_error') or event.get('permission_denials')):
            raise ValueError('Ambiguous interrupted stream.')
        sid = event.get('session_id') or event.get('sessionId')
        if session and sid and sid != session:
            raise ValueError('Session mismatch.')
        session = session or sid
        if event.get('type') == 'message' and event.get('role') == 'assistant':
            text = [v['text'] for v in event['content'] if v.get('type') == 'output_text']
            if text:
                if full is not None:
                    raise ValueError('Multiple assistant messages.')
                full = ''.join(text)
        if event.get('type') == 'stream_event':
            delta = event.get('event', {}).get('delta', {})
            if delta.get('type') == 'text_delta':
                parts.append(delta['text'])
    return full if full is not None else ''.join(parts)

def _unfence(text: str) -> str:
    text = text.strip()
    if not text.startswith("```"): return text
    match = _FENCE.fullmatch(text)
    if not match: raise ValueError("invalid markdown fence")
    return match.group(1).strip()

def candidate_packet(answer: str) -> dict:
    if not isinstance(answer, str): raise ValueError("invalid answer")
    value = _loads(_unfence(answer))
    ok = (isinstance(value, dict) and set(value) == {"summary", "files"}
          and isinstance(value["summary"], str) and isinstance(value["files"], list)
          and all(isinstance(f, dict) for f in value["files"]))
    if not ok: raise ValueError("invalid packet")
    return value

def _ws(text: str, index: int) -> int:
    while index < len(text) and text[index] in " \t\r\n": index += 1
    return index

def _salvage_array(text: str, index: int) -> list[dict]:
    items = []
    while True:
        index = _ws(text, index)
        if index >= len(text) or text[index] == "]": return items
        if text[index] != "{": return items
        try: item, index = _DEC.raw_decode(text, index)
        except ValueError: return items
        if not isinstance(item, dict): return items
        items.append(item)
        index = _ws(text, index)
        if index < len(text) and text[index] == ",":
            index += 1
            continue
        return items

def salvage(answer: str) -> list[dict]:
    if not isinstance(answer, str): return []
    text = answer.lstrip()
    if text.startswith("```"):
        newline = text.find("\n")
        if newline < 0 or text[3:newline].strip().lower() not in ("", "json", "plain"): return []
        text = text[newline + 1:].lstrip()
    index = _ws(text, 0)
    if index >= len(text) or text[index] != "{": return []
    index = _ws(text, index + 1)
    seen_summary = False
    while index < len(text):
        if text[index] != '"': return []
        try: key, index = _DEC.raw_decode(text, index)
        except ValueError: return []
        index = _ws(text, index)
        if index >= len(text) or text[index] != ":": return []
        index = _ws(text, index + 1)
        if key == "files":
            if index >= len(text) or text[index] != "[": return []
            return _salvage_array(text, index + 1)
        if key != "summary" or seen_summary or index >= len(text): return []
        seen_summary = True
        try: summary, index = _DEC.raw_decode(text, index)
        except ValueError: return []
        if not isinstance(summary, str): return []
        index = _ws(text, index)
        if index >= len(text) or text[index] != ",": return []
        index = _ws(text, index + 1)
    return []
