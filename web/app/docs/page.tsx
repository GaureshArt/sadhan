import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "./guide";

export const metadata = pageMetadata(
  "/docs/",
  "Quick start · Sadhan Docs",
  "Install Sadhan with pip on Linux, choose your first AI model and run a coding task in your terminal. Includes setup from source with uv.",
);

export default function QuickStart() {
  return (
    <Guide slug="">
      <p>Sadhan runs in your Linux terminal. You’ll need Bash, Git, Python 3.12 or newer and a model that can call tools.</p>
      <h2>1. Install Sadhan</h2>
      <p>Start in a trusted project. Use an active Python environment or create one for Sadhan.</p>
      <Example>{`python3 -m venv ~/.venvs/sadhan
source ~/.venvs/sadhan/bin/activate`}</Example>
      <Example>python -m pip install --upgrade --pre sadhan</Example>
      <p>This guide covers Alpha 3 (<code>0.1.0a3</code>). Run <code>python -m pip show sadhan</code> to check the installed version.</p>
      <p>Open Sadhan in the current directory. You can also point it at another project with <code>sadhan --cwd /path/to/project</code>.</p>
      <Example>sadhan</Example>
      <h2>2. Choose a model</h2>
      <p>Type <code>/models</code> and search for a provider or model you can access. Press Enter and choose credentials. To use a new key, select <strong>Paste a new API key</strong>, give it a name, paste it in the masked field and select <strong>Use for this session</strong>.</p>
      <p>See <Link href="/docs/models/">Models &amp; API keys</Link> for environment variables, persistent keys and local inference with Ollama.</p>
      <h2>3. Try a first task</h2>
      <p>In a repository with a README, enter this prompt. Use <code>@</code> to pick a different file if needed.</p>
      <Example>Read @README.md and explain how to run the tests. Don’t edit anything.</Example>
      <p>Expand a tool row to inspect its output. When the answer arrives, ask a follow-up or type <code>/exit</code>. Next time you start Sadhan in this project, <code>/continue</code> opens the latest transcript.</p>
      <h2>Install from source</h2>
      <p>To work on the harness itself, start a new shell and use Git and uv to install the locked dependencies.</p>
      <Example>{`git clone https://github.com/GaureshArt/sadhan.git
cd sadhan
uv sync --locked
source .venv/bin/activate
sadhan`}</Example>
    </Guide>
  );
}
