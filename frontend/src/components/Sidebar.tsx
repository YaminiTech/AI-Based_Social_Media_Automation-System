import React from "react";
import { MessageSquare, Plus, Bot, Calendar, Trash } from "lucide-react";
import { Conversation } from "@/services/api";

interface SidebarProps {
  conversations: Conversation[];
  currentId: number | null;
  onSelectConversation: (id: number) => void;
  onCreateNewChat: () => void;
  onDeleteConversation: (id: number) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  conversations,
  currentId,
  onSelectConversation,
  onCreateNewChat,
  onDeleteConversation,
}) => {
  return (
    <aside className="w-64 flex flex-col bg-zinc-950/80 backdrop-blur-md border-r border-zinc-800 h-full">
      {/* Logo / Header */}
      <div className="flex items-center gap-2.5 px-5 py-4.5 border-b border-zinc-800">
        <div className="w-7.5 h-7.5 rounded-xl bg-gradient-to-br from-sky-500 via-indigo-500 to-violet-600 flex items-center justify-center shadow-md shadow-indigo-500/20">
          <Bot size={15} className="text-white" />
        </div>
        <div className="flex flex-col">
          <span className="font-bold text-sm tracking-tight bg-gradient-to-r from-zinc-100 to-zinc-300 bg-clip-text text-transparent">
            Research AI
          </span>
          <span className="text-[9px] text-indigo-600 font-bold uppercase tracking-widest -mt-0.5">
            Pro Engine
          </span>
        </div>
      </div>

      {/* New Chat button */}
      <div className="px-4 pt-4 pb-2">
        <button
          onClick={onCreateNewChat}
          className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl border border-zinc-800 bg-zinc-900 hover:bg-zinc-850 text-xs font-semibold text-zinc-300 hover:text-zinc-100 transition-all duration-200 cursor-pointer shadow-sm hover:shadow active:scale-[0.98]"
        >
          <Plus size={14} className="text-indigo-500 transition-transform duration-200 group-hover:rotate-90" />
          New conversation
        </button>
      </div>

      {/* Conversation list */}
      <div className="flex-1 overflow-y-auto px-3 py-2 space-y-1">
        {conversations.length === 0 ? (
          <div className="px-3 py-8 text-center">
            <MessageSquare size={20} className="text-zinc-300 mx-auto mb-2.5" />
            <p className="text-[11px] text-zinc-400 font-medium">No conversations yet</p>
          </div>
        ) : (
          conversations.map((conv) => {
            const isActive = conv.id === currentId;
            return (
              <div
                key={conv.id}
                className={`relative w-full flex items-center justify-between rounded-xl transition-all duration-200 group/item overflow-hidden ${isActive
                  ? "bg-zinc-900 border border-zinc-800 shadow-sm"
                  : "hover:bg-zinc-900/40 border border-transparent"
                  }`}
              >
                {/* Active left indicator bar */}
                {isActive && (
                  <div className="absolute left-0 top-0 bottom-0 w-[3px] bg-gradient-to-b from-sky-500 to-indigo-600 rounded-r" />
                )}
                
                <button
                  onClick={() => onSelectConversation(conv.id)}
                  className={`flex-1 text-left px-3.5 py-3 cursor-pointer min-w-0 ${
                    isActive ? "pl-4" : ""
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    <MessageSquare
                      size={13.5}
                      className={`mt-0.5 flex-shrink-0 transition-colors duration-150 ${isActive ? "text-indigo-600" : "text-zinc-400 group-hover/item:text-zinc-550"
                        }`}
                    />
                    <div className="min-w-0 flex-1">
                      <p
                        className={`text-xs font-semibold truncate leading-snug transition-colors duration-150 ${isActive ? "text-zinc-100" : "text-zinc-400 group-hover/item:text-zinc-200"
                          }`}
                      >
                        {conv.title ?? "Untitled conversation"}
                      </p>
                      {conv.created_at && (
                        <div className="flex items-center gap-1 mt-1">
                          <Calendar size={9} className="text-zinc-400" />
                          <span className="text-[10px] text-zinc-400 truncate font-medium">
                            {new Date(conv.created_at).toLocaleDateString(undefined, {
                              month: "short",
                              day: "numeric",
                            })}
                          </span>
                        </div>
                      )}
                    </div>
                  </div>
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteConversation(conv.id);
                  }}
                  className="mr-2 p-1.5 rounded-lg text-zinc-500 hover:text-red-500 hover:bg-red-500/10 opacity-0 group-hover/item:opacity-100 transition-all duration-150 cursor-pointer flex-shrink-0"
                  title="Delete conversation"
                >
                  <Trash size={12} />
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Footer */}
      <div className="px-4 py-3 border-t border-zinc-800">
        <p className="text-[10px] text-zinc-400 tracking-wide text-center">
          Powered by real-time web search
        </p>
      </div>
    </aside>
  );
};
