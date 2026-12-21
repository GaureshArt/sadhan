import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/tools/",
  "Bash & file tools · Sadhan Docs",
  "Inspect file changes, review Bash approval requests and run local commands in Sadhan. Understand which tools can access your workspace.",
);

export default function Tools() {
  return (
    <Guide slug="tools">
      <p>Work in a trusted project. Bash runs with your operating system permissions and can access files outside the starting directory.</p>
      <h2>Inspect file changes</h2>
      <p>Read, edit and write tools let the model work with project files. Expand a file row to see additions in green and removals in red. Small edits open automatically.</p>
      <p>Pass <code>--no-files</code> to omit those tools and disable project image mentions. Bash stays available, so the agent can still use shell commands to read or change files.</p>
      <h2>Review Bash requests</h2>
      <p>The built-in approval hook checks patterns such as deletion and privilege escalation. In an approval dialog, Y allows the displayed command once. N or Enter denies it. One-shot runs deny commands requiring interactive approval.</p>
      <p>These checks cover specific patterns. Review the command and the resulting changes. A shell timeout or interruption restarts the agent’s persistent shell.</p>
      <h2>Run your own command</h2>
      <p>Prefix a command with <code>!</code> at an idle interactive prompt, including in plain mode. Sadhan displays the combined output and exit code locally. The command and output stay out of the model conversation and transcript.</p>
      <Example>!git status --short</Example>
      <p>Each local command starts in a fresh shell. Chain commands to work in another directory. File changes persist and can be seen by the agent. The normal approvals and timeouts apply.</p>
      <Example>!cd src &amp;&amp; ls</Example>
      <p>For search and page retrieval, see <Link href="/docs/web/">Web tools</Link>.</p>
    </Guide>
  );
}
