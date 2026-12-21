"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { BookOpen, ChevronDown, Search } from "lucide-react";
import { href, topics, type Topic } from "./topics";

export function Sidebar({ current }: { current: Topic["slug"] }) {
  const [filter, setFilter] = useState("");
  const [expanded, setExpanded] = useState(false);
  const search = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function focusFilter(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey ||
          event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      setExpanded(true);
      // Give the narrow layout a frame to reveal the input before focusing it.
      requestAnimationFrame(() => {
        search.current?.focus();
        search.current?.select();
      });
    }
    window.addEventListener("keydown", focusFilter);
    return () => window.removeEventListener("keydown", focusFilter);
  }, []);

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
          <input ref={search} aria-keyshortcuts="Control+k Meta+k" aria-label="Filter topics" placeholder="Filter topics" type="search"
            value={filter} onChange={e => setFilter(e.target.value)} />
          <kbd aria-hidden="true">Ctrl K</kbd>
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
