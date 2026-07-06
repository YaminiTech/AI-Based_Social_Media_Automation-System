import React from "react";
import { Bot, Download } from "lucide-react";
import { Message, API_URL } from "@/services/api";

interface MessageBubbleProps {
  message: Message;
}

interface CopyButtonProps {
  text: string;
}

const CopyButton: React.FC<CopyButtonProps> = ({ text }) => {
  const [copied, setCopied] = React.useState(false);
  
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error("Failed to copy text:", err);
    }
  };
  
  return (
    <button
      type="button"
      onClick={handleCopy}
      className="px-2 py-0.5 rounded text-[10px] uppercase font-bold tracking-wider transition-all duration-150 cursor-pointer bg-zinc-800 border border-zinc-700 text-zinc-400 hover:text-zinc-100 hover:bg-zinc-750 shadow-sm"
    >
      {copied ? "Copied!" : "Copy"}
    </button>
  );
};

const highlightJson = (codeStr: string) => {
  try {
    const obj = JSON.parse(codeStr);
    const pretty = JSON.stringify(obj, null, 2);
    
    // Split by JSON structural components (strings, numbers, booleans, symbols, null)
    const parts = pretty.split(/(".*?"|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?|true|false|null|[{}[\]:,])/g);
    
    return (
      <code className="block whitespace-pre overflow-x-auto text-[13px] leading-relaxed">
        {parts.map((part, idx) => {
          if (part.startsWith('"') && part.endsWith('"')) {
            // Check if it is a key or value
            const isKey = pretty.indexOf(part + ":") !== -1;
            if (isKey) {
              return <span key={idx} className="text-zinc-300 font-semibold">{part}</span>; // Muted zinc for keys
            }
            return <span key={idx} className="text-emerald-400">{part}</span>; // Emerald for string values
          }
          if (/^(true|false)$/.test(part)) {
            return <span key={idx} className="text-violet-400 font-semibold">{part}</span>; // Violet for booleans
          }
          if (/^\d+/.test(part)) {
            return <span key={idx} className="text-amber-400">{part}</span>; // Amber for numbers
          }
          if (part === "null") {
            return <span key={idx} className="text-zinc-550 font-semibold">{part}</span>; // Muted grey for null
          }
          return <span key={idx} className="text-zinc-600">{part}</span>; // Muted border grey for structural tokens
        })}
      </code>
    );
  } catch {
    return <code className="block whitespace-pre overflow-x-auto text-zinc-300">{codeStr}</code>;
  }
};

