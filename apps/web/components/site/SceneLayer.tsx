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
      <div className="absolute inset-0 bg-[linear-gradient(#f9fbff,#eaf1fd)]" />
      <Scene progress={scrollYProgress} reduced={reduced} />
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(247,249,252,0.9),rgba(247,249,252,0.35)_55%,transparent_80%)]" />
    </div>
  );
}
