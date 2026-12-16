import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Send } from "lucide-react";
import { api } from "@/services/api";

const SUGGESTED_QUESTIONS = [
  "Which products are at risk of stockout?",
  "Which products are overstocked?",
  "What should I reorder today?",
  "Which suppliers have the highest procurement exposure?",
  "How much capital is locked in excess inventory?",
  "Which SKUs have unusual demand patterns?",
];

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  aiMode?: string;
  calculatedData?: Record<string, unknown>;
}

export function CopilotPage() {
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatTurn[]>([]);

  const { data: health } = useQuery({
    queryKey: ["ai-health"],
    queryFn: api.getAiHealth,
  });

  const askMut = useMutation({
    mutationFn: (q: string) =>
      api.queryCopilot(
        q,
        messages.map((m) => ({ role: m.role, content: m.content }))
      ),
    onSuccess: (res, q) => {
      setMessages((prev) => [
        ...prev,
        { role: "user", content: q },
        {
          role: "assistant",
          content: String(res.explanation),
          aiMode: String(res.ai_mode),
          calculatedData: res.calculated_data as Record<string, unknown>,
        },
      ]);
      setInput("");
    },
  });

  const handleSend = (q?: string) => {
    const text = (q ?? input).trim();
    if (!text || askMut.isPending) return;
    askMut.mutate(text);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">AI Inventory Copilot</h2>
          <p className="text-sm text-slate-500">
            Ask operational questions grounded in your workspace database. AI cannot approve or execute orders.
          </p>
        </div>
        {health && (
          <span className="badge bg-slate-100 text-slate-700">
            Mode: {String(health.status).replace(/_/g, " ")}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="card flex h-[540px] flex-col lg:col-span-2">
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-xs text-slate-500">
                <Bot className="mb-2 h-8 w-8 text-brand-600" />
                <p className="font-medium text-slate-700">Ask SIGMA about stockouts, overstock, reorders, or suppliers.</p>
                <p className="mt-1">Every answer separates calculated database metrics from AI explanations.</p>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div
                  key={idx}
                  className={`rounded-xl p-3.5 text-xs ${
                    m.role === "user"
                      ? "ml-12 bg-brand-800 text-white"
                      : "mr-8 border border-slate-200 bg-slate-50 text-slate-800"
                  }`}
                >
                  {m.role === "assistant" && (
                    <div className="mb-1.5 flex items-center justify-between text-[11px] font-semibold text-slate-500">
                      <span>SIGMA Copilot ({m.aiMode === "ollama" ? "Ollama LLM" : "Deterministic Analysis"})</span>
                    </div>
                  )}
                  <pre className="whitespace-pre-wrap font-sans leading-relaxed">{m.content}</pre>
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex gap-2 border-t border-slate-200 p-3"
          >
            <input
              className="form-input flex-1 text-xs"
              placeholder="Ask about stockouts, reorder priorities, working capital, or suppliers..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" disabled={askMut.isPending} className="btn-primary text-xs">
              <Send className="h-3.5 w-3.5" />
              {askMut.isPending ? "Analysing..." : "Ask"}
            </button>
          </form>
        </div>

        <div className="card space-y-3 p-5">
          <h3 className="text-sm font-semibold text-slate-900">Suggested Questions</h3>
          <div className="space-y-2">
            {SUGGESTED_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => handleSend(q)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-xs text-slate-700 hover:border-brand-400 hover:bg-brand-50"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
