import { pageMetadata } from "@/app/site";
import { Example, Guide } from "../guide";

export const metadata = pageMetadata(
  "/docs/skills/",
  "Project skills · Sadhan Docs",
  "Create a reusable Sadhan skill in SKILL.md and invoke it as a slash command. Includes a code review example and skill discovery rules.",
);

export default function Skills() {
  return (
    <Guide slug="skills">
      <p>A skill is a reusable set of Markdown instructions. Give it a folder in your project and the folder name becomes a slash command.</p>
      <h2>1. Create the directory</h2>
      <p>From the project root, make a folder for a skill called <code>review</code>.</p>
      <Example>mkdir -p .sadhan/skills/review</Example>
      <h2>2. Write the instructions</h2>
      <p>Save the following text in <code>.sadhan/skills/review/SKILL.md</code>. The optional description tells the model when the skill is useful.</p>
      <Example>{`---
description: Review the working-tree diff for regressions.
---
Read the working-tree diff. For each likely regression,
name the affected file, describe the user-visible effect
and suggest a focused test. Leave the files unchanged.`}</Example>
      <h2>3. Try the command</h2>
      <p>Restart Sadhan to refresh the model’s catalog. Type <code>/skills</code> to preview the instructions, or call the skill directly with an optional request.</p>
      <Example>/review Focus on error handling</Example>
      <h2>Discovery rules</h2>
      <ul>
        <li>Use 1–64 lowercase letters, digits or hyphens. Start with a letter or digit. Built-in names such as <code>models</code> and <code>exit</code> are reserved.</li>
        <li>Use a regular UTF-8 file up to 16 KiB. Keep the name <code>SKILL.md</code> uppercase and avoid links to another file.</li>
        <li>Keep the description on one line with 1–200 printable characters. Sadhan advertises up to 32 described skills in alphabetical order at startup. You can still invoke skills without descriptions manually.</li>
      </ul>
    </Guide>
  );
}
