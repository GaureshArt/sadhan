import { ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";
import { repo } from "./navigation";
import { BenchmarkChart } from "./benchmark-chart";
import { projects, reports, runs } from "./benchmark-data";

function Benchmarks() {
  return (
    <article id="benchmarks">
      <div className="kicker">02 / Benchmarks</div>
      <h2>Five issues, two models</h2>
      <p>
        We gave Claude Sonnet 5.5 and DeepSeek V4.1 Flash the same five SWE-bench
        Lite issues, with a $0.10 threshold per issue. Each resolved two.
        They agreed on just one fix, in pytest. Claude got there in 3 tool calls.
        DeepSeek took 43.
      </p>
      <p>
        Then we tightened the prompt, added progress reminders, made shell failures
        clearer and let the model correct a malformed reply. On the same issues,
        DeepSeek resolved four. The extra work showed up in the tool count.
      </p>
      <p>
        On its second attempt, Sonnet resolved three issues in 28 tool calls. It fixed
        SymPy alongside Django and pytest. The scikit-learn patch failed grading,
        and Sphinx hit the cost threshold before submission.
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
        This small pilot reused development tasks and changed four things at once.
        It can’t predict a full-suite score or isolate which change helped.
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
          During DeepSeek’s second attempt at Django, the example finally worked at step 45.
          A wider test run still showed three errors when the agent hit its
          limit. That’s why we track what happens after the first passing check.
        </p>
        <p>
          Sadhan is in active development. The next experiment uses fresh issues
          and tracks how many steps the agent has left to catch regressions.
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
