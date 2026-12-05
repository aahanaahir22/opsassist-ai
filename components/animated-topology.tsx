"use client";

import { Canvas, events, useFrame } from "@react-three/fiber";
import { Html, Line, OrbitControls, Stars } from "@react-three/drei";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { edges, services, statusFor, type ServiceNode, type ServiceStatus } from "@/lib/checkout-topology";

function ServiceOrb({
  service,
  status,
  selected,
  compact,
  onSelect,
}: {
  service: ServiceNode;
  status: ServiceStatus;
  selected: boolean;
  compact: boolean;
  onSelect: (id: string) => void;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const color =
    status === "healthy"
      ? "#D8FF4F"
      : status === "degraded"
        ? "#FF9B4A"
        : "#FF3D72";

  useFrame(({ clock }) => {
    if (!ref.current) return;
    const pulse =
      status === "critical"
        ? Math.sin(clock.elapsedTime * 5) * 0.08
        : Math.sin(clock.elapsedTime * 1.8) * 0.025;
    ref.current.scale.setScalar((selected ? 1.25 : 1) + pulse);
    ref.current.rotation.y += 0.004;
  });

  return (
    <group position={service.position}>
      <mesh
        ref={ref}
        onClick={(event) => {
          event.stopPropagation();
          onSelect(service.id);
        }}
      >
        <icosahedronGeometry args={[compact ? 0.32 : 0.43, 2]} />
        <meshStandardMaterial
          color="#34145F"
          emissive={color}
          emissiveIntensity={status === "critical" ? 2.4 : 1.4}
          roughness={0.18}
          metalness={0.82}
        />
      </mesh>
      <mesh scale={selected ? 1.55 : 1.15}>
        <sphereGeometry args={[compact ? 0.34 : 0.46, 24, 24]} />
        <meshBasicMaterial
          color={color}
          transparent
          opacity={selected ? 0.12 : 0.05}
          side={THREE.BackSide}
        />
      </mesh>
      {!compact && (
        <Html
          center
          position={[0, -0.72, 0]}
          distanceFactor={10}
          style={{ pointerEvents: "none" }}
        >
          <span className={`node-label ${selected ? "selected" : ""}`}>
            {service.name}
          </span>
        </Html>
      )}
    </group>
  );
}

export default function AnimatedTopology({
  phase,
  compact = false,
  simulated = false,
  selected,
  onSelect,
}: {
  phase: number;
  compact?: boolean;
  simulated?: boolean;
  selected: string;
  onSelect: (id: string) => void;
}) {
  const lookup = useMemo(
    () => Object.fromEntries(services.map((service) => [service.id, service])),
    [],
  );
  return (
    <Canvas
      fallback={<p>3D is unavailable. Use the service list to inspect the topology.</p>}
      camera={{
        position: [0, 0.2, compact ? 11.5 : 10],
        fov: compact ? 50 : 48,
      }}
      dpr={[1, 1.6]}
      events={(state) => {
        const manager = events(state);
        const connect = manager.connect;
        // A tab can unmount before the asynchronous canvas setup completes.
        manager.connect = (target) => {
          if (target) connect?.(target);
        };
        return manager;
      }}
    >
      <color attach="background" args={["#25103F"]} />
      <fog attach="fog" args={["#25103F", 9, 17]} />
      <ambientLight intensity={0.75} />
      <pointLight position={[0, 2, 6]} intensity={26} color="#FF4F91" />
      <pointLight position={[4, -2, 3]} intensity={20} color="#A071FF" />
      <Stars
        radius={40}
        depth={18}
        count={compact ? 300 : 850}
        factor={2}
        fade
        speed={0.3}
      />
      {edges.map(([from, to]) => {
        const a = lookup[from];
        const b = lookup[to];
        const affected = [from, to].some(
          (id) => statusFor(id, phase, simulated) !== "healthy",
        );
        return (
          <Line
            key={`${from}-${to}`}
            points={[a.position, b.position]}
            color={affected ? "#FF467A" : "#B98CFF"}
            transparent
            opacity={affected ? 0.8 : 0.4}
            lineWidth={affected ? 1.8 : 0.9}
            dashed
            dashScale={affected ? 2.4 : 1.2}
            dashSize={0.18}
            gapSize={0.12}
          />
        );
      })}
      {services.map((service) => (
        <ServiceOrb
          key={service.id}
          service={service}
          status={statusFor(service.id, phase, simulated)}
          selected={selected === service.id}
          compact={compact}
          onSelect={onSelect}
        />
      ))}
      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.06}
        minDistance={compact ? 8 : 6}
        maxDistance={compact ? 14 : 15}
        autoRotate={compact}
        autoRotateSpeed={0.25}
      />
    </Canvas>
  );
}
