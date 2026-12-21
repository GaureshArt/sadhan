import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/steering/",
  "Steering a run · Sadhan Docs",
  "Steer a running Sadhan task from the terminal, queue corrections and cancel with Esc. Learn what happens to pending tools and unsent messages.",
);

export default function Steering() {
  return (
    <Guide slug="steering">
      <p>While Sadhan works in the terminal UI, you can change its next step without restarting the task. Type a correction and press Enter. The prompt shows the queue size and previews your latest message.</p>
      <h2>Redirect the next step</h2>
      <p>Suppose the agent is running tests and you want to understand a failure before it changes the code.</p>
      <Example>Explain the failure before editing any files. Check @README.md for the test command.</Example>
      <p>The active tool or model response finishes. Sadhan skips any tools from that response that have yet to start, then sends your messages in order with the results. This works even if the model was already writing its final answer.</p>
      <p>Steering shares the original <Link href="/docs/cli/">run limits</Link>. You can queue up to eight messages totaling 16,000 characters. If a message exceeds the limit, it stays in the editor. Wait for the run to end before invoking slash commands or skills.</p>
      <h2>Cancel with Esc</h2>
      <p>Press Esc to stop the active run. Completed edits stay on disk. Sadhan returns unsent messages to the prompt for review. If you already have a draft, it keeps the draft and shows the queued messages in the transcript.</p>
      <p>In a Bash approval dialog, Enter denies the command. Use the <Link href="/docs/tools/">approval controls</Link> before continuing your conversation.</p>
    </Guide>
  );
}
