import React, { useEffect, useRef } from "react";
import { Bot, Loader2 } from "lucide-react";
import { Message } from "@/services/api";
import { ChatInput } from "./ChatInput";
import { MessageBubble } from "./MessageBubble";

interface ChatWindowProps {
  messages: Message[];
  loading: boolean;
  onSendMessage: (message: string, mode: "search" | "research") => void;
  progress?: { step: string; message: string } | null;
}

export const ChatWindow: React.FC<ChatWindowProps> = ({
  messages,
  loading,
  onSendMessage,
  progress,
}) => {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, progress]);

  return (
    <div className="flex-1 flex flex-col h-full bg-zinc-950 overflow-hidden">
      <div className="flex-1 overflow-y-auto scrollbar-thin scrollbar-track-transparent scrollbar-thumb-zinc-800">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center p-8 space-y-5">
            {/* Icon */}
            <div className="relative">
              <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-sky-600 to-violet-700 flex items-center justify-center shadow-2xl shadow-sky-500/20">
                <Bot size={26} className="text-white" />
              </div>
              {/* Ping ring */}
              <span className="absolute inset-0 rounded-2xl ring-1 ring-sky-500/30 animate-ping" />
            </div>

            <div className="space-y-2 max-w-sm">
              <h2 className="text-xl font-semibold text-zinc-200 tracking-tight">
                What would you like to explore?
              </h2>
              <p className="text-sm text-zinc-400 leading-relaxed">
                Ask anything — I search the web, synthesize sources, and give you clear, cited answers.
              </p>
            </div>

            {/* Suggested prompts */}
            <div className="flex flex-col gap-2 w-full max-w-xs mt-2">
              {[
                "Compare Hyderabad and Bangalore property markets",
                "Latest AI research breakthroughs",
                "Best practices for React performance",
              ].map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => onSendMessage(prompt, "search")}
                  className="px-4 py-2 rounded-xl border border-zinc-800 bg-zinc-900 hover:bg-zinc-850 text-xs text-zinc-400 hover:text-zinc-200 transition-all duration-150 text-left cursor-pointer shadow-sm"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex flex-col">
            {messages.map((msg) => {
              if (
                msg.role === "assistant" &&
                !msg.content &&
                (!msg.sources_json || msg.sources_json.length === 0)
              ) {
                return null;
              }
              return <MessageBubble key={msg.id} message={msg} />;
            })}

            {loading && (
              <div className="flex items-center gap-2.5 px-6 py-4 text-xs text-zinc-400">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-sky-500/70" />
                <span className="tracking-wide">
                  {progress?.message ?? "Searching and synthesizing sources…"}
                </span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <ChatInput onSendMessage={onSendMessage} disabled={loading} />
    </div>
  );
};
