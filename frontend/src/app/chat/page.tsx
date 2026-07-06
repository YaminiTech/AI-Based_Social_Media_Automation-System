"use client";

import React, { useEffect, useState, useCallback } from "react";
import { AlertCircle, History, X, Clock } from "lucide-react";

import { ChatWindow } from "@/components/ChatWindow";
import { Sidebar } from "@/components/Sidebar";
import { chatApi, Conversation, Message, SearchHistory, WS_URL } from "@/services/api";

interface ApiErrorResponse {
  response?: {
    data?: {
      detail?: string;
    };
  };
}

export default function ChatPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [searchHistory, setSearchHistory] = useState<SearchHistory[]>([]);
  const [showHistoryPanel, setShowHistoryPanel] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // Real-time search progress state
  const [progress, setProgress] = useState<{ step: string; message: string } | null>(null);

  // Change conversation focus and load history
  const handleSelectConversation = useCallback(async (id: number) => {
    setCurrentId(id);
    setLoading(true);
    setError(null);
    setProgress(null);
    try {
      const history = await chatApi.getHistory(id);
      setMessages(history);
    } catch (err) {
      console.error("Failed to load chat history:", err);
      setError("Failed to retrieve chat message history.");
    } finally {
      setLoading(false);
    }
  }, []);

  // Fetch search history logs from backend
  const fetchSearchHistory = useCallback(async () => {
    try {
      const historyData = await chatApi.getSearchHistory();
      setSearchHistory(historyData);
    } catch (err) {
      console.error("Failed to load search history:", err);
    }
  }, []);

  // Fetch all conversations from backend
  const fetchConversations = useCallback(async (autoSelectFirst = false) => {
    try {
      setError(null);
      const data = await chatApi.getConversations();
      setConversations(data);

      // Auto-select first conversation in the list on startup
      if (autoSelectFirst && data.length > 0 && currentId === null) {
        handleSelectConversation(data[0].id);
      }
    } catch (err) {
      console.error("Failed to load conversations:", err);
      setError("Unable to connect to the backend server. Please verify your FastAPI server is running.");
    } finally {
      // Completed loading conversations
    }
  }, [currentId, handleSelectConversation]);

  // Load conversations list and search logs on initial mount
  useEffect(() => {
    fetchConversations(true);
    fetchSearchHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Handle click on New Chat
  const handleCreateNewChat = async () => {
    setLoading(true);
    setError(null);
    setProgress(null);
    try {
      const { conversation_id } = await chatApi.createConversation();
      // Instantly focus the new empty chat and update list
      setCurrentId(conversation_id);
      setMessages([]);
      await fetchConversations(false);
      setCurrentId(conversation_id);
    } catch (err) {
      console.error("Failed to start new chat:", err);
      setError("Failed to create a new chat session.");
    } finally {
      setLoading(false);
    }
  };

  // Delete conversation handler
  const handleDeleteConversation = async (id: number) => {
    setError(null);
    try {
      await chatApi.deleteConversation(id);
      
      // Update conversations list locally
      const remainingConversations = conversations.filter((c) => c.id !== id);
      setConversations(remainingConversations);

      // If we deleted the active conversation, shift focus
      if (currentId === id) {
        if (remainingConversations.length > 0) {
          handleSelectConversation(remainingConversations[0].id);
        } else {
          setCurrentId(null);
          setMessages([]);
        }
      }
      await fetchConversations(false);
    } catch (err) {
      console.error("Failed to delete conversation:", err);
      setError("Failed to delete the conversation session.");
    }
  };

  // HTTP post fallback if WebSocket connection is blocked or unavailable
  const handleSendMessageFallback = async (
    activeId: number,
    text: string,
    assistantMsgId: number,
    mode: "search" | "research"
  ) => {
    setProgress({ step: "summarizing", message: "WebSocket unavailable. Falling back to HTTP..." });
    try {
      const response = await chatApi.sendMessage(activeId, text, mode);
      
      // Update UI stream
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMsgId
            ? {
                ...msg,
                content: response.answer,
                sources_json: response.sources,
                raw_data_id: response.raw_data_id,
                confidence: response.confidence,
                supporting_evidence: response.supporting_evidence,
              }
            : msg
        )
      );
      
      await fetchConversations(false);
      await fetchSearchHistory();
    } catch (err) {
      console.error("HTTP fallback failed:", err);
      const apiErr = err as ApiErrorResponse;
      const details =
        apiErr.response?.data?.detail ||
        "Failed to query server. Please verify server connection.";
      setError(details);
      // Remove temporary placeholder
      setMessages((prev) => prev.filter((m) => m.id !== assistantMsgId));
    } finally {
      setProgress(null);
      setLoading(false);
    }
  };

  // Send prompt handler
  const handleSendMessage = async (text: string, mode: "search" | "research" = "search") => {
    let activeId = currentId;
    setError(null);

    // If there is no active chat session, create one dynamically
    if (!activeId) {
      setLoading(true);
      try {
        const { conversation_id } = await chatApi.createConversation();
        activeId = conversation_id;
        setCurrentId(conversation_id);
        // Optimistic sidebar item insertion
        setConversations((prev) => [
          {
            id: conversation_id,
            title: "New Conversation",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
          ...prev,
        ]);
      } catch (err) {
        console.error("Failed to initialize conversation session:", err);
        setError("Failed to initialize chat session.");
        setLoading(false);
        return;
      }
    }

    // Add optimistic user message to the UI stream
    const tempUserMsg: Message = {
      id: Date.now(),
      conversation_id: activeId,
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };

    // Add empty placeholder assistant message that we will append tokens to
    const assistantMsgId = Date.now() + 1;
    const tempAssistantMsg: Message = {
      id: assistantMsgId,
      conversation_id: activeId,
      role: "assistant",
      content: "",
      created_at: new Date().toISOString(),
      sources_json: [],
    };

    setMessages((prev) => [...prev, tempUserMsg, tempAssistantMsg]);
    setLoading(true);
    setProgress({ step: "searching", message: "Connecting WebSocket..." });

    let socket: WebSocket | null = null;
    try {
      // Connect to WS
      const wsUrl = `${WS_URL}/chat/ws/${activeId}?mode=${mode}`;
      socket = new WebSocket(wsUrl);

      socket.onopen = () => {
        socket?.send(JSON.stringify({ message: text, mode: mode }));
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          if (data.type === "progress") {
            setProgress({ step: data.step, message: data.message });
          } else if (data.type === "token") {
            // Append incoming text token to assistant message
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, content: msg.content + data.token }
                  : msg
              )
            );
          } else if (data.type === "complete") {
            // Finalize sources list and metrics
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      content: data.payload.answer,
                      sources_json: data.payload.sources,
                      raw_data_id: data.payload.raw_data_id,
                      confidence: data.payload.confidence,
                      supporting_evidence: data.payload.supporting_evidence,
                    }
                  : msg
              )
            );
            setProgress(null);
            setLoading(false);
            socket?.close();
            fetchConversations(false);
            fetchSearchHistory();
          } else if (data.type === "error") {
            setError(data.message);
            setProgress(null);
            setLoading(false);
            setMessages((prev) => prev.filter((m) => m.id !== assistantMsgId));
            socket?.close();
          }
        } catch (e) {
          console.error("Failed to parse websocket payload:", e);
        }
      };

      socket.onerror = (err) => {
        console.warn("WebSocket error. Initiating HTTP fallback...", err);
        socket?.close();
        handleSendMessageFallback(activeId!, text, assistantMsgId, mode);
      };

    } catch (err) {
      console.warn("WebSocket initiation exception. Initiating HTTP fallback...", err);
      handleSendMessageFallback(activeId, text, assistantMsgId, mode);
    }
  };

  // Quick timestamp formatter
  const formatTime = (isoString: string) => {
    try {
      const date = new Date(isoString);
      return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    } catch {
      return "";
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100 font-sans">
      {/* Sidebar navigation */}
      <Sidebar
        conversations={conversations}
        currentId={currentId}
        onSelectConversation={handleSelectConversation}
        onCreateNewChat={handleCreateNewChat}
        onDeleteConversation={handleDeleteConversation}
      />

      {/* Main chat window container */}
      <main className="flex-1 flex flex-col min-w-0 relative h-full">
        {/* Workspace Header Bar */}
        <header className="h-16 border-b border-zinc-800 bg-zinc-950 px-6 flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-3">
            <h1 className="text-sm font-semibold text-zinc-200">
              {currentId
                ? conversations.find((c) => c.id === currentId)?.title || "Chat"
                : "Select a Chat"}
            </h1>
          </div>
          <button
            type="button"
            onClick={() => setShowHistoryPanel(!showHistoryPanel)}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border text-xs font-medium transition duration-200 cursor-pointer ${
              showHistoryPanel
                ? "bg-zinc-800 border-zinc-700 text-zinc-100 font-semibold"
                : "bg-transparent border-zinc-800 text-zinc-400 hover:text-zinc-200 hover:bg-zinc-900"
            }`}
          >
            <History size={14} />
            <span>Search Logs</span>
          </button>
        </header>

        {/* Error toast header */}
        {error && (
          <div className="bg-red-50 border-b border-red-200 text-red-800 px-4 py-3 text-sm flex items-center gap-2 transition-all">
            <AlertCircle size={16} className="text-red-600 flex-shrink-0" />
            <span className="flex-1 truncate">{error}</span>
            <button
              type="button"
              onClick={() => {
                fetchConversations(true);
                fetchSearchHistory();
              }}
              className="text-sky-700 hover:text-sky-850 text-xs font-semibold px-2 py-0.5 rounded hover:bg-sky-500/10 mr-2 cursor-pointer"
            >
              Retry
            </button>
            <button
              type="button"
              onClick={() => setError(null)}
              className="text-red-650 hover:text-red-800 text-xs font-semibold px-2 py-0.5 rounded hover:bg-red-500/10 cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        <ChatWindow
          messages={messages}
          loading={loading}
          onSendMessage={handleSendMessage}
          progress={progress}
        />
      </main>

      {/* Search History Collapsible Right Sidebar */}
      {showHistoryPanel && (
        <aside className="w-80 h-full bg-zinc-950 border-l border-zinc-800 flex flex-col flex-shrink-0">
          <div className="p-4 border-b border-zinc-800 flex items-center justify-between">
            <div className="flex items-center gap-2 text-zinc-200 font-semibold text-sm">
              <History size={16} className="text-blue-600" />
              <span>Agent Search Logs</span>
            </div>
            <button
              type="button"
              onClick={() => setShowHistoryPanel(false)}
              className="p-1 text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800 rounded-lg transition duration-150 cursor-pointer"
            >
              <X size={16} />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {searchHistory.length === 0 ? (
              <div className="text-center text-zinc-400 text-xs mt-8 leading-relaxed">
                {"No search queries logged yet. Try asking live questions like \"Latest AI news\" or \"Current BTC valuation\"."}
              </div>
            ) : (
              searchHistory.map((item) => (
                <button
                  key={item.id}
                  onClick={() => handleSendMessage(item.query)}
                  className="group flex flex-col w-full p-3 rounded-lg border border-zinc-800 bg-zinc-900 hover:bg-zinc-850 hover:border-zinc-750 transition duration-200 cursor-pointer text-left shadow-sm"
                >
                  <div className="flex items-center justify-between mb-1 w-full">
                    <span className="text-[10px] font-bold text-blue-600 uppercase font-mono tracking-wider">
                      Live Search
                    </span>
                    <span className="text-[9px] text-zinc-400 flex items-center gap-1 font-mono">
                      <Clock size={8} />
                      {formatTime(item.created_at)}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 group-hover:text-zinc-250 transition duration-150 line-clamp-2 leading-relaxed">
                    {item.query}
                  </p>
                </button>
              ))
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
