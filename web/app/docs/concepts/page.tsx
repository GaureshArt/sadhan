import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/concepts/",
  "Core concepts · Sadhan Docs",
  "See how Sadhan connects a language model to your project through an agent loop, tool calls, approval hooks, persistent Bash and saved sessions.",
);

export default function Concepts() {
  return (
    <Guide slug="concepts">
      <p>The model suggests what to do next. Sadhan is the harness around it, connecting your prompt to real files, shell commands and a record of the work.</p>
      <h2 id="architecture">Architecture of a run</h2>
      <p>Suppose you ask Sadhan to fix a failing test. Each step sends the model a request. One reply can ask for several tools.</p>
      <ol>
        <li><strong>Prepare the request.</strong> Sadhan expands skills and file mentions, checks <Link href="/docs/cli/">run limits</Link> and summarizes older turns when needed. A temporary note gives the model the current step, tool count, available cost data and remaining budget.</li>
        <li><strong>Ask the model.</strong> The provider adapter sends the conversation and tool schemas through LiteLLM. The model might ask Bash to reproduce the failure.</li>
        <li><strong>Check each call.</strong> Sadhan looks up the tool, validates its arguments and runs approval hooks. It processes calls in order. Output, errors and denials go back to the model.</li>
        <li><strong>Use the evidence.</strong> The model can read the failing code, edit it and rerun the test. A final answer ends the loop unless you’ve queued <Link href="/docs/steering/">a correction</Link>. Cancellation and run limits can stop it earlier.</li>
      </ol>
      <h2>When a reply fails</h2>
      <p>If a reply is cut off or contains malformed tool arguments, Sadhan discards the reply before executing its calls. It can request up to three consecutive corrections within the run limits. Each retry uses a step. A valid reply resets the counter.</p>
      <p>A failed test is different. Bash returns its output and exit status so the model can investigate. If the same action keeps producing the same evidence, Sadhan suggests changing approach.</p>
      <h2>What carries over between steps?</h2>
      <p>On supported OpenRouter and DeepSeek routes, Sadhan keeps reasoning data from the latest valid tool request in memory. It can return that data to the same model and API base with the tool results. Steering or ending the run clears it.</p>
      <p>Events stream text and tool activity to the terminal. The <Link href="/docs/sessions/">session recorder</Link> saves committed messages to JSONL. Temporary status notes and reasoning data stay out of the transcript.</p>
      <h2>What lives in a project?</h2>
      <p>The directory where you start Sadhan determines its files, saved sessions and project skills. A conversation can span multiple runs. The model sees the history that fits its context window, with earlier turns summarized when needed.</p>
      <p>The agent’s Bash shell remembers its working directory and exported variables across tool calls. Restarting Sadhan opens a new shell, even when you <Link href="/docs/sessions/">resume a session</Link>.</p>
      <h2>Ways to extend the harness</h2>
      <p>A <Link href="/docs/skills/">skill</Link> teaches a procedure in Markdown. A <Link href="/docs/plugins/">plugin</Link> runs Python to register a tool or check a request before execution. Review both before using them in a new repository.</p>
    </Guide>
  );
}
