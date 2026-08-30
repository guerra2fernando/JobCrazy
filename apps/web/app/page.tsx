"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { jobs as jobsApi } from "@/lib/api";
import {
  ShieldCheck,
  AlertTriangle,
  Search,
  Send,
  FileText,
} from "lucide-react";

type Stats = {
  total: number;
  by_status: Record<string, number>;
  by_source: Record<string, number>;
  discovered_today: number;
};

export default function DashboardPage() {
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    jobsApi.stats().then(setStats).catch(() => {});
  }, []);

  const scored = stats?.by_status?.SCORED ?? 0;
  const submitted = stats?.by_status?.SUBMITTED ?? stats?.by_status?.APPLIED ?? 0;
  const prepared = stats?.by_status?.PREPARED ?? 0;

  return (
    <div className="space-y-8">
      <div className="bg-gradient-to-r from-slate-900 via-slate-900 to-cyan-950/40 p-6 sm:p-8 rounded-2xl border border-slate-800 shadow-xl relative overflow-hidden">
        <div className="absolute top-0 right-0 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl -z-0 pointer-events-none" />
        <div className="relative z-10 space-y-2">
          <h1 className="text-3xl font-extrabold text-white tracking-tight">
            Autonomous Career Operating System
          </h1>
          <p className="text-slate-400 max-w-2xl text-sm leading-relaxed">
            Real-time job discovery, Stage-1 non-fabrication CV tailoring, Stage-2 dual LLM fact-checking validation, and automated browser submissions.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-xl flex items-center space-x-4">
          <div className="p-3 bg-cyan-500/10 text-cyan-400 rounded-lg">
            <Search className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Scored Jobs</div>
            <div className="text-2xl font-bold text-white">{stats ? scored : "—"}</div>
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-xl flex items-center space-x-4">
          <div className="p-3 bg-emerald-500/10 text-emerald-400 rounded-lg">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Prepared</div>
            <div className="text-2xl font-bold text-white">{stats ? prepared : "—"}</div>
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-xl flex items-center space-x-4">
          <div className="p-3 bg-amber-500/10 text-amber-400 rounded-lg">
            <AlertTriangle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Review Queue</div>
            <div className="text-2xl font-bold text-amber-400">
              <Link href="/review" className="hover:text-amber-300">View</Link>
            </div>
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-xl flex items-center space-x-4">
          <div className="p-3 bg-blue-500/10 text-blue-400 rounded-lg">
            <Send className="w-6 h-6" />
          </div>
          <div>
            <div className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Submitted</div>
            <div className="text-2xl font-bold text-white">{stats ? submitted : "—"}</div>
          </div>
        </div>
      </div>

      {stats && Object.keys(stats.by_status).length > 0 && (
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-5">
          <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3">Jobs by Status</h2>
          <div className="flex flex-wrap gap-2">
            {Object.entries(stats.by_status).map(([status, count]) => (
              <div key={status} className="flex items-center gap-1.5 bg-slate-800 rounded-full px-3 py-1 text-xs">
                <span className="text-slate-400">{status}</span>
                <span className="text-white font-bold">{count}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-slate-900/60 border border-slate-800 p-6 rounded-xl space-y-3">
          <div className="flex items-center space-x-2 text-cyan-400 font-semibold">
            <FileText className="w-5 h-5" />
            <h3>1. Non-Fabrication Tailoring</h3>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Reorders and emphasizes candidate profile bullet points without inventing degrees, metrics, dates, or tools.
          </p>
        </div>

        <div className="bg-slate-900/60 border border-slate-800 p-6 rounded-xl space-y-3">
          <div className="flex items-center space-x-2 text-emerald-400 font-semibold">
            <ShieldCheck className="w-5 h-5" />
            <h3>2. Dual-Stage Validator</h3>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Secondary validator LLM verifies claims against ground-truth facts. Hallucinations trigger FAIL and CV regeneration.
          </p>
        </div>

        <div className="bg-slate-900/60 border border-slate-800 p-6 rounded-xl space-y-3">
          <div className="flex items-center space-x-2 text-amber-400 font-semibold">
            <AlertTriangle className="w-5 h-5" />
            <h3>3. "Never Guess" Policy</h3>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Unresolvable portal questions output{" "}
            <code className="text-amber-300 font-mono bg-amber-950/60 px-1 py-0.5 rounded">UNKNOWN_ANSWER</code>{" "}
            and pause into{" "}
            <Link href="/review" className="underline text-amber-400 hover:text-amber-300">/review queue</Link>.
          </p>
        </div>
      </div>
    </div>
  );
}
