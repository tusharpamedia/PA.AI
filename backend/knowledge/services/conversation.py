"""Turn pasted chats, text files, and official exports into ordered Markdown.

The summary worker still reads one Markdown document. This module only
normalizes the import so message order and the original wording stay intact.
"""

import json
import re
from datetime import datetime, timezone

from rest_framework.exceptions import ValidationError

ROLE_LINE = re.compile(
    r"^(?:[*_#>\-\s]*)(?P<role>user|you|human|me|assistant|chatgpt|claude|gemini|ai|bot|system|model)"
    r"(?:\s+said)?\s*[:：]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
ROLE_ONLY = re.compile(
    r"^(?:[*_#>\-\s]*)(?P<role>user|you|human|me|assistant|chatgpt|claude|gemini|ai|bot|system|model)"
    r"(?:\s+said)?[*_\s]*$",
    re.IGNORECASE,
)
TIMESTAMP_LINE = re.compile(
    r"^(?:\[)?\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:Z| UTC|[+-]\d{2}:?\d{2})?(?:\])?$"
)


def normalize_import(filename: str, text: str, *, max_documents: int) -> list[tuple[str, str]]:
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if extension in {"md", "markdown"}:
        return [(filename, text if text.endswith("\n") else text + "\n")]
    if extension == "txt":
        return [(_markdown_name(filename, "pasted-conversation"), _plain_to_markdown(text, filename))]
    if extension == "json":
        documents = _json_to_documents(text)
        if len(documents) > max_documents:
            raise ValidationError(
                {
                    "files": [
                        f"{filename} contains {len(documents)} conversations. Import at most {max_documents} at once. Remove the ones you do not need, or split the export."
                    ]
                }
            )
        return documents
    raise ValidationError(
        {"files": [f"{filename or 'file'} must be .md, .markdown, .txt, or .json."]}
    )


def _plain_to_markdown(text: str, filename: str) -> str:
    turns = _split_turns(text)
    if turns is None:
        title = filename.rsplit(".", 1)[0].replace("-", " ").replace("_", " ").strip() or "Pasted conversation"
        body = text.strip()
        return f"# {title}\n\n{body}\n"
    title = filename.rsplit(".", 1)[0].replace("-", " ").replace("_", " ").strip() or "Pasted conversation"
    return _render(title, turns)


def _split_turns(text: str) -> list[dict] | None:
    turns: list[dict] = []
    current: dict | None = None
    in_fence = False
    role_count = 0
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
        if not in_fence:
            match = ROLE_LINE.match(stripped)
            only = None if match else ROLE_ONLY.match(stripped)
            if match or only:
                role_count += 1
                if current is not None:
                    turns.append(current)
                found = match or only
                current = {
                    "role": _role_name(found.group("role")),
                    "text": match.group("rest") if match else "",
                    "timestamp": "",
                }
                continue
        if current is None:
            current = {"role": "user", "text": line, "timestamp": ""}
        else:
            current["text"] = f"{current['text']}\n{line}" if current["text"] else line
    if current is not None:
        turns.append(current)
    if role_count < 2:
        return None
    for turn in turns:
        body = turn["text"].strip("\n")
        first, _, rest = body.partition("\n")
        if TIMESTAMP_LINE.match(first.strip()):
            turn["timestamp"] = first.strip().strip("[]")
            body = rest.strip("\n")
        turn["text"] = body.strip()
    kept = [turn for turn in turns if turn["text"].strip()]
    if not kept:
        return None
    return kept


def _json_to_documents(text: str) -> list[tuple[str, str]]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError({"files": ["That JSON file could not be read. Export the chat again and upload the JSON file, not the ZIP."]}) from exc
    conversations = _conversation_records(payload)
    if not conversations:
        raise ValidationError(
            {
                "files": [
                    "This JSON is not a ChatGPT or Claude conversation export. Upload conversations.json from the official export, or paste the chat as text."
                ]
            }
        )
    documents = []
    used_names: set[str] = set()
    for index, conversation in enumerate(conversations, start=1):
        title = str(conversation.get("title") or conversation.get("name") or f"Conversation {index}").strip()
        messages = conversation["messages"]
        if not messages:
            continue
        name = _unique_name(_markdown_name(title, f"conversation-{index}"), used_names)
        documents.append((name, _render(title, messages)))
    if not documents:
        raise ValidationError({"files": ["The export did not contain any conversation text."]})
    return documents


def _conversation_records(payload) -> list[dict]:
    if isinstance(payload, dict) and isinstance(payload.get("conversations"), list):
        payload = payload["conversations"]
    if isinstance(payload, dict):
        one = _one_conversation(payload)
        return [one] if one else []
    if not isinstance(payload, list):
        return []
    records = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        one = _one_conversation(item)
        if one:
            records.append(one)
    if records:
        return records
    messages = _simple_messages(payload)
    if messages:
        return [{"title": "Conversation", "messages": messages}]
    return []


def _one_conversation(item: dict) -> dict | None:
    if isinstance(item.get("mapping"), dict):
        return {"title": item.get("title") or "ChatGPT conversation", "messages": _chatgpt_messages(item)}
    if isinstance(item.get("chat_messages"), list):
        return {"title": item.get("name") or item.get("title") or "Claude conversation", "messages": _claude_messages(item["chat_messages"])}
    messages = _simple_messages(item.get("messages"))
    if messages:
        return {"title": item.get("title") or item.get("name") or "Conversation", "messages": messages}
    return None


def _chatgpt_messages(conversation: dict) -> list[dict]:
    mapping = conversation.get("mapping") or {}
    messages = []
    for node in _chatgpt_chain(mapping, conversation.get("current_node")):
        message = node.get("message") or {}
        author = ((message.get("author") or {}).get("role") or "").lower()
        if author in {"tool"}:
            continue
        text = _chatgpt_text(message.get("content")).strip()
        if not text or author not in {"user", "assistant", "system"}:
            continue
        messages.append(
            {
                "role": author,
                "text": text,
                "timestamp": _format_time(message.get("create_time")),
            }
        )
    return messages


def _chatgpt_chain(mapping: dict, current_id) -> list[dict]:
    if not mapping:
        return []
    if not current_id or current_id not in mapping:
        parents = {node.get("parent") for node in mapping.values() if isinstance(node, dict)}
        leaves = [node_id for node_id in mapping if node_id not in parents]

        def stamp(node_id):
            node = mapping.get(node_id) or {}
            message = node.get("message") or {}
            return message.get("create_time") or 0

        current_id = max(leaves, key=stamp) if leaves else None
    chain = []
    seen: set[str] = set()
    while current_id and current_id not in seen and current_id in mapping:
        seen.add(current_id)
        node = mapping[current_id]
        if isinstance(node, dict):
            chain.append(node)
            current_id = node.get("parent")
        else:
            break
    chain.reverse()
    return chain


def _chatgpt_text(content) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if isinstance(parts, list):
        chunks = []
        for part in parts:
            if isinstance(part, str):
                chunks.append(part)
            elif isinstance(part, dict):
                chunks.append(str(part.get("text") or ""))
        return "\n".join(chunk for chunk in chunks if chunk)
    return str(content.get("text") or "")


def _claude_messages(raw_messages: list) -> list[dict]:
    messages = []
    for item in raw_messages:
        if not isinstance(item, dict):
            continue
        sender = str(item.get("sender") or item.get("role") or "").lower()
        role = "assistant" if sender == "assistant" else "user" if sender in {"human", "user"} else "system"
        text = _claude_text(item).strip()
        if not text:
            continue
        messages.append({"role": role, "text": text, "timestamp": _format_time(item.get("created_at"))})
    return messages


def _claude_text(message: dict) -> str:
    if isinstance(message.get("text"), str) and message["text"].strip():
        return message["text"]
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for block in content:
            if isinstance(block, str):
                chunks.append(block)
            elif isinstance(block, dict):
                chunks.append(str(block.get("text") or ""))
        return "\n".join(chunk for chunk in chunks if chunk)
    return ""


def _simple_messages(raw) -> list[dict] | None:
    if not isinstance(raw, list) or not raw:
        return None
    if not all(isinstance(item, dict) and ("role" in item or "sender" in item or "content" in item) for item in raw):
        return None
    messages = []
    for item in raw:
        role = _role_name(str(item.get("role") or item.get("sender") or "user"))
        content = item.get("content")
        if isinstance(content, list):
            text = _claude_text(item)
        else:
            text = str(content or item.get("text") or "")
        text = text.strip()
        if not text:
            continue
        messages.append({"role": role, "text": text, "timestamp": _format_time(item.get("timestamp") or item.get("created_at") or item.get("create_time"))})
    return messages or None


def _render(title: str, messages: list[dict]) -> str:
    lines = [f"# {title.strip() or 'Conversation'}", ""]
    for message in messages:
        label = {"user": "User", "assistant": "Assistant", "system": "System"}.get(message["role"], "User")
        lines.append(f"## {label}")
        timestamp = message.get("timestamp") or ""
        if timestamp:
            lines.append(f"*{timestamp}*")
            lines.append("")
        lines.append(str(message.get("text") or "").strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _role_name(value: str) -> str:
    role = value.strip().lower()
    if role in {"user", "you", "human", "me"}:
        return "user"
    if role in {"assistant", "chatgpt", "claude", "gemini", "ai", "bot", "model"}:
        return "assistant"
    if role == "system":
        return "system"
    return "user"


def _format_time(value) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        stamp = float(value)
        if stamp > 10_000_000_000:
            stamp = stamp / 1000
        try:
            return datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        except (OverflowError, OSError, ValueError):
            return ""
    text = str(value).strip()
    return text[:40]


def _markdown_name(source: str, fallback: str) -> str:
    stem = re.sub(r"[^\w.\- ]+", "", source.rsplit(".", 1)[0] if source else "", flags=re.UNICODE)
    stem = re.sub(r"\s+", "-", stem).strip(".-")[:80] or fallback
    return f"{stem}.md"


def _unique_name(name: str, used: set[str]) -> str:
    candidate = name
    number = 2
    while candidate.lower() in used:
        candidate = name[:-3] + f"-{number}.md"
        number += 1
    used.add(candidate.lower())
    return candidate
