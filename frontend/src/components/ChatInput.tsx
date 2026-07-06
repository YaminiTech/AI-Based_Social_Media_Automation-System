"use client";
import React, { useState, useRef, useEffect } from "react";
import { ArrowUp, Zap, Search } from "lucide-react";

interface ChatInputProps {
  onSendMessage: (message: string, mode: "search" | "research") => void;
  disabled: boolean;
}

export const ChatInput: React.FC<ChatInputProps> = ({ onSendMessage, disabled }) => {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<"search" | "research">("search");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`;
  }, [text]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (text.trim() === "" || disabled) return;
    onSendMessage(text.trim(), mode);
    setText("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="relative px-4 pb-5 pt-4 bg-zinc-950 border-t border-zinc-800">
      {/* Subtle top glow line */}
      <div className="absolute top-0 left-1/2 -translate-x-1/2 w-48 h-px bg-gradient-to-r from-transparent via-zinc-800 to-transparent" />

      {/* Mode toggle */}
      <div className="flex justify-center mb-4">
        <div className="inline-flex items-center gap-0.5 p-1 rounded-full bg-zinc-900 border border-zinc-800 shadow-inner">
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              setMode("search");
              if (text.trim() !== "") {
                onSendMessage(text.trim(), "search");
                setText("");
                if (textareaRef.current) textareaRef.current.style.height = "auto";
              }
            }}
            className={`flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-all duration-250 cursor-pointer ${mode === "search"
                ? "bg-zinc-800 text-zinc-100 border border-zinc-700 shadow-sm font-bold scale-[1.02]"
                : "text-zinc-400 hover:text-zinc-200 border border-transparent"
              }`}
          >
            <Search size={11.5} className={mode === "search" ? "text-sky-600" : "text-zinc-400"} />
            Search
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              setMode("research");
              if (text.trim() !== "") {
                onSendMessage(text.trim(), "research");
                setText("");
                if (textareaRef.current) textareaRef.current.style.height = "auto";
              }
            }}
            className={`flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-all duration-250 cursor-pointer ${mode === "research"
                ? "bg-zinc-800 text-zinc-100 border border-zinc-700 shadow-sm font-bold scale-[1.02]"
                : "text-zinc-400 hover:text-zinc-200 border border-transparent"
              }`}
          >
            <Zap
              size={11.5}
              className={`${mode === "research" ? "text-violet-600" : "text-zinc-400"} ${!disabled && mode === "research" ? "animate-pulse" : ""
                }`}
            />
            Deep Research
          </button>
        </div>
      </div>

      {/* Input */}
      <div className="max-w-3xl mx-auto relative">
        <div
          className={`relative rounded-2xl transition-all duration-200 shadow-lg border ${
            mode === "research"
              ? "border-violet-400/80 shadow-violet-500/[0.02] focus-within:ring-2 focus-within:ring-violet-500/10"
              : "border-zinc-800 focus-within:border-zinc-750"
          }`}
        >
          <textarea
            ref={textareaRef}
            rows={1}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              mode === "research"
                ? "Ask a deep research question..."
                : "Ask anything..."
            }
            disabled={disabled}
            className="w-full pl-5 pr-14 py-4 bg-zinc-900 text-zinc-100 placeholder-zinc-500 rounded-2xl outline-none resize-none overflow-y-auto text-sm leading-relaxed transition-all duration-200 focus:bg-zinc-900 border-0"
            style={{ maxHeight: "180px" }}
          />
          <button
            type="button"
            onClick={() => handleSubmit()}
            disabled={disabled || !text.trim()}
            className={`absolute right-3 bottom-3 p-1.5 rounded-xl transition-all duration-200 active:scale-95 ${text.trim() && !disabled
                ? mode === "research"
                  ? "bg-violet-600 hover:bg-violet-500 text-white shadow-md shadow-violet-500/20"
                  : "bg-sky-600 hover:bg-sky-500 text-white shadow-md shadow-sky-500/20"
                : "bg-zinc-800 text-zinc-650 cursor-not-allowed"
              }`}
          >
            <ArrowUp size={15} />
          </button>
        </div>

        <p className="text-center text-[10px] text-zinc-400 mt-2 tracking-wide font-medium">
          AI responses may contain errors. Verify important information.
        </p>
      </div>
    </div>
  );
};
