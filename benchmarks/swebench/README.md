# Run one SWE-bench Lite issue

Use the Sadhan checkout as your working directory. Install its dependencies with
`uv sync --locked`. You need a Linux Docker daemon, the official task checkout
at `~/benchmarks/SWE-bench/swe-bench-tasks` (or pass `--task-repo`), and the
local image built by the gold evaluation. Only use trusted task definitions and images.

## Check the environment for free

```bash
uv run --locked benchmarks/swebench/runner.py --instance-id sympy__sympy-20590 --dry-run
```

This writes a temporary probe file, reads it through Bash and verifies that the
Git patch contains just that change. It leaves no prediction.

## Generate a prediction

Set `OPENROUTER_API_KEY` in your shell. For zsh, enter it without echoing it or
putting it into shell history.

```zsh
read -rs 'OPENROUTER_API_KEY?OpenRouter key: ' && export OPENROUTER_API_KEY
echo
```

```bash
RUN="$PWD/benchmarks/swebench/results/sympy-$(date +%Y%m%d-%H%M%S)"
uv run --locked benchmarks/swebench/runner.py --instance-id sympy__sympy-20590 \
  --output-dir "$RUN" --max-steps 50 --max-tool-calls 80 --timeout 900 --max-cost 0.05
unset OPENROUTER_API_KEY
```

The default model follows Sadhan. Override it with `--model openrouter/...`.
The agent receives the issue description and a disposable checkout. Bash runs
without network access in the task image, with a 3 GiB memory limit. Only the
temporary checkout is mounted. The host runs the model client and file tools.
No personal plugins, web tools, reference patches or grading tests are supplied.

All costs are in USD. The threshold is checked before the next model request.
One response can exceed it. Costs use reported charges or LiteLLM estimates.
Use a separate provider key limit for billing protection. Token totals cover
agent steps and exclude summarization. The timeout covers the agent run only.

If the agent finishes without changes and has budget left, it receives one
correction request in the same run. All limits remain cumulative.
The local `agent.log` includes commands, file tool paths, exit codes, output,
errors and answers. Details are capped at 6,000 characters per event. Redaction
is best effort. Review the log before sharing it.

Grade only when `metrics.json` says `evaluation_ready: true` (status `ready`).
Other statuses are `empty_patch`, `partial_patch` and `agent_error`.
Inspect `agent.log`, `metrics.json` and `changes.patch`. A nonzero exit can
leave a partial patch. Empty patches produce no predictions file. Without
`--output-dir`, results go into a timestamped directory under `results/<instance-id>/`.

## Grade in the same shell

```bash
if test -s "$RUN/predictions.jsonl" && grep -q '"evaluation_ready": true' "$RUN/metrics.json"; then
  cd ~/benchmarks/SWE-bench && .venv/bin/swebench eval ./data/SWE-bench_Lite -p "$RUN/predictions.jsonl" \
    -i sympy__sympy-20590 --run-id "$(basename "$RUN")" -j 1
else
  echo "Skipped grading. Check $RUN/agent.log"
fi
```

The evaluator uses the retained local image when available. Check
`logs/evaluation/<run-id>/results.json` for the score. A completed agent run
alone does not establish that the issue was resolved.

## Focused verification and interruption

The benchmark prompt asks for a reproducer, a focused test and a diff review.
The runner blocks common detached jobs and polling commands such as `nohup`
and `sleep`. This is a guard against wasted steps, not a shell security boundary.
Git ignores permission-only changes in the disposable checkout because some
task images mark every source file executable.

Press Ctrl+C once during the agent run and allow cleanup to finish. The runner
saves the current diff and metrics with status `interrupted` and exits with code
130. No prediction is created for an interrupted run. A forced kill can prevent
this cleanup.

Before the first detected working-tree change, the runner checks Git status at
the end of a step after 10 Bash calls. If the checkout is clean, it offers only
file tools for up to three rounds. Bash returns as soon as a change is detected
or the three rounds end. This can repeat within the same run limits. The
`exploration_redirects` metric counts these interventions separately from the
single empty-patch recovery after a final answer.
