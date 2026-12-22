// Five scheduled SWE-bench Lite issues per batch, $0.10 per-issue threshold.
// Recorded costs include incomplete attempts within each named batch.
export const projects = ["Django", "scikit-learn", "Sphinx", "pytest", "SymPy"] as const;
type Outcome = "Resolved" | "Failed" | "Step limit" | "Interrupted" | "Cost limit" | "HTTP 402";

type Run = {
  model: "Claude Sonnet 5.5" | "DeepSeek V4.1 Flash";
  attempt: 1 | 2;
  calls: number;
  issues: Record<typeof projects[number], { outcome: Outcome; cost: number; steps: number }>;
};

const batches: Run[] = [
  // sonnet-lite5-10cent-20261210-231457
  {
    model: "Claude Sonnet 5.5", attempt: 1, calls: 22,
    issues: {
      Django: { outcome: "Resolved", cost: 0.067506, steps: 6 },
      "scikit-learn": { outcome: "Failed", cost: 0.039348, steps: 4 },
      Sphinx: { outcome: "Cost limit", cost: 0.10782, steps: 9 },
      pytest: { outcome: "Resolved", cost: 0.026668, steps: 4 },
      SymPy: { outcome: "HTTP 402", cost: 0.015604, steps: 3 },
    },
  },
  // sonnet55-retry3, max_output_tokens=4096. Excludes previous retry batches.
  {
    model: "Claude Sonnet 5.5", attempt: 2, calls: 28,
    issues: {
      Django: { outcome: "Resolved", cost: 0.1106, steps: 8 },
      "scikit-learn": { outcome: "Failed", cost: 0.053652, steps: 5 },
      Sphinx: { outcome: "Cost limit", cost: 0.101338, steps: 8 },
      pytest: { outcome: "Resolved", cost: 0.02713, steps: 4 },
      SymPy: { outcome: "Resolved", cost: 0.079896, steps: 6 },
    },
  },
  // deepseek-lite5-10cent-20261211-194316
  {
    model: "DeepSeek V4.1 Flash", attempt: 1, calls: 178,
    issues: {
      Django: { outcome: "Interrupted", cost: 0.002459798, steps: 8 },
      "scikit-learn": { outcome: "Step limit", cost: 0.01741305, steps: 50 },
      Sphinx: { outcome: "Failed", cost: 0.009938944, steps: 22 },
      pytest: { outcome: "Resolved", cost: 0.006517746, steps: 29 },
      SymPy: { outcome: "Resolved", cost: 0.008247562, steps: 30 },
    },
  },
  // deepseek-harness-v2-20261213-113537
  {
    model: "DeepSeek V4.1 Flash", attempt: 2, calls: 265,
    issues: {
      Django: { outcome: "Step limit", cost: 0.022674696, steps: 50 },
      "scikit-learn": { outcome: "Resolved", cost: 0.00516784, steps: 23 },
      Sphinx: { outcome: "Resolved", cost: 0.011822404, steps: 38 },
      pytest: { outcome: "Resolved", cost: 0.010515007, steps: 45 },
      SymPy: { outcome: "Resolved", cost: 0.013058314, steps: 43 },
    },
  },
];

export const runs = batches.map(run => ({
  ...run,
  cost: projects.reduce((sum, project) => sum + run.issues[project].cost, 0),
}));

export function resolved(run: Run) {
  return projects.filter(project => run.issues[project].outcome === "Resolved").length;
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
