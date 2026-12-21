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
      <h2>One run, many steps</h2>
      <ol>
        <li>You give the agent a task. Sadhan adds your message and any attachments to the conversation.</li>
        <li>The provider adapter sends the conversation and available tool descriptions to a model through LiteLLM.</li>
        <li>The model replies with an answer or asks for tools. A single step can request several calls.</li>
        <li>Hooks check each call before execution. The agent feeds the results back to the model until it answers, reaches a limit or you cancel.</li>
      </ol>
      <p>Events carry streaming text, tool activity and committed messages to the interface and session recorder. You can inspect an edit or <Link href="/docs/steering/">steer the active run</Link> while it works.</p>
      <h2>What lives in a project?</h2>
      <p>The directory where you start Sadhan determines its files, saved sessions and project skills. A conversation can span multiple runs. The model sees the history that fits its context window, with earlier turns summarized when needed.</p>
      <p>The agent’s Bash shell remembers its working directory and exported variables across tool calls. Restarting Sadhan opens a new shell, even when you <Link href="/docs/sessions/">resume a session</Link>.</p>
      <h2>Ways to extend the harness</h2>
      <p>A <Link href="/docs/skills/">skill</Link> teaches a procedure in Markdown. A <Link href="/docs/plugins/">plugin</Link> runs Python to register a tool or check a request before execution. Review both before using them in a new repository.</p>
    </Guide>
  );
}
