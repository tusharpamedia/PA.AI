import Link from "next/link";

export function HowTo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="space-y-4 text-sm leading-6 text-[var(--ink)]">
      <section>
        <h2 className="text-lg">What this app does</h2>
        <p className="mt-1 text-[var(--muted)]">
          Knowledge Desk keeps chat history for a project. You upload a Markdown file, the app writes a short summary, and you can ask questions about that chat.
        </p>
      </section>
      <section>
        <h2 className="text-lg">Get a Markdown file from the chat</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Open the chat in ChatGPT, Claude, or another assistant.</li>
          <li>Select the whole conversation and copy it.</li>
          <li>Paste it into TextEdit, Notes, or any text editor.</li>
          <li>Save the file with a name that ends in <strong className="text-[var(--ink)]">.md</strong>, for example <strong className="text-[var(--ink)]">home-screen.md</strong>.</li>
        </ol>
        <p className="mt-2 text-[var(--muted)]">
          The file must be <strong className="text-[var(--ink)]">.md</strong> or <strong className="text-[var(--ink)]">.markdown</strong>. A PDF or Word file will not upload.
        </p>
      </section>
      <section>
        <h2 className="text-lg">Upload it here</h2>
        <ol className="mt-2 list-decimal space-y-2 pl-5 text-[var(--muted)]">
          <li>Sign in. If you are asked, choose PA or HOMMEA.</li>
          <li>Open Upload chat history.</li>
          <li>Pick a project, or choose “Create a new project” and give it a name.</li>
          <li>Choose your .md file and press Upload.</li>
          <li>Wait until the file says completed. Refreshing the page does not start the work again.</li>
          <li>Open the project and use Ask this project.</li>
        </ol>
      </section>
      {compact ? null : (
        <p className="text-[var(--muted)]">
          You can also open this any time from <Link className="underline" href="/guide">How to use</Link> in the sidebar.
        </p>
      )}
    </div>
  );
}
