import { pageMetadata } from "@/app/site";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/cli/",
  "CLI reference · Sadhan Docs",
  "Look up Sadhan CLI flags for one-shot prompts, models, session history, tool access, token limits, timeouts and per-run spending thresholds.",
);

export default function CLI() {
  return (
    <Guide slug="cli">
      <p>Run <code>sadhan</code> with no arguments for the terminal UI. A quoted prompt runs one task and exits. Use <code>sadhan --help</code> to see all options in your installed version.</p>
      <Example>sadhan &quot;Summarize the working-tree diff&quot;</Example>
      <p>One-shot mode returns a nonzero exit code on failure. It denies Bash requests that require interactive approval. Local <code>!</code> commands require an interactive prompt.</p>
      <h2>Workspace and session</h2>
      <dl>
        <dt><code>--cwd PATH</code></dt>
        <dd>Start in an existing project directory. Defaults to the current directory.</dd>
        <dt><code>--plain</code></dt>
        <dd>Use the line-oriented interactive prompt.</dd>
        <dt><code>--continue</code> or <code>--resume ID</code></dt>
        <dd>Open the latest transcript or a specific session in this project. Choose only one.</dd>
      </dl>
      <h2>Model and context</h2>
      <dl>
        <dt><code>--model MODEL</code></dt>
        <dd>Choose the LiteLLM model route at launch.</dd>
        <dt><code>--effort LEVEL</code></dt>
        <dd>Request a reasoning effort supported by the model. Leave it at <code>default</code> to use the provider’s setting. Check available levels with Tab in <code>/models</code>.</dd>
        <dt><code>--api-base URL</code></dt>
        <dd>Override the endpoint for the selected model.</dd>
        <dt><code>--context-window N</code></dt>
        <dd>Set the context size in tokens used for compaction.</dd>
        <dt><code>--max-output-tokens N</code></dt>
        <dd>Request a maximum number of generated tokens per response.</dd>
      </dl>
      <h2>Run limits</h2>
      <Example>{`sadhan --max-steps 50 --max-tool-calls 80 --timeout 900 --max-cost 0.05 "Fix the failing test"`}</Example>
      <p>Limits reset with each new run. Steering shares the current budget. Use positive values.</p>
      <dl>
        <dt><code>--max-steps N</code> or <code>--max-iterations N</code></dt>
        <dd>Limit agent iterations including retries. Defaults to 100. Summarization requests are separate.</dd>
        <dt><code>--max-tool-calls N</code></dt>
        <dd>Count every tool attempt, including blocked requests.</dd>
        <dt><code>--timeout SECONDS</code></dt>
        <dd>Limit elapsed run time including tools, approvals and retry delays.</dd>
        <dt><code>--max-cost USD</code></dt>
        <dd>Stop starting new model requests once reported or estimated cost reaches the threshold. The last request can exceed it. If cost is unavailable, the run stops. Set a separate provider limit for billing protection.</dd>
      </dl>
      <h2>Tools and plugins</h2>
      <dl>
        <dt><code>--no-web</code></dt>
        <dd>Omit the built-in search and fetch tools.</dd>
        <dt><code>--no-files</code></dt>
        <dd>Omit the built-in read, edit and write tools. Both switches leave Bash available.</dd>
        <dt><code>--allow-project-plugins</code></dt>
        <dd>Load Python plugins from the current project. Use only with reviewed code.</dd>
      </dl>
    </Guide>
  );
}
