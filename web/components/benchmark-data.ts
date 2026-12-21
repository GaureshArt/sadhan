// Five scheduled SWE-bench Lite issues per batch, $0.10 per-issue threshold.
// Recorded costs include incomplete attempts within each named batch.
export const projects = ["Django", "scikit-learn", "Sphinx", "pytest", "SymPy"] as const;
type Outcome = "Resolved" | "Failed" | "Step limit" | "Interrupted" | "Cost limit" | "HTTP 402";

type Run = {
  model: "Claude Sonnet 5.5" | "DeepSeek V4.1 Flash";
  date: string;
  calls: number;
  cost: number;
  outcomes: Record<typeof projects[number], Outcome>;
};

export const runs: Run[] = [
  // sonnet-lite5-10cent-20261210-231457
  {
    model: "Claude Sonnet 5.5", date: "Dec 10", calls: 22, cost: 0.256946,
    outcomes: { Django: "Resolved", "scikit-learn": "Failed", Sphinx: "Cost limit", pytest: "Resolved", SymPy: "HTTP 402" },
  },
  // deepseek-lite5-10cent-20261211-194316
  {
    model: "DeepSeek V4.1 Flash", date: "Dec 11", calls: 178, cost: 0.0445771,
    outcomes: { Django: "Interrupted", "scikit-learn": "Step limit", Sphinx: "Failed", pytest: "Resolved", SymPy: "Resolved" },
  },
  // deepseek-harness-v2-20261213-113537
  {
    model: "DeepSeek V4.1 Flash", date: "Dec 13", calls: 265, cost: 0.063238,
    outcomes: { Django: "Step limit", "scikit-learn": "Resolved", Sphinx: "Resolved", pytest: "Resolved", SymPy: "Resolved" },
  },
  // sonnet55-retry3, max_output_tokens=4096. Excludes previous retry batches.
  {
    model: "Claude Sonnet 5.5", date: "Dec 19", calls: 28, cost: 0.372616,
    outcomes: { Django: "Resolved", "scikit-learn": "Failed", Sphinx: "Cost limit", pytest: "Resolved", SymPy: "Resolved" },
  },
];

export function resolved(run: Run) {
  return projects.filter(project => run.outcomes[project] === "Resolved").length;
}
