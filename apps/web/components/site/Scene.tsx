"use client";
import { Float, RoundedBox } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { MotionValue } from "motion/react";
import { useMemo, useRef } from "react";
import * as THREE from "three";

const FRAMES = 13;
const GAP = 7;
const W = 11, H = 6.6, T = 0.22;
const TRAVEL = (FRAMES - 1) * GAP - 4;

function rnd(i: number, salt: number) {
  const x = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453;
  return x - Math.floor(x);
}

/** One glass gate: four rounded bars and a thin blue edge light. */
function GateFrame({ z, index }: { z: number; index: number }) {
  const mat = <meshPhysicalMaterial color="#e4ecff" emissive="#2456e6" emissiveIntensity={0.1} roughness={0.2} metalness={0.1} clearcoat={1} clearcoatRoughness={0.1} />;
  return (
    <Float speed={0.8 + (index % 3) * 0.2} rotationIntensity={0.03} floatIntensity={0.12}>
      <group position={[0, 0, z]}>
        <RoundedBox args={[W, T, T * 1.6]} radius={0.07} smoothness={4} position={[0, H / 2, 0]}>{mat}</RoundedBox>
        <RoundedBox args={[W, T, T * 1.6]} radius={0.07} smoothness={4} position={[0, -H / 2, 0]}>{mat}</RoundedBox>
        <RoundedBox args={[T, H, T * 1.6]} radius={0.07} smoothness={4} position={[-W / 2, 0, 0]}>{mat}</RoundedBox>
        <RoundedBox args={[T, H, T * 1.6]} radius={0.07} smoothness={4} position={[W / 2, 0, 0]}>{mat}</RoundedBox>
        <mesh position={[0, H / 2 - 0.16, 0.2]}><boxGeometry args={[W - 0.5, 0.035, 0.02]} /><meshBasicMaterial color="#2456e6" /></mesh>
        <mesh position={[0, -H / 2 + 0.16, 0.2]}><boxGeometry args={[W - 0.5, 0.035, 0.02]} /><meshBasicMaterial color="#2456e6" /></mesh>
        <mesh><planeGeometry args={[W - 0.3, H - 0.3]} /><meshBasicMaterial color="#2456e6" transparent opacity={0.025} depthWrite={false} side={THREE.DoubleSide} /></mesh>
      </group>
    </Float>
  );
}

/** Documents hanging in the tunnel. Slate = pending, blue = countersigned. */
function Documents({ reduced }: { reduced: boolean }) {
  const refs = useRef<(THREE.Mesh | null)[]>([]);
  const items = useMemo(
    () => Array.from({ length: 34 }, (_, i) => ({
      x: (rnd(i, 1) < 0.5 ? -1 : 1) * (2.6 + rnd(i, 8) * 2.3), y: (rnd(i, 2) - 0.5) * (H - 1.8),
      z: -rnd(i, 3) * (TRAVEL - 8) - 9, s: 0.7 + rnd(i, 4) * 0.5, ph: rnd(i, 5) * 6.28, signed: rnd(i, 6) > 0.55,
    })),
    [],
  );
  useFrame((state) => {
    const t = reduced ? 2 : state.clock.elapsedTime;
    items.forEach((p, i) => {
      const m = refs.current[i];
      if (!m) return;
      m.position.set(p.x + Math.sin(t * 0.3 + p.ph) * 0.25, p.y + Math.cos(t * 0.4 + p.ph) * 0.2, p.z);
      m.rotation.set(Math.sin(t * 0.25 + p.ph) * 0.12, Math.sin(t * 0.2 + p.ph) * 0.35, 0);
    });
  });
  return (
    <group>
      {items.map((p, i) => (
        <RoundedBox key={i} ref={(el) => { refs.current[i] = el; }} args={[1.5 * p.s, 1.0 * p.s, 0.06]} radius={0.05} smoothness={4}>
          <meshStandardMaterial color={p.signed ? "#2456e6" : "#b4c0d3"} roughness={0.35} metalness={0.05} />
        </RoundedBox>
      ))}
    </group>
  );
}

function Rig({ progress, reduced }: { progress: MotionValue<number>; reduced: boolean }) {
  const { pointer } = useThree();
  const look = useMemo(() => new THREE.Vector3(), []);
  useFrame((state) => {
    const p = progress.get();
    const k = reduced ? 1 : 0.06;
    const cam = state.camera;
    const tz = 9 - p * TRAVEL;
    const tx = pointer.x * 0.9 + Math.sin(p * Math.PI * 3) * 0.6;
    const ty = pointer.y * 0.5 + Math.cos(p * Math.PI * 2) * 0.3;
    cam.position.x += (tx - cam.position.x) * k;
    cam.position.y += (ty - cam.position.y) * k;
    cam.position.z += (tz - cam.position.z) * k;
    look.set(cam.position.x * 0.4, cam.position.y * 0.4, cam.position.z - 14);
    cam.lookAt(look);
  });
  return null;
}

export default function Scene({ progress, reduced }: { progress: MotionValue<number>; reduced: boolean }) {
  return (
    <Canvas
      aria-hidden
      dpr={[1, 1.75]}
      frameloop={reduced ? "demand" : "always"}
      camera={{ position: [0, 0, 9], fov: 60, near: 0.1, far: 90 }}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
    >
      <fog attach="fog" args={["#f4f7fd", 8, 44]} />
      <ambientLight intensity={1.15} />
      <directionalLight position={[5, 8, 6]} intensity={1.5} />
      <directionalLight position={[-6, -2, -4]} intensity={0.5} color="#9db8ff" />
      {Array.from({ length: FRAMES }, (_, i) => <GateFrame key={i} z={-i * GAP} index={i} />)}
      <Documents reduced={reduced} />
      <Rig progress={progress} reduced={reduced} />
    </Canvas>
  );
}
