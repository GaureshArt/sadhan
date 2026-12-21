"use client";

import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export function CopyButton({ text }: { text: string }) {
  const [message, setMessage] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Copied!");
    } catch {
      setMessage("Select the text to copy manually");
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setMessage(""), 2200);
  }

  return (
    <button className="copy" onClick={copy} aria-label="Copy to clipboard" title="Copy to clipboard">
      {message === "Copied!" ? <Check size={20} /> : <Copy size={19} />}
      <span role="status">{message}</span>
    </button>
  );
}
