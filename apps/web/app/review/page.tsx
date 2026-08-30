"use client";

import { useEffect, useState } from "react";
import { review as reviewApi } from "@/lib/api";
import { HelpCircle, CheckCircle2, AlertCircle, ArrowRight, Save, ShieldAlert } from "lucide-react";

interface ReviewItem {
  id: string;
  company?: string | null;
  job_title?: string | null;
  question_text: string;
  field_type?: string | null;
  created_at?: string | null;
}

export default function ReviewQueuePage() {
  const [items, setItems] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [remember, setRemember] = useState<Record<string, boolean>>({});
  const [submitting, setSubmitting] = useState<Record<string, boolean>>({});

  useEffect(() => {
    reviewApi.list()
      .then(data => {
        const list = data as ReviewItem[];
        setItems(list);
        const rem: Record<string, boolean> = {};
        list.forEach(i => { rem[i.id] = true; });
        setRemember(rem);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function handleResolve(id: string) {
    const answer = answers[id];
    if (!answer) return;
    setSubmitting(prev => ({ ...prev, [id]: true }));
    try {
      await reviewApi.resolve(id, answer, remember[id] ?? true);
      setItems(prev => prev.filter(i => i.id !== id));
    } catch {}
    setSubmitting(prev => ({ ...prev, [id]: false }));
  }

  async function handleSkip(id: string) {
    setSubmitting(prev => ({ ...prev, [id]: true }));
    try {
      await reviewApi.skip(id);
      setItems(prev => prev.filter(i => i.id !== id));
    } catch {}
    setSubmitting(prev => ({ ...prev, [id]: false }));
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center space-x-3">
            <HelpCircle className="w-7 h-7 text-amber-400" />
            <span>User Review Queue</span>
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Questions flagged with{" "}
            <code className="text-amber-300 font-mono bg-amber-950/60 px-1.5 py-0.5 rounded">UNKNOWN_ANSWER</code>{" "}
            under the "Never Guess" policy.
          </p>
        </div>
        <div className="px-3 py-1 bg-amber-500/10 border border-amber-500/30 rounded-full text-xs font-semibold text-amber-400 flex items-center space-x-1.5">
          <ShieldAlert className="w-4 h-4" />
          <span>{loading ? "…" : items.length} Pending Review</span>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[...Array(2)].map((_, i) => (
            <div key={i} className="bg-slate-900 border border-slate-800 rounded-xl h-40 animate-pulse" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-12 text-center space-y-3">
          <CheckCircle2 className="w-12 h-12 text-emerald-400 mx-auto" />
          <h3 className="text-lg font-bold text-white">All Review Items Resolved</h3>
          <p className="text-slate-400 text-sm">
            No pending questions. The browser agent is running autonomously.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map(item => (
            <div key={item.id} className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-xl p-6 space-y-4 transition-all">
              <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                <div>
                  <span className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">{item.company ?? "—"}</span>
                  <h3 className="text-base font-bold text-white">{item.job_title ?? "Application Question"}</h3>
                </div>
                {item.created_at && (
                  <span className="text-xs text-slate-500 font-mono">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                )}
              </div>

              <div className="bg-slate-950/70 p-4 rounded-lg border border-slate-800/80 space-y-2">
                <div className="text-xs font-medium text-amber-400 uppercase tracking-wider flex items-center space-x-1.5">
                  <AlertCircle className="w-3.5 h-3.5" />
                  <span>Flagged Application Question</span>
                </div>
                <p className="text-sm font-semibold text-slate-200">{item.question_text}</p>
                {item.field_type && <div className="text-xs text-slate-500">Field Type: {item.field_type}</div>}
              </div>

              <div className="space-y-3">
                <label className="block text-xs font-medium text-slate-300">Provide Ground-Truth Answer</label>
                <input
                  type="text"
                  placeholder="Enter explicit answer..."
                  value={answers[item.id] ?? ""}
                  onChange={e => setAnswers(prev => ({ ...prev, [item.id]: e.target.value }))}
                  className="w-full bg-slate-950 border border-slate-800 rounded-lg px-4 py-2.5 text-sm text-slate-100 placeholder-slate-600 focus:outline-none focus:border-cyan-500"
                />

                <div className="flex items-center justify-between pt-2 flex-wrap gap-3">
                  <label className="flex items-center space-x-2 text-xs text-slate-400 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={remember[item.id] ?? true}
                      onChange={e => setRemember(prev => ({ ...prev, [item.id]: e.target.checked }))}
                      className="rounded border-slate-800 bg-slate-950 text-cyan-500 focus:ring-cyan-500"
                    />
                    <span>Save answer into verified Candidate Profile</span>
                  </label>

                  <div className="flex gap-2">
                    <button
                      onClick={() => handleSkip(item.id)}
                      disabled={submitting[item.id]}
                      className="px-3 py-2 text-xs text-slate-400 hover:text-slate-200 border border-slate-700 rounded-lg disabled:opacity-40"
                    >
                      Skip
                    </button>
                    <button
                      onClick={() => handleResolve(item.id)}
                      disabled={!answers[item.id] || submitting[item.id]}
                      className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white font-medium text-xs rounded-lg shadow-md disabled:opacity-40 disabled:cursor-not-allowed flex items-center space-x-1.5 transition-all"
                    >
                      <Save className="w-4 h-4" />
                      <span>{submitting[item.id] ? "Submitting…" : "Submit & Resume"}</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
