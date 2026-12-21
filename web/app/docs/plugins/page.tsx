import { pageMetadata } from "@/app/site";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/plugins/",
  "Python plugins · Sadhan Docs",
  "Extend Sadhan with Python plugins. Register a custom tool, validate parameters and intercept tool calls with a before-tool hook.",
);

export default function Plugins() {
  return (
    <Guide slug="plugins">
      <p>Use a Python plugin to add a tool or inspect a tool call before it runs. Sadhan imports each plugin and calls its <code>register(host)</code> function.</p>
      <h2>Choose where to load it</h2>
      <p>Personal plugins in <code>~/.sadhan/plugins/</code> load at startup. Project plugins in <code>.sadhan/plugins/</code> require an explicit flag. Read the files first. Python runs at import time with your account’s permissions.</p>
      <h2>Register a hook</h2>
      <p>Create <code>.sadhan/plugins/no_web_fetch.py</code> in a trusted project. This hook blocks the built-in web fetch tool while leaving search available.</p>
      <Example>{`def register(host):
    async def skip_fetch(call):
        if call.name == "web_fetch":
            return "Web fetch is disabled in this project."
        return None

    host.before_tool(skip_fetch)`}</Example>
      <p>Launch Sadhan in that project with project plugins enabled.</p>
      <Example>sadhan --allow-project-plugins</Example>
      <p>Hooks receive a call with a name and input. Return a reason to block the call or <code>None</code> to let the next check run. Blocking a named tool leaves other tools, including Bash, available.</p>
      <h2>Add a tool</h2>
      <p>Pass a tool instance to <code>host.add_tool(...)</code>. Define its name, description, Pydantic parameter model and asynchronous <code>run</code> method. The method returns text for the model.</p>
      <Example>{`from pydantic import BaseModel
from sadhan.tools.base import Tool

class Params(BaseModel):
    pass

class ProjectName(Tool):
    name = "project_name"
    description = "Return the project folder name."
    params = Params

    def __init__(self, root):
        self.root = root

    async def run(self, args):
        return self.root.name

def register(host):
    host.add_tool(ProjectName(host.config.working_dir))`}</Example>
      <p>Save this second example as a separate file, <code>project_name.py</code>, in the same plugin directory. Restart with the flag and ask the agent to use the project name tool.</p>
    </Guide>
  );
}
