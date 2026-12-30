import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/commands/",
  "Slash commands · Sadhan Docs",
  "Learn how to use Sadhan slash commands to switch models, reopen sessions, browse project skills and run custom commands in your terminal.",
);

export default function Commands() {
  return (
    <Guide slug="commands">
      <p>At an idle prompt, type <code>/</code> and part of a command name or description. Use ↑ and ↓ to highlight a match, Enter to select it and Esc to close the list.</p>
      <h2>Built-in commands</h2>
      <dl>
        <dt><code>/models</code></dt>
        <dd>Choose a model, reasoning effort, token settings and credentials. See <Link href="/docs/models/">Models &amp; API keys</Link>.</dd>
        <dt><code>/models tinyfish</code></dt>
        <dd>Configure the key for <Link href="/docs/web/">web search and page reading</Link> without switching models.</dd>
        <dt><code>/sessions</code></dt>
        <dd>Search the current project’s sessions by title or ID. Enter opens a result. F2 renames it.</dd>
        <dt><code>/resume</code></dt>
        <dd>Pick a saved conversation to continue in this project.</dd>
        <dt><code>/continue</code></dt>
        <dd>Open the most recently updated transcript directly.</dd>
        <dt><code>/skills</code></dt>
        <dd>Browse project skills, preview their instructions and insert a skill in the prompt.</dd>
        <dt><code>/exit</code></dt>
        <dd>Quit the session. Ctrl+D also exits the terminal interface.</dd>
      </dl>
      <h2>Run a custom command</h2>
      <p>A <Link href="/docs/skills/">project skill</Link> adds a slash command with the same name. Once you have created the review skill, add an optional request after its name.</p>
      <Example>/review Focus on error handling</Example>
      <h2>Plain mode</h2>
      <p>With <code>sadhan --plain</code>, use arguments instead of the interactive pickers. Replace ID and NEW TITLE with your values.</p>
      <Example>{`/sessions
/sessions rename ID NEW TITLE
/sessions open ID`}</Example>
      <p>To choose a model, use <code>/models MODEL [EFFORT]</code>. The next example keeps the default effort, detects context automatically and requests up to 4,096 output tokens.</p>
      <Example>/models gpt-4o default auto 4096</Example>
    </Guide>
  );
}
