import { pageMetadata } from "@/app/site";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/sessions/",
  "Sessions & context · Sadhan Docs",
  "Resume a Sadhan conversation, rename saved sessions and manage the context window. Find out what is stored in project transcripts.",
);

export default function Sessions() {
  return (
    <Guide slug="sessions">
      <p>Each project saves its conversations in <code>.sadhan/sessions/</code> as JSONL transcripts. The first prompt supplies a title until you rename it.</p>
      <h2>Pick up a task</h2>
      <p>Run Sadhan in the original project and choose <code>/resume</code>. Search for a phrase from the first prompt and press Enter. To rename a session, use F2 in <code>/sessions</code>.</p>
      <p>From a shell, open the latest session directly or specify an ID from the picker.</p>
      <Example>sadhan --continue</Example>
      <Example>sadhan --resume SESSION_ID</Example>
      <p>Resuming restores conversation history. A new Sadhan process starts a fresh Bash shell. Changes already saved to disk remain there.</p>
      <h2>Manage the context window</h2>
      <p>The terminal displays estimated token usage and capacity when available. As history approaches the threshold, Sadhan tries to summarize older turns while keeping recent messages.</p>
      <p>Set the window explicitly when a route lacks metadata or a local server has a custom limit. Choose a size supported by the endpoint.</p>
      <Example>sadhan --context-window 32768 --max-output-tokens 4096</Example>
      <p>The context setting guides compaction. It does not truncate your prompt. The output setting limits each response. Use F2 in <code>/models</code> to override these defaults for a model.</p>
      <h2>Protect your transcripts</h2>
      <p>Prompts, file excerpts, images and tool results can appear in transcripts. Keep the session directory out of version control. Resuming can send earlier input images to the selected vision model.</p>
      <p>If a save fails, a warning stays visible. Copy unsaved messages before switching sessions or quitting.</p>
    </Guide>
  );
}
