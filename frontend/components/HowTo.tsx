import Link from "next/link";

export function HowTo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="space-y-5 text-sm leading-6 text-[var(--ink)]">
      <p className="text-[var(--muted)]">
        You can import conversations from ChatGPT, Claude, Gemini, or other AI assistants using any of the following methods.
      </p>
      <section>
        <h2 className="text-lg">Option 1: Create a Markdown (.md) file</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Open the conversation you want to import.</li>
          <li>Select and copy the entire conversation.</li>
          <li>Open a text editor such as TextEdit, Notepad, or VS Code.</li>
          <li>Paste the copied conversation.</li>
          <li>Save the file with a <strong className="text-[var(--ink)]">.md</strong> extension.</li>
        </ol>
        <p className="mt-2 text-[var(--muted)]">
          Example filename: <strong className="text-[var(--ink)]">home-screen.md</strong>
        </p>
        <p className="mt-2 text-[var(--muted)]">
          On Mac TextEdit, select Format → Make Plain Text before saving. Save the file as <strong className="text-[var(--ink)]">.md</strong>, not .md.txt.
        </p>
      </section>
      <section>
        <h2 className="text-lg">Option 2: Create a text (.txt) file</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Open your AI conversation.</li>
          <li>Select and copy the entire conversation.</li>
          <li>Open Notepad, TextEdit, or any text editor.</li>
          <li>Paste the conversation.</li>
          <li>Save the file with a <strong className="text-[var(--ink)]">.txt</strong> extension.</li>
        </ol>
        <p className="mt-2 text-[var(--muted)]">
          Example filename: <strong className="text-[var(--ink)]">project-discussion.txt</strong>
        </p>
      </section>
      <section>
        <h2 className="text-lg">Option 3: Copy and paste directly</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Open your conversation in ChatGPT, Claude, Gemini, or another AI assistant.</li>
          <li>Select and copy the conversation.</li>
          <li>Open <Link className="underline" href="/upload">Upload chat history</Link>.</li>
          <li>Paste the conversation into the text area.</li>
          <li>Preview it, remove anything you do not want, and submit it for processing.</li>
        </ol>
        <p className="mt-2 text-[var(--muted)]">No file creation is required.</p>
      </section>
      <section>
        <h2 className="text-lg">Option 4: Import an official chat export</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Export your conversation data using the AI platform’s official data export feature.</li>
          <li>Download and extract the exported ZIP file, if applicable.</li>
          <li>Select the relevant conversation export file.</li>
          <li>Upload it. ChatGPT and Claude conversation JSON files are supported.</li>
        </ol>
        <p className="mt-2 text-[var(--muted)]">ChatGPT exports conversations in JSON format.</p>
      </section>
      <section>
        <h2 className="text-lg">Supported file formats</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[var(--muted)]">
          <li><strong className="text-[var(--ink)]">.md</strong> — Markdown</li>
          <li><strong className="text-[var(--ink)]">.markdown</strong> — Markdown</li>
          <li><strong className="text-[var(--ink)]">.txt</strong> — Plain text</li>
          <li><strong className="text-[var(--ink)]">.json</strong> — ChatGPT and Claude conversation exports</li>
        </ul>
        <p className="mt-3 text-[var(--muted)]">Tips for a successful import:</p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-[var(--muted)]">
          <li>Include the complete conversation wherever possible.</li>
          <li>Preserve the distinction between user and assistant messages.</li>
        </ul>
      </section>
      {compact ? null : (
        <p className="text-[var(--muted)]">
          You can also open this any time from <Link className="underline" href="/guide">How to use</Link> in the sidebar.
        </p>
      )}
    </div>
  );
}
