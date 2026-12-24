"use client";
import dynamic from "next/dynamic";
import { useReducedMotion, useScroll } from "motion/react";

const Scene = dynamic(() => import("./Scene"), { ssr: false, loading: () => null });

/** Fixed full-screen 3D backdrop; its camera is driven by page scroll progress. */
export default function SceneLayer() {
  const { scrollYProgress } = useScroll();
  const reduced = useReducedMotion() ?? false;
  return (
    <div className="fixed inset-0 z-0" aria-hidden>
      <Scene progress={scrollYProgress} reduced={reduced} />
      <div className="absolute inset-0 bg-gradient-to-b from-ink/20 via-transparent to-ink/60" />
    </div>
  );
}
