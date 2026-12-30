import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/images/",
  "Images & vision · Sadhan Docs",
  "Attach screenshots to Sadhan prompts with a vision model, clipboard paste or file mentions. Check supported formats, image limits and session storage.",
);

export default function Images() {
  return (
    <Guide slug="images">
      <p>Use screenshots to show the agent a layout bug, a visual regression or a design you want to implement. Start with a <Link href="/docs/models/">vision model</Link>. You can send an image alone or add a question.</p>
      <h2>Attach screenshots</h2>
      <p>Mention a project image with <code>@</code> in any mode, or press Ctrl+V in the terminal UI to attach a clipboard image or a batch of local image files copied from a file manager. Install wl-clipboard on Wayland or xclip on X11 for clipboard support.</p>
      <Example>Compare @before.png and @after.png. Why did the button move?</Example>
      <p>Images also work when <Link href="/docs/steering/">steering an active run</Link>. If your terminal intercepts Ctrl+V, save the screenshot in your project and mention the path. The <code>--no-files</code> flag disables project image mentions.</p>
      <h2>Formats and limits</h2>
      <ul>
        <li>Attach up to four PNG, JPEG, WebP or GIF images. Each may be up to 8 MiB and 16 megapixels.</li>
        <li>Sadhan sends the first frame as PNG with metadata removed and the longest edge limited to 2,048 pixels. The PNG must also fit within 8 MiB.</li>
        <li>Click an attachment and press Ctrl+C to copy it. Click × to remove it, or press Backspace at the start of the prompt to remove the last attachment. Check screenshots for secrets before sending.</li>
        <li>If the current model can’t accept a pasted image, the terminal keeps your draft. Select <strong>Choose vision model</strong> to switch. Unsupported project image mentions are skipped with a notice.</li>
      </ul>
      <h2>What gets saved?</h2>
      <p>Sent images and generated images or links are stored in the session transcript. Resuming a conversation can send previous input images to the selected vision model. Remove sensitive information from screenshots before attaching them.</p>
    </Guide>
  );
}
