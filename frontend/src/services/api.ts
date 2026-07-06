import axios from "axios";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
export const WS_URL = API_URL.replace(/^http/, "ws");

export const api = axios.create({
  baseURL: API_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

export interface Message {
  id: number;
  conversation_id: number;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
  sources_json?: { title: string; url: string; description: string; source_score?: number }[];
  raw_data_id?: number;
  confidence?: number;
  supporting_evidence?: string[];
  mode?: "search" | "research";
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface SearchHistory {
  id: number;
  query: string;
  created_at: string;
}

export interface ChatResponse {
  answer: string;
  sources: { title: string; url: string; description: string; source_score?: number }[];
  raw_data: Record<string, unknown>;
  raw_data_id?: number;
  confidence?: number;
  supporting_evidence?: string[];
}

export const chatApi = {
  /**
   * Starts a new chat session.
   */
  createConversation: async (): Promise<{ conversation_id: number }> => {
    const response = await api.post<{ conversation_id: number }>("/chat/new");
    return response.data;
  },

  /**
   * Submits a user prompt and returns the assistant's reply.
   */
  sendMessage: async (
    conversationId: number,
    message: string,
    mode: "search" | "research" = "search"
  ): Promise<ChatResponse> => {
    const response = await api.post<ChatResponse>("/chat", {
      conversation_id: conversationId,
      message,
      mode,
    });
    return response.data;
  },

  /**
   * Loads message history for a conversation.
   */
  getHistory: async (conversationId: number): Promise<Message[]> => {
    const response = await api.get<Message[]>(`/chat/history/${conversationId}`);
    return response.data;
  },

  /**
   * Loads all conversation contexts.
   */
  getConversations: async (): Promise<Conversation[]> => {
    const response = await api.get<Conversation[]>("/chat/conversations");
    return response.data;
  },

  /**
   * Loads user search logs.
   */
  getSearchHistory: async (): Promise<SearchHistory[]> => {
    const response = await api.get<SearchHistory[]>("/chat/search-history");
    return response.data;
  },

  /**
   * Deletes a conversation by its ID.
   */
  deleteConversation: async (conversationId: number): Promise<void> => {
    await api.delete(`/chat/conversations/${conversationId}`);
  },
};
