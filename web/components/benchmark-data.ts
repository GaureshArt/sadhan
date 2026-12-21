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

// SWE-bench instance numbers refer to the fixing PR, not the reported issue.
export const reports = {
  Django: {
    issue: 33374, url: "https://code.djangoproject.com/ticket/33374",
    pr: 15213, repo: "django/django",
    task: "Fix invalid SQL when ExpressionWrapper negates an empty primary-key filter.",
  },
  "scikit-learn": {
    issue: 11024, url: "https://github.com/scikit-learn/scikit-learn/issues/11024",
    pr: 11040, repo: "scikit-learn/scikit-learn",
    task: "Reject floating-point neighbor counts before the nearest-neighbor search starts.",
  },
  Sphinx: {
    issue: 8417, url: "https://github.com/sphinx-doc/sphinx/issues/8417",
    pr: 10325, repo: "sphinx-doc/sphinx",
    task: "Let autodoc exclude inherited members from several base classes at once.",
  },
  pytest: {
    issue: 5845, url: "https://github.com/pytest-dev/pytest/issues/5845",
    pr: 6116, repo: "pytest-dev/pytest",
    task: "Add a short alias for --collect-only so users can list tests without running them.",
  },
  SymPy: {
    issue: 15584, url: "https://github.com/sympy/sympy/issues/15584",
    pr: 15678, repo: "sympy/sympy",
    task: "Handle equations and dependent functions such as f(x) in implicit differentiation.",
  },
} satisfies Record<typeof projects[number], { issue: number; url: string; pr: number; repo: string; task: string }>;
