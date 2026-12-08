import { useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import type { Group, Mesh } from "three";

export type LedState = "idle" | "dispensing" | "jammed" | "low-battery" | "disconnected";

const LED_COLORS: Record<LedState, string> = {
  idle: "#22c55e",
  dispensing: "#3b82f6",
  jammed: "#ef4444",
  "low-battery": "#eab308",
  disconnected: "#64748b",
};

function DispenserModel({ ledState, dispensing }: { ledState: LedState; dispensing: boolean }) {
  const carousel = useRef<Group>(null);
  const pill = useRef<Mesh>(null);
  const elapsed = useRef(0);
  const led = LED_COLORS[ledState];

  useFrame((_, delta) => {
    if (dispensing) {
      elapsed.current = (elapsed.current + delta) % 1;
      if (carousel.current) carousel.current.rotation.y += delta * 1.8;
      if (pill.current) pill.current.position.y = 0.62 - elapsed.current * 1.5;
    } else {
      elapsed.current = 0;
      if (pill.current) pill.current.position.y = 0.62;
    }
  });

  return (
    <group>
      <mesh position={[0, -0.78, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[1.5, 1.5, 0.28, 64]} />
        <meshStandardMaterial color="#203247" roughness={0.4} />
      </mesh>
      <mesh position={[0, -0.23, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[1.28, 1.34, 0.82, 64]} />
        <meshStandardMaterial color="#f4f7f8" roughness={0.3} />
      </mesh>

      <group ref={carousel} position={[0, 0.24, 0]}>
        {Array.from({ length: 6 }, (_, index) => {
          const angle = (index / 6) * Math.PI * 2;
          const x = Math.sin(angle) * 0.83;
          const z = Math.cos(angle) * 0.83;
          return (
            <group key={index} position={[x, 0, z]} rotation={[0, angle, 0]}>
              <mesh castShadow>
                <cylinderGeometry args={[0.37, 0.37, 0.12, 6]} />
                <meshStandardMaterial color={index === 0 && dispensing ? "#a8d7ff" : "#c8d6df"} />
              </mesh>
              <mesh position={[0, 0.09, 0]} rotation={[0.2, 0.5, 0]}>
                <capsuleGeometry args={[0.07, 0.13, 4, 8]} />
                <meshStandardMaterial color="#f0c77b" />
              </mesh>
            </group>
          );
        })}
      </group>

      <mesh position={[0, 0.39, 0]}>
        <cylinderGeometry args={[1.31, 1.31, 0.07, 64]} />
        <meshPhysicalMaterial color="#b9d1da" transparent opacity={0.35} roughness={0.12} />
      </mesh>
      <mesh position={[0, -0.53, 1.36]} castShadow>
        <boxGeometry args={[0.88, 0.2, 0.52]} />
        <meshStandardMaterial color="#dbe4e9" roughness={0.35} />
      </mesh>
      <mesh position={[0, -0.39, 1.44]} castShadow>
        <boxGeometry args={[0.55, 0.05, 0.34]} />
        <meshStandardMaterial color="#90a5b2" roughness={0.35} />
      </mesh>

      <mesh position={[1.18, 0.2, 0.55]}>
        <sphereGeometry args={[0.14, 24, 24]} />
        <meshStandardMaterial color={led} emissive={led} emissiveIntensity={2.2} />
      </mesh>
      <mesh ref={pill} position={[0, 0.62, 1.42]} rotation={[0.2, 0.3, 0.4]}>
        <capsuleGeometry args={[0.09, 0.18, 6, 12]} />
        <meshStandardMaterial color="#f3c76e" />
      </mesh>
    </group>
  );
}

export function DispenserScene({ ledState, dispensing }: { ledState: LedState; dispensing: boolean }) {
  return (
    <Canvas
      shadows
      dpr={[1, 1.7]}
      camera={{ position: [3.8, 2.8, 4.8], fov: 40 }}
      gl={{ antialias: true, alpha: true }}
    >
      <color attach="background" args={["#edf4f6"]} />
      <ambientLight intensity={1.4} />
      <directionalLight position={[4, 6, 3]} intensity={2.2} castShadow />
      <pointLight position={[-3, 2, -2]} intensity={0.7} color="#c3e6f4" />
      <DispenserModel ledState={ledState} dispensing={dispensing} />
    </Canvas>
  );
}
