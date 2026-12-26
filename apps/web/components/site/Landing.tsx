"use client";
import Link from "next/link";
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { ArrowRight, BookCheck, FileSearch, Route, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { useRef } from "react";
import AgentCard from "./AgentCard";
import Reveal from "./Reveal";
import SceneLayer from "./SceneLayer";
import type { Agent } from "@/lib/agents";

const STEPS = [
  { icon: Sparkles, title: "Agents propose", text: "They match, accrue and flag. They can only submit proposals." },
  { icon: ShieldCheck, title: "The gate decides", text: "Fixed rules, no AI. Approve, escalate or block." },
  { icon: UserCheck, title: "People handle the rest", text: "Escalated items wait in a queue with the evidence beside them." },
];

const PROMISES = [
  { icon: Route, title: "Every step traced", text: "Replay any close, or fork it from any step." },
  { icon: FileSearch, title: "Documents can't give orders", text: "Instructions inside emails and PDFs are never auto-approved." },
  { icon: BookCheck, title: "Sandbox ledger", text: "No bank connection. No real money moves." },
];

export default function Landing({ agents, agentsUnavailable = false }: { agents: Agent[]; agentsUnavailable?: boolean }) {
  const reduced = useReducedMotion();
  const hero = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: hero, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], reduced ? [0, 0] : [0, -120]);
  const fade = useTransform(scrollYProgress, [0, 0.8], [1, 0]);

  return (
    <>
      <SceneLayer />
      <div className="relative z-10">
        <section ref={hero} className="relative flex min-h-screen items-center justify-center px-6">
          <motion.div style={{ y, opacity: fade }} className="mx-auto w-full max-w-5xl pt-24 text-center">
            <p className="font-pixel text-xs uppercase tracking-[0.3em] text-accent">Month-end close</p>
            <h1 className="mx-auto mt-6 max-w-4xl font-hero text-6xl leading-[0.95] text-paper sm:text-8xl">
              Agents propose.<br /><em className="text-accent">The gate</em> countersigns.
            </h1>
            <p className="mx-auto mt-7 max-w-xl font-sub text-lg text-muted">Nothing is booked or paid until a rule-based gate approves it.</p>
            <div className="mt-10 flex flex-wrap justify-center gap-3">
              <Link href="/login" className="group inline-flex items-center gap-2 rounded-xl bg-accent px-6 py-3.5 font-sub font-medium text-ink transition-transform hover:-translate-y-0.5">
                Open dashboard <ArrowRight size={18} className="transition-transform group-hover:translate-x-1" />
              </Link>
              <Link href="/agents" className="inline-flex items-center rounded-xl border border-line bg-white px-6 py-3.5 font-sub text-paper backdrop-blur transition-colors hover:border-paper/40">
                Browse agents
              </Link>
            </div>
          </motion.div>
          <p className="absolute bottom-8 left-1/2 -translate-x-1/2 font-sub text-xs text-muted">Scroll</p>
        </section>

        <section id="how" className="mx-auto max-w-7xl scroll-mt-24 px-6 py-32">
          <Reveal><h2 className="font-hero text-5xl text-paper sm:text-6xl">How it works</h2></Reveal>
          <div className="mt-14 grid gap-5 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <Reveal key={s.title} delay={i * 0.1}>
                <div className="h-full rounded-2xl border border-line bg-white/80 p-7 backdrop-blur-md transition-transform duration-300 depth-card hover:-translate-y-1.5">
                  <span className="grid size-12 place-items-center rounded-xl border border-line bg-ink-3 text-accent"><s.icon size={24} strokeWidth={1.6} /></span>
                  <p className="mt-6 font-num text-sm text-muted">0{i + 1}</p>
                  <h3 className="mt-1 font-display text-2xl font-semibold text-paper">{s.title}</h3>
                  <p className="mt-2 font-sub text-muted">{s.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-6 py-24">
          <Reveal className="flex flex-wrap items-end justify-between gap-4">
            <h2 className="font-hero text-5xl text-paper sm:text-6xl">Agent marketplace</h2>
            <Link href="/agents" className="inline-flex items-center gap-2 font-sub text-accent hover:underline">See all agents <ArrowRight size={16} /></Link>
          </Reveal>
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {agentsUnavailable && <p className="rounded-2xl border border-line bg-white/80 p-6 font-sub text-muted sm:col-span-2 lg:col-span-4">The agent list could not be loaded. The service may be waking up. Refresh in a moment.</p>}
            {agents.map((a, i) => <AgentCard key={a.id} agent={a} index={i} />)}
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-6 py-32">
          <div className="grid gap-5 md:grid-cols-3">
            {PROMISES.map((s, i) => (
              <Reveal key={s.title} delay={i * 0.1}>
                <div className="h-full rounded-2xl border border-line bg-white/80 p-7 backdrop-blur-md transition-transform duration-300 depth-card hover:-translate-y-1.5">
                  <span className="grid size-12 place-items-center rounded-xl border border-line bg-ink-3 text-accent-2"><s.icon size={24} strokeWidth={1.6} /></span>
                  <h3 className="mt-6 font-display text-xl font-semibold text-paper">{s.title}</h3>
                  <p className="mt-2 font-sub text-muted">{s.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal className="mt-28 text-center">
            <h2 className="font-hero text-5xl text-paper sm:text-7xl">Run a close.</h2>
            <Link href="/login" className="mt-8 inline-flex items-center gap-2 rounded-xl bg-paper px-7 py-4 font-sub font-medium text-ink transition-transform hover:-translate-y-0.5">
              Open dashboard <ArrowRight size={18} />
            </Link>
          </Reveal>
        </section>
      </div>
    </>
  );
}
