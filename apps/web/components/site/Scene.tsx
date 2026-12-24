"use client";
import { Edges, Sparkles } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import type { MotionValue } from "motion/react";
import { useMemo, useRef } from "react";
import * as THREE from "three";

const COUNT = 150;
const AMBER = new THREE.Color("#f2b441");
const TEAL = new THREE.Color("#5eead4");
const RED = new THREE.Color("#ff6b5e");
const DIM = new THREE.Color("#6b7686");

// deterministic pseudo-random so the layout is identical on every load
function rnd(i: number, salt: number) {
  const x = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453;
  return x - Math.floor(x);
}

function Proposals({ reduced }: { reduced: boolean }) {
  const mesh = useRef<THREE.InstancedMesh>(null!);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const seeds = useMemo(
    () => Array.from({ length: COUNT }, (_, i) => ({
      x: (rnd(i, 1) - 0.5) * 3.2, y: (rnd(i, 2) - 0.5) * 3.6, s: 0.12 + rnd(i, 3) * 0.2,
      v: 0.9 + rnd(i, 4) * 0.8, off: rnd(i, 5) * 40, blocked: rnd(i, 6) < 0.28, spin: rnd(i, 7) * 2,
    })),
    [],
  );
  const col = useMemo(() => new THREE.Color(), []);

  useFrame((state) => {
    const t = reduced ? 6 : state.clock.elapsedTime;
    seeds.forEach((p, i) => {
      const z = ((t * p.v * 2.2 + p.off) % 40) - 28; // -28 .. 12, gate at z = 0
      let x = p.x, y = p.y, scale = p.s;
      if (z < 0) {
        col.copy(DIM).lerp(AMBER, Math.min(1, (z + 28) / 28)); // pending: warms up as it nears the gate
      } else if (p.blocked) {
        const k = Math.min(1, z / 6);
        x += Math.sign(p.x || 1) * k * 7; y += k * 2.5 * Math.sign(p.y || 1);
        scale *= 1 - k * 0.5; col.copy(RED);
      } else {
        x *= 1 - Math.min(0.5, z / 14); y *= 1 - Math.min(0.5, z / 14); col.copy(TEAL);
      }
      dummy.position.set(x, y, z);
      dummy.rotation.set(t * 0.6 * p.spin, t * 0.4 + i, 0);
      const near = Math.abs(z - state.camera.position.z);
      dummy.scale.setScalar(near < 4 ? scale * Math.max(0, (near - 1.5) / 2.5) : scale);
      dummy.updateMatrix();
      mesh.current.setMatrixAt(i, dummy.matrix);
      mesh.current.setColorAt(i, col);
    });
    mesh.current.instanceMatrix.needsUpdate = true;
    if (mesh.current.instanceColor) mesh.current.instanceColor.needsUpdate = true;
  });

  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, COUNT]}>
      <boxGeometry args={[1, 1, 1]} />
      <meshStandardMaterial roughness={0.35} metalness={0.2} emissiveIntensity={0.5} />
    </instancedMesh>
  );
}

function Gate() {
  const ring = useRef<THREE.Mesh>(null!);
  useFrame((s) => { ring.current.rotation.z = s.clock.elapsedTime * 0.15; });
  return (
    <group>
      {[-2.6, 2.6].map((x) => (
        <mesh key={x} position={[x, 0, 0]}>
          <boxGeometry args={[0.5, 7, 0.9]} />
          <meshStandardMaterial color="#10161d" roughness={0.6} metalness={0.5} />
          <Edges color="#f2b441" threshold={15} />
        </mesh>
      ))}
      <mesh position={[0, 3.7, 0]}>
        <boxGeometry args={[5.7, 0.5, 0.9]} />
        <meshStandardMaterial color="#10161d" roughness={0.6} metalness={0.5} />
        <Edges color="#f2b441" threshold={15} />
      </mesh>
      <mesh ref={ring} position={[0, 0, 0]}>
        <torusGeometry args={[2.1, 0.025, 12, 96]} />
        <meshBasicMaterial color="#f2b441" transparent opacity={0.7} />
      </mesh>
      <pointLight position={[0, 0, 1.5]} intensity={30} color="#f2b441" distance={14} />
    </group>
  );
}

function Rig({ progress, reduced }: { progress: MotionValue<number>; reduced: boolean }) {
  const look = useMemo(() => new THREE.Vector3(), []);
  useFrame((state) => {
    const p = progress.get();
    // fly toward and through the gate as the page scrolls
    const targetZ = 15 - p * 24, targetX = Math.sin(p * Math.PI * 2) * 2.2, targetY = 0.6 - p * 1.2;
    const cam = state.camera;
    const k = reduced ? 1 : 0.06;
    cam.position.x += (targetX - cam.position.x) * k;
    cam.position.y += (targetY - cam.position.y) * k;
    cam.position.z += (targetZ - cam.position.z) * k;
    look.set(0, 0, targetZ - 12);
    cam.lookAt(look);
  });
  return null;
}

function World({ children }: { children: React.ReactNode }) {
  const width = useThree((s) => s.size.width);
  return <group position={[width > 900 ? 3.6 : 0, 0, 0]}>{children}</group>;
}

export default function Scene({ progress, reduced }: { progress: MotionValue<number>; reduced: boolean }) {
  return (
    <Canvas
      aria-hidden
      dpr={[1, 1.6]}
      frameloop={reduced ? "demand" : "always"}
      camera={{ position: [0, 0.6, 15], fov: 52, near: 0.1, far: 80 }}
      gl={{ antialias: true, powerPreference: "high-performance" }}
    >
      <color attach="background" args={["#07090c"]} />
      <fog attach="fog" args={["#07090c", 14, 46]} />
      <ambientLight intensity={0.55} />
      <directionalLight position={[4, 6, 8]} intensity={1.1} />
      <World>
        <Gate />
        <Proposals reduced={reduced} />
        <Sparkles count={reduced ? 0 : 90} scale={[16, 9, 40]} size={2} speed={0.25} color="#f3efe6" opacity={0.5} />
      </World>
      <Rig progress={progress} reduced={reduced} />
    </Canvas>
  );
}
