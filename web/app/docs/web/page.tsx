import { pageMetadata } from "@/app/site";
import Link from "next/link";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/web/",
  "Web tools · Sadhan Docs",
  "Enable TinyFish web search and page retrieval in Sadhan, set TINYFISH_API_KEY and use web_search and web_fetch to check public documentation.",
);

export default function WebTools() {
  return (
    <Guide slug="web">
      <p>Sadhan can search for documentation and read public pages through TinyFish. These tools use a separate key from your <Link href="/docs/models/">model credentials</Link>.</p>
      <h2>Enable web access</h2>
      <p>Open <code>/models</code> and search for TinyFish or press <strong>Ctrl+T</strong>. In plain mode, enter <code>/models tinyfish</code>. Select a key or paste one in the masked field. Web tools become available immediately and your chat model stays selected.</p>
      <p>For automatic setup, set <code>TINYFISH_API_KEY</code> in the environment before starting Sadhan. In Bash, the following command prompts for the key without displaying it. Paste the key and press Enter.</p>
      <Example>{`read -rs -p "TinyFish key: " TINYFISH_API_KEY
export TINYFISH_API_KEY
sadhan`}</Example>
      <p>Without a key, both web tools stay disabled silently. To turn them off at the prompt, choose <strong>Disable web tools for this session</strong> in the TinyFish settings.</p>
      <h2>Search with web_search</h2>
      <p>Ask the agent to search for a specific API or error. Use <code>site:</code> to narrow the results. The search query can contain up to 400 characters. Sadhan returns up to five titles, URLs and short snippets.</p>
      <Example>Search site:docs.python.org for pathlib.Path.walk and find the version that introduced it.</Example>
      <h2>Read a page with web_fetch</h2>
      <p>Ask the agent to open a result or provide a public HTTP or HTTPS URL without credentials. The tool returns the source URL and up to 6,000 characters of Markdown. Longer pages are marked as truncated.</p>
      <Example>Fetch https://docs.python.org/3/library/pathlib.html and explain the difference between Path and PurePath.</Example>
      <h2>Turn off the tools</h2>
      <Example>sadhan --no-web</Example>
      <p>This omits search and fetch for the session. <Link href="/docs/tools/">Bash</Link> remains available. If TinyFish rejects a key, reopen <code>/models tinyfish</code> and choose another key. If you hit a rate limit, wait a minute before trying again.</p>
    </Guide>
  );
}
