import { HowTo } from "@/components/HowTo";

export default function GuidePage() {
  return (
    <div className="max-w-2xl">
      <p className="eyebrow">Help</p>
      <h1 className="page-title">How to use Knowledge Desk</h1>
      <p className="mt-2 text-[var(--muted)]">
        Three steps: save the chat as a Markdown file, upload it, then ask a question.
      </p>
      <div className="card mt-6 p-5">
        <HowTo compact />
      </div>
    </div>
  );
}
