/** Turn pasted chats and exports into the Markdown the summary worker already reads. */

export const MAX_IMPORT_BYTES = 1_500_000;
export const MAX_IMPORT_FILES = 10;

const ROLE_LINE =
  /^(?:[*_#>\-\s]*)(user|you|human|me|assistant|chatgpt|claude|gemini|ai|bot|system|model)(?:\s+said)?\s*[:：]\s*(.*)$/i;
const ROLE_ONLY =
  /^(?:[*_#>\-\s]*)(user|you|human|me|assistant|chatgpt|claude|gemini|ai|bot|system|model)(?:\s+said)?[*_\s]*$/i;
const TIMESTAMP_LINE =
  /^(?:\[)?\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:Z| UTC|[+-]\d{2}:?\d{2})?(?:\])?$/;

export type PreparedConversation = {
  filename: string;
  markdown: string;
  messages: number;
};

type Turn = { role: string; text: string; timestamp: string };

export function prepareImport(filename: string, text: string): PreparedConversation[] {
  const extension = filename.includes(".") ? filename.toLowerCase().split(".").pop() || "" : "";
  if (extension === "md" || extension === "markdown") {
    const markdown = text.endsWith("\n") ? text : `${text}\n`;
    return [{ filename, markdown, messages: countMessages(markdown) }];
  }
  if (extension === "txt" || extension === "") {
    const markdown = plainToMarkdown(text, filename || "pasted-conversation.txt");
    return [{ filename: markdownName(filename, "pasted-conversation"), markdown, messages: countMessages(markdown) }];
  }
  if (extension === "json") return jsonToDocuments(text);
  throw new Error(`${filename || "This file"} must be a .md, .markdown, .txt, or .json file.`);
}

function plainToMarkdown(text: string, filename: string) {
  const turns = splitTurns(text);
  const title = titleFrom(filename);
  if (!turns) return `# ${title}\n\n${text.trim()}\n`;
  return render(title, turns);
}

function splitTurns(text: string): Turn[] | null {
  const turns: Turn[] = [];
  let current: Turn | null = null;
  let inFence = false;
  let roleCount = 0;
  for (const line of text.split("\n")) {
    const stripped = line.trim();
    if (stripped.startsWith("```")) inFence = !inFence;
    if (!inFence) {
      const match = stripped.match(ROLE_LINE);
      const only = match ? null : stripped.match(ROLE_ONLY);
      if (match || only) {
        roleCount += 1;
        if (current) turns.push(current);
        const found = (match || only) as RegExpMatchArray;
        current = { role: roleName(found[1]), text: match ? found[2] || "" : "", timestamp: "" };
        continue;
      }
    }
    if (!current) current = { role: "user", text: line, timestamp: "" };
    else current.text = current.text ? `${current.text}\n${line}` : line;
  }
  if (current) turns.push(current);
  if (roleCount < 2) return null;
  for (const turn of turns) {
    let body = turn.text.replace(/^\n+|\n+$/g, "");
    const splitAt = body.indexOf("\n");
    const first = (splitAt === -1 ? body : body.slice(0, splitAt)).trim();
    if (TIMESTAMP_LINE.test(first)) {
      turn.timestamp = first.replace(/^\[|\]$/g, "");
      body = splitAt === -1 ? "" : body.slice(splitAt + 1).replace(/^\n+|\n+$/g, "");
    }
    turn.text = body.trim();
  }
  const kept = turns.filter((turn) => turn.text.trim());
  return kept.length ? kept : null;
}

function jsonToDocuments(text: string): PreparedConversation[] {
  let payload: unknown;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error("That JSON file could not be read. Export the chat again and upload the JSON file, not the ZIP.");
  }
  const conversations = conversationRecords(payload);
  if (!conversations.length) {
    throw new Error(
      "This JSON is not a ChatGPT or Claude conversation export. Upload conversations.json from the official export, or paste the chat as text.",
    );
  }
  const used = new Set<string>();
  const documents: PreparedConversation[] = [];
  conversations.forEach((conversation, index) => {
    if (!conversation.messages.length) return;
    const title = conversation.title.trim() || `Conversation ${index + 1}`;
    const filename = uniqueName(markdownName(title, `conversation-${index + 1}`), used);
    const markdown = render(title, conversation.messages);
    documents.push({ filename, markdown, messages: conversation.messages.length });
  });
  if (!documents.length) throw new Error("The export did not contain any conversation text.");
  return documents;
}

function conversationRecords(payload: unknown): Array<{ title: string; messages: Turn[] }> {
  let source = payload;
  if (isRecord(source) && Array.isArray(source.conversations)) source = source.conversations;
  if (isRecord(source)) {
    const one = oneConversation(source);
    return one ? [one] : [];
  }
  if (!Array.isArray(source)) return [];
  const records = source.flatMap((item) => {
    if (!isRecord(item)) return [];
    const one = oneConversation(item);
    return one ? [one] : [];
  });
  if (records.length) return records;
  const messages = simpleMessages(source);
  return messages ? [{ title: "Conversation", messages }] : [];
}

function oneConversation(item: Record<string, unknown>) {
  if (isRecord(item.mapping)) {
    return { title: String(item.title || "ChatGPT conversation"), messages: chatgptMessages(item) };
  }
  if (Array.isArray(item.chat_messages)) {
    return {
      title: String(item.name || item.title || "Claude conversation"),
      messages: claudeMessages(item.chat_messages),
    };
  }
  const messages = simpleMessages(item.messages);
  if (messages) return { title: String(item.title || item.name || "Conversation"), messages };
  return null;
}

function chatgptMessages(conversation: Record<string, unknown>): Turn[] {
  const mapping = isRecord(conversation.mapping) ? conversation.mapping : {};
  const messages: Turn[] = [];
  for (const node of chatgptChain(mapping, conversation.current_node)) {
    const message = isRecord(node.message) ? node.message : {};
    const author = isRecord(message.author) ? String(message.author.role || "").toLowerCase() : "";
    if (author === "tool") continue;
    const text = chatgptText(message.content).trim();
    if (!text || !["user", "assistant", "system"].includes(author)) continue;
    messages.push({ role: author, text, timestamp: formatTime(message.create_time) });
  }
  return messages;
}

function chatgptChain(mapping: Record<string, unknown>, currentId: unknown) {
  const ids = Object.keys(mapping);
  if (!ids.length) return [];
  let cursor = typeof currentId === "string" ? currentId : "";
  if (!cursor || !isRecord(mapping[cursor])) {
    const parents = new Set(
      ids
        .map((id) => (isRecord(mapping[id]) ? mapping[id].parent : undefined))
        .filter((parent) => parent !== undefined),
    );
    const leaves = ids.filter((id) => !parents.has(id));
    cursor = leaves.sort((left, right) => stamp(mapping[right]) - stamp(mapping[left]))[0] || "";
  }
  const chain: Record<string, unknown>[] = [];
  const seen = new Set<string>();
  while (cursor && !seen.has(cursor) && isRecord(mapping[cursor])) {
    seen.add(cursor);
    const node = mapping[cursor] as Record<string, unknown>;
    chain.push(node);
    cursor = typeof node.parent === "string" ? node.parent : "";
  }
  return chain.reverse();
}

function stamp(node: unknown) {
  if (!isRecord(node) || !isRecord(node.message)) return 0;
  const value = node.message.create_time;
  return typeof value === "number" ? value : 0;
}

function chatgptText(content: unknown) {
  if (typeof content === "string") return content;
  if (!isRecord(content)) return "";
  if (Array.isArray(content.parts)) {
    return content.parts
      .map((part) => (typeof part === "string" ? part : isRecord(part) ? String(part.text || "") : ""))
      .filter(Boolean)
      .join("\n");
  }
  return String(content.text || "");
}

function claudeMessages(raw: unknown[]): Turn[] {
  const messages: Turn[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const sender = String(item.sender || item.role || "").toLowerCase();
    const role = sender === "assistant" ? "assistant" : sender === "human" || sender === "user" ? "user" : "system";
    const text = claudeText(item).trim();
    if (!text) continue;
    messages.push({ role, text, timestamp: formatTime(item.created_at) });
  }
  return messages;
}

function claudeText(message: Record<string, unknown>) {
  if (typeof message.text === "string" && message.text.trim()) return message.text;
  const content = message.content;
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .map((block) => (typeof block === "string" ? block : isRecord(block) ? String(block.text || "") : ""))
      .filter(Boolean)
      .join("\n");
  }
  return "";
}

function simpleMessages(raw: unknown): Turn[] | null {
  if (!Array.isArray(raw) || !raw.length) return null;
  if (!raw.every((item) => isRecord(item) && ("role" in item || "sender" in item || "content" in item))) return null;
  const messages: Turn[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const text = Array.isArray(item.content) ? claudeText(item) : String(item.content || item.text || "");
    if (!text.trim()) continue;
    messages.push({
      role: roleName(String(item.role || item.sender || "user")),
      text: text.trim(),
      timestamp: formatTime(item.timestamp || item.created_at || item.create_time),
    });
  }
  return messages.length ? messages : null;
}

function render(title: string, messages: Turn[]) {
  const lines = [`# ${title.trim() || "Conversation"}`, ""];
  for (const message of messages) {
    const label = message.role === "assistant" ? "Assistant" : message.role === "system" ? "System" : "User";
    lines.push(`## ${label}`);
    if (message.timestamp) {
      lines.push(`*${message.timestamp}*`);
      lines.push("");
    }
    lines.push(message.text.trim(), "");
  }
  return `${lines.join("\n").trim()}\n`;
}

function roleName(value: string) {
  const role = value.trim().toLowerCase();
  if (["user", "you", "human", "me"].includes(role)) return "user";
  if (["assistant", "chatgpt", "claude", "gemini", "ai", "bot", "model"].includes(role)) return "assistant";
  if (role === "system") return "system";
  return "user";
}

function formatTime(value: unknown) {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "number") {
    const stamp = value > 10_000_000_000 ? value / 1000 : value;
    const date = new Date(stamp * 1000);
    if (Number.isNaN(date.getTime())) return "";
    const pad = (part: number) => String(part).padStart(2, "0");
    return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`;
  }
  return String(value).trim().slice(0, 40);
}

function titleFrom(filename: string) {
  return filename.replace(/\.[^.]+$/, "").replace(/[-_]/g, " ").trim() || "Pasted conversation";
}

function markdownName(source: string, fallback: string) {
  const stem = (source || "").replace(/\.[^.]+$/, "").replace(/[^\w.\- ]+/g, "").replace(/\s+/g, "-").replace(/^[.-]+|[.-]+$/g, "").slice(0, 80);
  return `${stem || fallback}.md`;
}

function uniqueName(name: string, used: Set<string>) {
  let candidate = name;
  let number = 2;
  while (used.has(candidate.toLowerCase())) {
    candidate = `${name.slice(0, -3)}-${number}.md`;
    number += 1;
  }
  used.add(candidate.toLowerCase());
  return candidate;
}

function countMessages(markdown: string) {
  return (markdown.match(/^## (User|Assistant|System)$/gm) || []).length;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
