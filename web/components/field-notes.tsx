import { ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";
import { repo } from "./navigation";
import { projects, reports, resolved, runs } from "./benchmark-data";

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
        On December 19, Sonnet resolved three issues in 28 tool calls. It fixed
        SymPy alongside Django and pytest. The scikit-learn patch failed grading,
        and Sphinx hit the cost threshold before submission.
      </p>
      <table>
        <caption>December 2026 · Totals across five attempts per run</caption>
        <thead><tr><th>Model</th><th>Resolved</th><th>Tool calls</th><th>Model cost</th></tr></thead>
        <tbody>
          {runs.map(run => (
            <tr key={run.date}>
              <th scope="row">{run.model} <small>{run.date}</small></th>
              <td>{resolved(run)} / {projects.length}</td><td>{run.calls}</td><td>${run.cost.toFixed(4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>See each issue <Plus size={20} /></summary>
        <table className="issue-list">
          <thead><tr><th>Original issue</th>{runs.map(run => (
            <th key={run.date}>{run.model.split(" ")[0]}<small>{run.date}</small></th>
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
                    <td key={run.date}>
                      <small>{run.model.split(" ")[0]}<br />{run.date}</small>
                      {run.outcomes[project]}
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
        The December 19 run capped output at 4,096 tokens per response. Its cost
        excludes earlier retries. Compute and grading are excluded throughout.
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
          In DeepSeek’s December 13 Django attempt, the example finally worked at step 45.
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
            ["Quick start", ""], ["Core concepts", "concepts/"],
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
