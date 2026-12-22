"use client";

import { useState } from "react";
import { projects, resolved, runs } from "./benchmark-data";
import "./benchmark-chart.css";

const measures = ["Resolved", "Tool calls", "Model cost"] as const;
type Measure = typeof measures[number];

function Stars({ count }: { count: number }) {
  return (
    <div className="stars" aria-hidden="true">
      {projects.map((project, index) => (
        <svg key={project} viewBox="0 0 54 52" fill={index < count ? "var(--paint)" : "none"}>
          <path d="M26 3Q29 1 35 17L51 19Q53 20 39 32L42 48Q41 50 27 41L11 49Q9 49 14 32L2 20Q1 18 20 17Z" />
          {index < count && <path d="M21 24v3m11-3v3m-10 5q5 6 10-1" />}
        </svg>
      ))}
    </div>
  );
}

function Bar({ fraction }: { fraction: number }) {
  return (
    <div className="bar" aria-hidden="true">
      <svg width={fraction * 100 + "%"} height="100%" viewBox="0 0 300 36" preserveAspectRatio="none">
        <path vectorEffect="non-scaling-stroke" fill="var(--paint)"
          d="M3 4Q137 1 296 3L298 31Q134 35 2 32Z" />
      </svg>
    </div>
  );
}

export function BenchmarkChart() {
  const [measure, setMeasure] = useState<Measure>("Resolved");
  const field = measure === "Tool calls" ? "calls" : "cost";
  const max = Math.max(...runs.map(run => run[field]));

  return (
    <figure className="chart" aria-label="SWE-bench Lite pilot results">
      <div className="measures" role="group" aria-label="Compare runs by">
        {measures.map(label => (
          <button key={label} aria-pressed={measure === label} onClick={() => setMeasure(label)}>
            {label}
            <svg aria-hidden="true" viewBox="0 0 128 12" preserveAspectRatio="none">
              <path d="M3 8Q62 0 124 6M23 10Q67 5 104 8" />
            </svg>
          </button>
        ))}
      </div>
      <table aria-live="polite">
        <caption>Five scheduled issues per attempt</caption>
        <colgroup><col /><col /><col /></colgroup>
        <thead><tr><th scope="col">Model</th><th scope="col" colSpan={2}>{measure}</th></tr></thead>
        <tbody>
          {runs.map(run => {
            const count = resolved(run);
            return (
              <tr key={run.model + run.attempt} className={run.model.startsWith("Claude") ? "sonnet" : "deepseek"}>
                <th scope="row">{run.model} <small>Attempt {run.attempt}</small></th>
                <td>{measure === "Resolved" ? <Stars count={count} /> : <Bar fraction={run[field] / max} />}</td>
                <td>{measure === "Resolved" ? count + " / " + projects.length
                  : measure === "Tool calls" ? run.calls : "$" + run.cost.toFixed(4)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </figure>
  );
}