export const MessageBubble: React.FC<MessageBubbleProps> = ({ message }) => {
  const isUser = message.role === "user";

  const getHostname = (urlStr: string) => {
    try {
      if (!urlStr) return "";
      return new URL(urlStr).hostname;
    } catch {
      return urlStr || "";
    }
  };

  interface SourceItem {
    title: string;
    url: string;
    description: string;
    source_score?: number;
  }

  const getSources = (sources: unknown): SourceItem[] => {
    if (!sources) return [];
    if (Array.isArray(sources)) return sources as SourceItem[];
    if (typeof sources === "string") {
      try {
        const parsed = JSON.parse(sources);
        if (Array.isArray(parsed)) return parsed as SourceItem[];
      } catch {
        return [];
      }
    }
    return [];
  };

  const getEvidence = (evidence: unknown): string[] => {
    if (!evidence) return [];
    if (Array.isArray(evidence)) return evidence as string[];
    if (typeof evidence === "string") {
      try {
        const parsed = JSON.parse(evidence);
        if (Array.isArray(parsed)) return parsed as string[];
      } catch {
        return [evidence];
      }
    }
    return [];
  };

  const sourcesList = getSources(message.sources_json);
  const evidenceList = getEvidence(message.supporting_evidence);

  const parseCitations = (text: string) => {
    if (!sourcesList || sourcesList.length === 0) return text;
    
    const parts = text.split(/(\[\d+\])/g);
    return parts.map((part, idx) => {
      const match = part.match(/^\[(\d+)\]$/);
      if (match) {
        const sourceIndex = parseInt(match[1], 10) - 1;
        if (sourceIndex >= 0 && sourceIndex < sourcesList.length) {
          const source = sourcesList[sourceIndex];
          return (
            <a
              key={idx}
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center font-bold text-[10px] text-sky-700 hover:text-sky-850 bg-sky-500/5 hover:bg-sky-500/10 border border-sky-500/25 px-1.5 py-0.5 mx-0.5 rounded-md transition duration-150 align-baseline cursor-pointer"
              title={source.title}
            >
              {match[1]}
            </a>
          );
        }
      }
      return part;
    });
  };

  const renderFormattedContent = (content: string) => {
    const blocks = content.split(/(```[\s\S]*?```)/g);
    return blocks.map((block, index) => {
      if (block.startsWith("```") && block.endsWith("```")) {
        const lines = block.slice(3, -3).trim().split("\n");
        let language = "code";
        let code = lines.join("\n");

        if (lines[0] && !lines[0].includes(" ") && lines[0].length < 15) {
          language = lines[0];
          code = lines.slice(1).join("\n");
        }

        return (
          <div
            key={index}
            className="my-3 font-mono text-xs rounded-xl overflow-hidden border border-zinc-800 bg-zinc-900 w-full"
          >
            <div className="flex items-center justify-between px-4 py-2 bg-zinc-950 border-b border-zinc-850">
              <span className="text-[10px] uppercase tracking-widest text-zinc-500 font-bold font-mono">
                {language}
              </span>
              <CopyButton text={code} />
            </div>
            <pre className="p-4 overflow-x-auto whitespace-pre text-zinc-250 leading-relaxed bg-zinc-900">
              {language === "json" ? highlightJson(code) : <code>{code}</code>}
            </pre>
          </div>
        );
      }

      const inlineParts = block.split(/(`[^`\n]+`)/g);
      return (
        <div key={index} className="whitespace-pre-wrap leading-[1.75] text-sm space-y-1">
          {inlineParts.map((part, pIdx) => {
            if (part.startsWith("`") && part.endsWith("`")) {
              return (
                <code
                  key={pIdx}
                  className="px-1.5 py-0.5 font-mono text-xs bg-zinc-800 text-sky-400 rounded border border-zinc-750"
                >
                  {part.slice(1, -1)}
                </code>
              );
            }
            return <React.Fragment key={pIdx}>{parseCitations(part)}</React.Fragment>;
          })}
        </div>
      );
    });
  };

  if (isUser) {
    return (
      <div className="flex justify-end px-6 py-3">
        <div className="max-w-[75%] flex flex-col items-end gap-1">
          <div className="px-4 py-2.5 bg-zinc-900 border border-zinc-800 rounded-2xl rounded-br-md text-zinc-100 text-sm leading-relaxed">
            {renderFormattedContent(message.content)}
          </div>
          <span className="text-[10px] text-zinc-400 tracking-wide pr-1">You</span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex gap-3 px-6 py-5 border-b border-zinc-800/80 bg-zinc-900/10">
      {/* AI avatar */}
      <div className="flex-shrink-0 mt-0.5">
        <div className="w-7 h-7 rounded-full bg-gradient-to-br from-sky-500 to-violet-600 flex items-center justify-center shadow-lg shadow-sky-500/10">
          <Bot size={13} className="text-white" />
        </div>
      </div>

      <div className="flex-1 min-w-0 space-y-3">
        <span className="text-[10px] font-semibold uppercase tracking-widest text-zinc-400">
          Assistant
        </span>

        <div className="text-zinc-100 space-y-2">
          {renderFormattedContent(message.content)}
        </div>

        {/* Confidence indicators and Supporting Evidence blocks */}
        {((message.confidence !== undefined && message.confidence !== null) || 
          (evidenceList.length > 0)) && (
          <div className="mt-3 pt-3 border-t border-zinc-800 space-y-3">
            {message.confidence !== undefined && message.confidence !== null && (
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                  Confidence Score:
                </span>
                <span
                  className={`text-xs font-bold font-mono px-2 py-0.5 rounded-full ${
                    message.confidence >= 80
                      ? "bg-green-500/10 text-green-700 border border-green-500/20"
                      : message.confidence >= 50
                      ? "bg-amber-500/10 text-amber-700 border border-amber-500/20"
                      : "bg-red-500/10 text-red-700 border border-red-500/20"
                  }`}
                >
                  {message.confidence}%
                </span>
              </div>
            )}
            
            {evidenceList.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 block">
                  Supporting Evidence
                </span>
                <ul className="list-disc pl-4 space-y-1">
                  {evidenceList.map((evidence, idx) => (
                    <li key={idx} className="text-xs text-zinc-300 leading-relaxed">
                      {evidence}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* Sources block at the bottom of response */}
        {sourcesList.length > 0 && (
          <div className="pt-3 border-t border-zinc-800 space-y-1.5">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 block">
              Sources
            </span>
            <div className="flex flex-wrap gap-2">
              {sourcesList.map((src, idx) => (
                <a
                  key={idx}
                  href={src.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex flex-col p-2.5 rounded-xl border border-zinc-800 bg-zinc-900 hover:bg-zinc-850 transition duration-150 max-w-[200px] text-left group shadow-sm"
                >
                  <span className="text-xs font-medium text-zinc-300 group-hover:text-zinc-100 truncate">
                    {src.title}
                  </span>
                  <span className="text-[9px] text-zinc-400 truncate mt-0.5 font-mono">
                    {getHostname(src.url)}
                  </span>
                </a>
              ))}
            </div>
          </div>
        )}

        {message.raw_data_id && (
          <div className="pt-1">
            <a
              href={`${API_URL}/export/json/${message.raw_data_id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-zinc-850 bg-zinc-900 hover:bg-zinc-800 text-xs font-medium text-zinc-300 hover:text-zinc-100 transition-all duration-150 cursor-pointer shadow-sm"
            >
              <Download size={12} />
              <span>Export JSON</span>
            </a>
          </div>
        )}
      </div>
    </div>
  );
};

