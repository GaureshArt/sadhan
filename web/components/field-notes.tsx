import { ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";
import { repo } from "./navigation";
import { BenchmarkChart } from "./benchmark-chart";
import { projects, reports, runs } from "./benchmark-data";

function Benchmarks() {
  return (
    <article id="benchmarks">
      <div className="kicker">02 / Benchmarks</div>
      <h2>Five issues, three runs each</h2>
      <p>
        During Alpha 3 development, we ran DeepSeek V4.1 Flash 1017 on the same
        five SWE-bench Lite issues three times. Each attempt started with a fresh
        checkout and conversation. The official grader evaluated all 15 patches.
      </p>
      <section className="run-limits pilot" aria-labelledby="pilot-title">
        <h3 id="pilot-title">Alpha 3 pilot · Dec 2026</h3>
        <dl>
          <div><dt>Resolved</dt><dd>12/15</dd></div>
          <div><dt>Success rate</dt><dd>80%</dd></div>
          <div><dt>Median time</dt><dd>79s</dd></div>
          <div><dt>Total spend</dt><dd>$0.3199</dd></div>
        </dl>
        <table>
          <caption>Each run covers all five issues. Time excludes grading.</caption>
          <thead><tr><th scope="col">Metric</th><th scope="col">Run 1</th><th scope="col">Run 2</th><th scope="col">Run 3</th></tr></thead>
          <tbody>
            <tr><th scope="row">Resolved</th><td>3/5</td><td>4/5</td><td>5/5</td></tr>
            <tr><th scope="row">Steps</th><td>167</td><td>187</td><td>78</td></tr>
            <tr><th scope="row">Tool calls</th><td>178</td><td>255</td><td>93</td></tr>
            <tr><th scope="row">Time</th><td>13m 44s</td><td>14m 48s</td><td>5m 16s</td></tr>
            <tr><th scope="row">Tokens</th><td>2.46M</td><td>3.79M</td><td>0.71M</td></tr>
            <tr><th scope="row">Cost</th><td>$0.1418</td><td>$0.1357</td><td>$0.0424</td></tr>
          </tbody>
        </table>
        <p>Each attempt allowed 100 steps, 150 tool calls and 15 minutes, with a $0.30 spending threshold. Reasoning effort stayed at the provider default and output was capped at 4,096 tokens per reply. Token counts include input and output.</p>
      </section>
      <p>
        Sphinx, pytest and SymPy passed all three times. Scikit-learn passed twice.
        Django passed once, on the third try. Its second attempt changed ten files
        in 85 steps. The passing patch changed two files in 23 steps.
      </p>
      <p>
        Compared with the Alpha 2 DeepSeek rerun, average time for five issues fell
        from 23m 46s to 11m 16s. Average spend rose from $0.0632 to $0.1066.
        The average stayed at four fixes out of five. We changed the prompt, reasoning
        continuity and budgets together, so we can’t isolate their effects.
      </p>
      <a className="text-link" href="https://gaureshart.hashnode.dev/i-built-a-coding-agent-and-tested-it-against-pi-opencode-and-mini-swe-agent">
        Read the full experiment with Pi, OpenCode and mini-swe-agent <ArrowUpRight size={20} />
      </a>
      <h3 className="earlier-runs">Earlier runs · Alpha 2</h3>
      <p>
        Claude Sonnet 5.5 and DeepSeek V4.1 Flash 1017 each resolved two issues
        on the first attempt. After changes to prompts, progress reminders and
        error recovery, Sonnet resolved three and DeepSeek resolved four.
      </p>
      <section className="run-limits" aria-labelledby="run-limits-title">
        <h3 id="run-limits-title">Limits per issue</h3>
        <dl>
          <div><dt>Max steps</dt><dd>50</dd></div>
          <div><dt>Max tool calls</dt><dd>80</dd></div>
          <div><dt>Agent timeout</dt><dd>15 min</dd></div>
          <div><dt>Cost threshold</dt><dd>$0.10</dd></div>
        </dl>
        <p>
          Both second attempts used the runner’s default step, tool and time limits.
          The first attempts did not record every setting. All four runs checked
          spend before each model request, so the final response could take an
          issue over $0.10.
        </p>
        <p>
          The clock covered agent work only. Bash ran in a Docker container with
          3 GiB of memory and no network access. Sonnet’s second attempt also
          limited each response to 4,096 output tokens.
        </p>
      </section>
      <BenchmarkChart />
      <details>
        <summary>See each issue <Plus size={20} /></summary>
        <table className="issue-list">
          <thead><tr><th>Original issue</th>{runs.map(run => (
            <th key={run.model + run.attempt}>{run.model.split(" ")[0]}<small>Attempt {run.attempt}</small></th>
          ))}</tr></thead>
          <tbody>
            {projects.map(project => {
              const { issue, url, repo, pr, task } = reports[project];
              return (
                <tr key={project}>
                  <th scope="row">
                    <a href={url}>{project} #{issue} <ArrowUpRight size={16} /></a>
                    <span>{task}</span>
                    <a href={`https://github.com/${repo}/pull/${pr}`}>PR #{pr}</a>
                  </th>
                  {runs.map(run => (
                    <td key={run.model + run.attempt}>
                      <small>{run.model.split(" ")[0]} <br />Attempt {run.attempt}</small>
                      {run.issues[project].outcome}
                      <span className="issue-cost">${run.issues[project].cost.toFixed(6)}</span>
                      <span className="issue-steps">{run.issues[project].steps} steps</span>
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
        <p>Only resolved and failed patches received official grades. The other attempts ended before grading. The first DeepSeek run on Django was stopped manually.</p>
      </details>
      <p className="caveat">
        These five development tasks can’t predict a full-suite score.
        Each total includes recorded model spend on incomplete attempts in that batch.
        Sonnet’s second attempt excludes earlier retries. Compute and grading are excluded throughout.
      </p>
    </article>
  );
}

export function FieldNotes() {
  return (
    <div className="notes">
      <article id="philosophy">
        <div className="kicker">01 / Philosophy</div>
        <h2>Keep the work in sight</h2>
        <p>
          A failing test gives you a good place to start. You read the error,
          find the code, try a change and run the test again. Sadhan gives a
          model that same feedback loop in your terminal.
        </p>
        <p>
          The model decides what to try. The harness runs the tools and brings
          the results back. You can expand a diff, check the output of a command
          or steer the next step while the agent is still working.
        </p>
        <p>
          Switch models and the workspace stays familiar. That makes it possible
          to ask a useful question. How much can we improve a coding agent by
          changing the feedback it gets?
        </p>
        <a className="text-link" href="https://blog.gauresh.art/demystifying-ai-harnesses">
          Demystifying AI harnesses <ArrowUpRight size={20} />
        </a>
      </article>
      <Benchmarks />
      <article id="development">
        <div className="kicker">03 / Development</div>
        <h2>Still in alpha</h2>
        <p>
          During DeepSeek’s Alpha 2 rerun on Django, the example finally worked at step 45.
          A wider test run still showed three errors when the agent hit its
          limit. That’s why we track what happens after the first passing check.
        </p>
        <p>
          Sadhan is in active development. We want to test the same settings on fresh issues.
          If a run goes sideways in your project, a small reproduction and the
          model name help us investigate.
        </p>
        <a className="text-link" href={repo + "/issues"}>Follow development on GitHub <ArrowUpRight size={20} /></a>
      </article>
      <section id="documentation">
        <div className="kicker">04 / Documentation</div>
        <h2>Try it in your terminal</h2>
        <div className="shortcuts">
          {[
            ["Quick start", ""], ["Agent architecture", "concepts/#architecture"],
            ["Models & API keys", "models/"], ["Slash commands", "commands/"],
            ["Project skills", "skills/"], ["CLI reference", "cli/"],
          ].map(([label, path]) => (
            <Link key={label} className="text-link" href={"/docs/" + path}>
              {label} <ArrowUpRight size={20} />
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
