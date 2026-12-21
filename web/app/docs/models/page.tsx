import { pageMetadata } from "@/app/site";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/models/",
  "Models & API keys · Sadhan Docs",
  "Connect Sadhan to a model provider, set an API key, use the Linux keyring or run a local Ollama model. Learn how to adjust token settings.",
);

export default function Models() {
  return (
    <Guide slug="models">
      <p>Open <code>/models</code> to search the LiteLLM catalog. Sadhan starts with <code>openrouter/deepseek/deepseek-v4.1-flash-1017</code> unless you specify another model.</p>
      <h2>Choose the route</h2>
      <p>Search for a model and provider together, such as <strong>openrouter deepseek</strong>. Use Shift + ↑ or ↓ to switch providers and the arrow keys to highlight a model. Tab cycles available reasoning effort levels. Press Enter to choose credentials.</p>
      <p>Check the full ID. For example, <code>gpt-4o</code> uses OpenAI directly and <code>openrouter/openai/gpt-4o</code> uses OpenRouter. The route determines which provider needs a key.</p>
      <h2>Set an API key</h2>
      <ul>
        <li><strong>Provider default</strong> lets LiteLLM use its configured authentication.</li>
        <li><strong>Environment</strong> lets you select a configured variable by name. To supply an OpenRouter key in Bash without putting it in your command history, run the example below before starting Sadhan.</li>
        <li><strong>Paste a new API key</strong> opens a name prompt and a masked field. Choose <strong>Use for this session</strong> to keep it until exit.</li>
      </ul>
      <Example>{`read -rs -p "OpenRouter key: " OPENROUTER_API_KEY
export OPENROUTER_API_KEY
sadhan`}</Example>
      <p>For future launches, check <strong>Save in desktop keyring</strong> and choose <strong>Save and use key</strong>. This requires Linux Secret Service. On a headless system, use an environment variable or session key.</p>
      <p>Session and saved keys are tied to the provider and endpoint. Reusing a name replaces the key in that store. If the next request fails authentication, reopen <code>/models</code> and check your route and key.</p>
      <h2>Run locally with Ollama</h2>
      <p>Start an Ollama server, pull a tool-capable model and select its local route.</p>
      <Example>{`ollama pull qwen3.5:4b
sadhan --model ollama_chat/qwen3.5:4b --no-web`}</Example>
      <p>For a remote server add <code>--api-base http://HOST:11434</code>. For context compaction, set <code>--context-window</code> to the server’s configured token limit.</p>
      <h2>Adjust token settings</h2>
      <p>Press F2 on a model to set its context window and maximum output tokens per response. Press Enter after each field. Blank values use automatic context detection and the provider’s output default. Select the model and credentials to apply the changes.</p>
    </Guide>
  );
}
