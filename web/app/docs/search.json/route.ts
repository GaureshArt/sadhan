import { readFile } from "node:fs/promises";
import path from "node:path";
import ts from "typescript";
import { topics } from "../topics";

export const dynamic = "force-static";

// Extract prose and literal code examples at export time, without indexing
// import paths, component names, metadata or JSX attributes.
async function guideText(slug: string) {
  const file = path.join(process.cwd(), "app/docs", slug, "page.tsx");
  const page = ts.createSourceFile(file, await readFile(file, "utf8"), ts.ScriptTarget.Latest);
  const words: string[] = [];
  function visit(node: ts.Node) {
    if (ts.isJsxText(node)) words.push(node.text);
    if (ts.isJsxExpression(node) && node.expression && ts.isStringLiteralLike(node.expression)) {
      words.push(node.expression.text);
    }
    ts.forEachChild(node, visit);
  }
  visit(page);
  return words.join(" ").replace(/\s+/g, " ").toLowerCase();
}

export async function GET() {
  const entries = await Promise.all(topics.map(async ({ slug }) => [slug, await guideText(slug)]));
  return Response.json(Object.fromEntries(entries));
}
