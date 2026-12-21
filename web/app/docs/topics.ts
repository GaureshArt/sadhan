export const topics = [
  { group: "Getting started", slug: "", title: "Quick start", keywords: "install Linux pip Python first prompt setup uv source" },
  { group: "Getting started", slug: "concepts", title: "Core concepts", keywords: "features architecture agent loop tools events harness models history" },
  { group: "Getting started", slug: "models", title: "Models & API keys", keywords: "authentication credentials environment openrouter deepseek claude ollama local keyring reasoning context tokens litellm" },
  { group: "Using Sadhan", slug: "commands", title: "Slash commands", keywords: "/models /sessions /continue /resume /skills /exit shortcuts review" },
  { group: "Using Sadhan", slug: "prompts", title: "Prompts & files", keywords: "input @ mentions keyboard history shortcuts multiline paste" },
  { group: "Using Sadhan", slug: "images", title: "Images & vision", keywords: "attachments clipboard screenshot paste png jpeg gif webp" },
  { group: "Using Sadhan", slug: "steering", title: "Steering a run", keywords: "interrupt queue messages correct redirect esc stop cancel" },
  { group: "Using Sadhan", slug: "sessions", title: "Sessions & context", keywords: "history resume continue rename transcript compaction tokens project" },
  { group: "Using Sadhan", slug: "tools", title: "Bash & file tools", keywords: "permissions bash approval security shell files diff local commands" },
  { group: "Using Sadhan", slug: "web", title: "Web tools", keywords: "tinyfish TINYFISH_API_KEY search fetch web_search web_fetch --no-web" },
  { group: "Extending Sadhan", slug: "skills", title: "Project skills", keywords: "markdown SKILL.md /review custom command" },
  { group: "Extending Sadhan", slug: "plugins", title: "Python plugins", keywords: "hooks tools register host" },
  { group: "Reference", slug: "cli", title: "CLI reference", keywords: "flags limits cost steps timeout max iterations options one shot plain mode" },
] as const;

export type Topic = (typeof topics)[number];
export const href = (topic: Topic) => topic.slug ? `/docs/${topic.slug}/` : "/docs/";
