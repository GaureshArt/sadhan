import { Example, Guide } from "../guide";

export const metadata = { title: "Files, images & steering" };

export default function Prompts() {
  return (
    <Guide slug="prompts">
      <p>Press Enter to send your prompt. Use Ctrl+J for a new line or Shift+Enter in terminals that distinguish it. Paste text with your terminal’s paste shortcut, usually Ctrl+Shift+V.</p>
      <h2>Mention a file</h2>
      <p>Type <code>@</code> and part of a filename to search the project. Use the arrows to choose a result, then Enter or Tab to insert it. Select a folder to browse inside it. Esc closes the picker. Quote paths with spaces.</p>
      <Example>Compare @src/main.py with @&quot;docs/entry point.md&quot; and list any missing flags.</Example>
      <p>You can mention up to five files. The first page of each becomes part of the model request and saved transcript.</p>
      <h2>Attach screenshots</h2>
      <p>Choose a vision model in <code>/models</code>. Mention a project image with <code>@</code> in any mode, or press Ctrl+V in the terminal UI to attach a clipboard image. Install wl-clipboard on Wayland or xclip on X11 for clipboard support.</p>
      <Example>Compare @before.png and @after.png. Why did the button move?</Example>
      <ul>
        <li>Attach up to four PNG, JPEG, WebP or GIF images. Each may be up to 8 MiB and 16 megapixels.</li>
        <li>Sadhan sends the first frame as PNG with metadata removed and the longest edge limited to 2,048 pixels. The PNG must also fit within 8 MiB.</li>
        <li>Click an attachment or press Backspace at the start of the prompt to remove the last one. Check screenshots for secrets before sending.</li>
        <li>If vision support is missing or unknown, Sadhan skips the images and sends any remaining text. Image-only prompts then make no request.</li>
      </ul>
      <h2>Steer an active run</h2>
      <p>In the terminal UI, type your correction and press Enter while Sadhan is working.</p>
      <Example>Explain the failure before editing any files.</Example>
      <p>The current response or tool finishes. Sadhan skips pending tools from that response and delivers queued messages in order on the next model request. Completed edits stay in place.</p>
      <p>Queue up to eight messages totaling 16,000 characters. The run keeps its original limits. Wait until it ends to use slash commands. Esc cancels the run and returns unsent messages for review.</p>
      <h2>Recall an earlier prompt</h2>
      <p>Use ↑ on the first row or ↓ on the last row. Moving past the newest prompt restores your draft. History holds up to 100 conversation prompts, including steering, and skips commands and consecutive duplicates.</p>
    </Guide>
  );
}
