"use client";

import { useState } from "react";
import Link from "next/link";
import { BookOpen, ChevronDown, Search } from "lucide-react";
import { href, topics, type Topic } from "./topics";

export function Sidebar({ current }: { current: Topic["slug"] }) {
  const [filter, setFilter] = useState("");
  const [expanded, setExpanded] = useState(false);
  const visible = topics.filter(({ title, keywords }) =>
    filter.trim().toLowerCase().split(/\s+/).every(word =>
      (title + " " + keywords).toLowerCase().includes(word)
    )
  );

  return (
    <aside className="sidebar">
      <button className="topics-toggle" aria-expanded={expanded} aria-controls="topics"
        onClick={() => setExpanded(!expanded)}>
        <BookOpen size={19} /> Documentation <ChevronDown size={20} />
      </button>
      <div id="topics" className={expanded ? "expanded" : ""}>
        <label>
          <Search size={18} />
          <input aria-label="Filter topics" placeholder="Filter topics..." type="search"
            value={filter} onChange={e => setFilter(e.target.value)} />
        </label>
        <nav aria-label="Documentation">
          {visible.map((topic, index) => (
            <div key={topic.slug}>
              {visible[index - 1]?.group !== topic.group && <div className="group">{topic.group}</div>}
              <Link href={href(topic)} aria-current={current === topic.slug ? "page" : undefined}
                onClick={() => setExpanded(false)}>
                {topic.title}
              </Link>
            </div>
          ))}
          {!visible.length && <p role="status">No matching topics. <button onClick={() => setFilter("")}>Clear filter</button></p>}
        </nav>
      </div>
    </aside>
  );
}
