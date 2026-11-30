export function answerPoints(text: string): string[] {
  const lines = text
    .split(/\n+/)
    .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim())
    .filter(Boolean);
  if (lines.length > 1) return lines;
  const sentences = (lines[0] || "")
    .split(/(?<=[.!?])\s+/)
    .map((part) => part.trim())
    .filter(Boolean);
  return sentences.length ? sentences : [text.trim()].filter(Boolean);
}

export function AnswerPoints({ text }: { text: string }) {
  return (
    <ul className="list-disc space-y-1 pl-5">
      {answerPoints(text).map((point, index) => (
        <li key={`${index}-${point}`}>{point}</li>
      ))}
    </ul>
  );
}
