import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/prompts/",
  "Prompts & files · Sadhan Docs",
  "Write multiline prompts in Sadhan, mention project files with @, quote paths with spaces and recall earlier prompts from the terminal.",
);

export default function Prompts() {
  return (
    <Guide slug="prompts">
      <p>Press Enter to send your prompt. Use Ctrl+J for a new line or Shift+Enter in terminals that distinguish it. Press Ctrl+V to paste from the desktop clipboard or use your terminal’s paste shortcut, usually Ctrl+Shift+V.</p>
      <h2>Mention a file</h2>
      <p>Type <code>@</code> and part of a filename to search the project. Use the arrows to choose a result, then Enter or Tab to insert it. Select a folder to browse inside it. Esc closes the picker. Quote paths with spaces.</p>
      <Example>Compare @src/main.py with @&quot;docs/entry point.md&quot; and list any missing flags.</Example>
      <p>You can mention up to five files. The first page of each becomes part of the model request and saved transcript.</p>
      <p>For screenshots, see <Link href="/docs/images/">Images &amp; vision</Link>.</p>
      <h2>Recall an earlier prompt</h2>
      <p>Use ↑ on the first row or ↓ on the last row. Moving past the newest prompt restores your draft. History holds up to 100 conversation prompts, including steering, and skips commands and consecutive duplicates.</p>
    </Guide>
  );
}
