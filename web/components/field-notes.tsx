import { ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";
import { repo } from "./navigation";

// Same five scheduled SWE-bench Lite issues, $0.10 threshold per issue.
// Source: benchmarks/swebench/run-history.md, Dec 10–13, 2026.
const runs = [
  ["Claude Sonnet 5.5", "Dec 10", "2 / 5", "22", "$0.2569"],
  ["DeepSeek V4.1 Flash", "Dec 11", "2 / 5", "178", "$0.0446"],
  ["DeepSeek V4.1 Flash", "Dec 13", "4 / 5", "265", "$0.0632"],
];

const issues = [
  ["Django", "Resolved", "Interrupted", "Step limit"],
  ["scikit-learn", "Failed", "Step limit", "Resolved"],
  ["Sphinx", "Cost limit", "Failed", "Resolved"],
  ["pytest", "Resolved", "Resolved", "Resolved"],
  ["SymPy", "HTTP 402", "Resolved", "Resolved"],
];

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
      <table>
        <caption>December 2026 · Totals across five attempts per run</caption>
        <thead><tr><th>Model</th><th>Resolved</th><th>Tool calls</th><th>Model cost</th></tr></thead>
        <tbody>
          {runs.map(([model, date, resolved, calls, cost]) => (
            <tr key={date}>
              <th scope="row">{model} <small>{date}</small></th>
              <td>{resolved}</td><td>{calls}</td><td>{cost}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>See each issue <Plus size={20} /></summary>
        <table>
          <thead><tr><th>Project</th><th>Dec 10</th><th>Dec 11</th><th>Dec 13</th></tr></thead>
          <tbody>
            {issues.map(([project, ...outcomes]) => (
              <tr key={project}>
                <th scope="row">{project}</th>
                {outcomes.map((outcome, i) => <td key={i}>{outcome}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        <p>Only resolved and failed patches received official grades. The other attempts ended before grading. The first DeepSeek run on Django was stopped manually.</p>
      </details>
      <p className="caveat">
        This small pilot reused development tasks and changed four things at once.
        It can’t predict a full-suite score or isolate which change helped.
        Costs include recorded model spend on incomplete attempts and exclude compute and grading.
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
          In the last Django attempt, the example finally worked at step 45.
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
