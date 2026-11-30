import { HowTo } from "@/components/HowTo";

export default function GuidePage() {
  return (
    <div className="max-w-3xl">
      <p className="eyebrow">Help</p>
      <h1 className="page-title">How to import your AI conversations</h1>
      <p className="mt-2 text-[var(--muted)]">
        Paste a chat, or upload Markdown, text, or an official ChatGPT or Claude export. The app keeps the message order and sends that conversation to Claude Sonnet 5.
      </p>
      <div className="card mt-6 p-5">
        <HowTo compact />
      </div>
    </div>
  );
}
