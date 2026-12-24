"use client";
import { motion, useMotionTemplate, useMotionValue, useReducedMotion, useSpring } from "motion/react";
import { BadgeCheck, Bot, Calculator, ChartNoAxesCombined, Lock, ScanSearch, Scale, type LucideIcon } from "lucide-react";
import type { Agent } from "@/lib/agents";

const ICONS: Record<string, LucideIcon> = { reconciler: Scale, accruals: Calculator, variance: ChartNoAxesCombined, auditor: ScanSearch, custom: Bot };

export default function AgentCard({ agent, index = 0 }: { agent: Agent; index?: number }) {
  const reduced = useReducedMotion();
  const Icon = ICONS[agent.kind] ?? Bot;
  const rx = useSpring(useMotionValue(0), { stiffness: 220, damping: 20 });
  const ry = useSpring(useMotionValue(0), { stiffness: 220, damping: 20 });
  const mx = useMotionValue(50), my = useMotionValue(50);
  const glow = useMotionTemplate`radial-gradient(420px circle at ${mx}% ${my}%, rgba(36,86,230,0.10), transparent 60%)`;

  function onMove(e: React.PointerEvent<HTMLElement>) {
    if (reduced) return;
    const r = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    ry.set((x - 0.5) * 12); rx.set((0.5 - y) * 12);
    mx.set(x * 100); my.set(y * 100);
  }
  function onLeave() { rx.set(0); ry.set(0); }

  return (
    <motion.article
      initial={reduced ? false : { opacity: 0, y: 36, rotateX: -12 }}
      whileInView={{ opacity: 1, y: 0, rotateX: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay: (index % 4) * 0.08, ease: [0.22, 1, 0.36, 1] }}
      style={{ perspective: 900 }}
      className="h-full"
    >
      <motion.div
        onPointerMove={onMove}
        onPointerLeave={onLeave}
        style={{ rotateX: rx, rotateY: ry, transformStyle: "preserve-3d" }}
        className="group relative h-full overflow-hidden rounded-2xl border border-line bg-white/80 p-6 backdrop-blur-md transition-colors depth-card hover:border-accent/40"
      >
        <motion.div aria-hidden className="pointer-events-none absolute inset-0 opacity-0 transition-opacity group-hover:opacity-100" style={{ background: glow }} />
        <div style={{ transform: "translateZ(32px)" }} className="relative flex h-full flex-col gap-4">
          <div className="flex items-start justify-between">
            <span className="grid size-11 place-items-center rounded-xl border border-line bg-ink-3 text-accent"><Icon size={22} strokeWidth={1.6} /></span>
            <span className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-sub text-xs ${agent.builtin ? "border-accent-2/30 text-accent-2" : "border-accent/30 text-accent"}`}>
              {agent.builtin ? <BadgeCheck size={13} /> : <Bot size={13} />}{agent.builtin ? "Built-in" : "Registered"}
            </span>
          </div>
          <div>
            <h3 className="font-display text-xl font-semibold text-paper">{agent.name}</h3>
            <p className="mt-1.5 font-sub text-sm leading-relaxed text-muted">{agent.summary}</p>
          </div>
          <dl className="mt-auto grid grid-cols-2 gap-3 border-t border-line pt-4 text-xs">
            <div>
              <dt className="font-sub text-muted">Proposes</dt>
              <dd className="mt-1 text-paper">{agent.proposes.length ? agent.proposes.map((p) => p.replaceAll("_", " ")).join(", ") : "Notes only"}</dd>
            </div>
            <div>
              <dt className="font-sub text-muted">Read-only tools</dt>
              <dd className="mt-1 font-num text-paper">{agent.tools.length}</dd>
            </div>
          </dl>
          <p className="flex items-center gap-1.5 font-sub text-xs text-muted"><Lock size={12} />Cannot write the ledger. The gate decides.</p>
        </div>
      </motion.div>
    </motion.article>
  );
}
