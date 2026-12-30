import { href, topics } from "../docs/topics";
import { description, site } from "../site";
import { repo } from "@/components/navigation";

export const dynamic = "force-static";

export function GET() {
  const lines = [
    "# Sadhan", "", "> " + description, "",
    "Requires Linux, Python 3.12+, Bash, Git and a model with tool calling.",
    "Install with `pip install sadhan`, launch `sadhan` and select a model with `/models`.",
    "", "## Documentation", "",
    ...topics.map(topic => `- [${topic.title}](${new URL(href(topic), site)})`),
    "", "## Project", "",
    `- [Benchmark pilot](${site.href}#benchmarks): The Alpha 3 pilot resolved 12 of 15 attempts across five reused SWE-bench Lite issues. This is not a full-suite score.`,
    `- [Source and license](${repo})`,
    "- [Python package](https://pypi.org/project/sadhan/)", "",
  ];
  return new Response(lines.join("\n"), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
