import React, { useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';

/* ── Voltage → Cell Casing State Details ──────────────────── */
interface CellVisualState {
  baseColor: string;
  ledColor: string;
  labelColor: string;
  blink: boolean;
  pulseHz: number;
}

function cellState(v: number): CellVisualState {
  if (v < 2.701) {
    // Error state: Blinking Red
    return {
      baseColor: '#dc2626',
      ledColor: '#ef4444',
      labelColor: '#dc2626',
      blink: true,
      pulseHz: 6,
    };
  }
  if (v < 3.0) {
    // Severe Anomaly: Orange
    return {
      baseColor: '#ea580c',
      ledColor: '#f97316',
      labelColor: '#ea580c',
      blink: false,
      pulseHz: 0,
    };
  }
  if (v < 3.2) {
    // Warning: Yellow
    return {
      baseColor: '#eab308',
      ledColor: '#facc15',
      labelColor: '#eab308',
      blink: false,
      pulseHz: 0,
    };
  }
  // Healthy: Light Green
  return {
    baseColor: '#4ade80',
    ledColor: '#22c55e',
    labelColor: '#16a34a',
    blink: false,
    pulseHz: 0,
  };
}

/* ── Prismatic Cell Component ─────────────────────────────── */
interface PrismaticCellProps {
  index: number;
  voltage: number;
  position: [number, number, number];
  totalCells: number;
}

const PrismaticCell: React.FC<PrismaticCellProps> = ({ index, voltage, position, totalCells }) => {
  const meshRef = useRef<THREE.Mesh>(null);
  const ledRef = useRef<THREE.Mesh>(null);
  const st = cellState(voltage);

  // Cell dimensions
  const W = 0.72;  // width
  const H = 2.00;  // height
  const D = 1.10;  // depth

  useFrame((state) => {
    const t = state.clock.getElapsedTime();
    
    // Blinking effect for Error cells
    if (meshRef.current) {
      const mat = meshRef.current.material as THREE.MeshPhysicalMaterial;
      if (st.blink) {
        // Toggle color between Red and Light Grey/Green at pulseHz speed
        const isBlinkPhase = Math.floor(t * st.pulseHz) % 2 === 0;
        mat.color.set(isBlinkPhase ? '#dc2626' : '#9ca3af');
        mat.emissive.set(isBlinkPhase ? '#dc2626' : '#000000');
        mat.emissiveIntensity = isBlinkPhase ? 0.8 : 0.0;
      } else {
        // Static state colors
        mat.color.set(st.baseColor);
        mat.emissive.set('#000000');
        mat.emissiveIntensity = 0.0;
      }
    }

    // Led dot pulse
    if (ledRef.current) {
      const mat = ledRef.current.material as THREE.MeshBasicMaterial;
      if (st.blink) {
        const isBlinkPhase = Math.floor(t * st.pulseHz) % 2 === 0;
        mat.color.set(isBlinkPhase ? '#ef4444' : '#000000');
      } else {
        mat.color.set(st.ledColor);
      }
    }
  });

  return (
    <group position={position}>
      {/* ── Cell body (Light Green, Yellow, Orange, or Blinking Red) ── */}
      <mesh ref={meshRef} castShadow receiveShadow>
        <boxGeometry args={[W, H - 0.08, D]} />
        <meshPhysicalMaterial
          color={st.baseColor}
          metalness={0.2}
          roughness={0.4}
          clearcoat={0.5}
          clearcoatRoughness={0.2}
        />
      </mesh>

      {/* ── Top Metal Plate Cover ─────────────────────────────────────────── */}
      <mesh position={[0, H / 2 - 0.04, 0]} castShadow>
        <boxGeometry args={[W - 0.01, 0.08, D - 0.01]} />
        <meshPhysicalMaterial
          color="#a1a1aa"
          metalness={0.9}
          roughness={0.15}
        />
      </mesh>

      {/* ── Positive Terminal + ─────────────────────────────────────────── */}
      <mesh position={[0.18, H / 2 + 0.05, 0]} castShadow>
        <cylinderGeometry args={[0.08, 0.08, 0.1, 16]} />
        <meshPhysicalMaterial color="#c2410c" metalness={0.9} roughness={0.1} />
      </mesh>
      {/* Terminal nut */}
      <mesh position={[0.18, H / 2 + 0.11, 0]}>
        <cylinderGeometry args={[0.04, 0.04, 0.04, 6]} />
        <meshStandardMaterial color="#7c2d12" metalness={0.9} roughness={0.2} />
      </mesh>

      {/* ── Negative Terminal - ─────────────────────────────────────────── */}
      <mesh position={[-0.18, H / 2 + 0.05, 0]} castShadow>
        <cylinderGeometry args={[0.08, 0.08, 0.1, 16]} />
        <meshPhysicalMaterial color="#d4d4d8" metalness={0.9} roughness={0.1} />
      </mesh>
      {/* Terminal nut */}
      <mesh position={[-0.18, H / 2 + 0.11, 0]}>
        <cylinderGeometry args={[0.04, 0.04, 0.04, 6]} />
        <meshStandardMaterial color="#52525b" metalness={0.9} roughness={0.2} />
      </mesh>

      {/* ── Copper Bus Bar connecting cells in series ──────────────────── */}
      {index < totalCells - 1 && (
        <mesh position={[W / 2 + 0.05, H / 2 + 0.06, 0]} castShadow>
          <boxGeometry args={[0.14, 0.03, 0.08]} />
          <meshPhysicalMaterial color="#ea580c" metalness={0.95} roughness={0.05} />
        </mesh>
      )}

      {/* ── Status Indicator LED ────────────────────────────────────────── */}
      <mesh ref={ledRef} position={[0, H / 2 + 0.01, D / 2 - 0.2]}>
        <sphereGeometry args={[0.04, 16, 16]} />
        <meshBasicMaterial color={st.ledColor} />
      </mesh>
    </group>
  );
};

/* ── Battery Module Frame housing a set of cells ────────────────── */
interface ModuleHousingProps {
  count: number;
  cellSpacing: number;
  position: [number, number, number];
  voltages: number[];
}

const ModuleHousing: React.FC<ModuleHousingProps> = ({ count, cellSpacing, position, voltages }) => {
  const totalW = count * cellSpacing;
  const frameW = totalW + 0.24;
  const frameH = 2.06;
  const frameD = 1.20;

  return (
    <group position={position}>
      {/* Structural side compression plates */}
      <mesh position={[-totalW / 2 - 0.1, 0, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.05, frameH - 0.1, frameD - 0.05]} />
        <meshPhysicalMaterial color="#27272a" metalness={0.8} roughness={0.3} />
      </mesh>
      <mesh position={[totalW / 2 + 0.1, 0, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.05, frameH - 0.1, frameD - 0.05]} />
        <meshPhysicalMaterial color="#27272a" metalness={0.8} roughness={0.3} />
      </mesh>
      
      {/* Bottom tray support */}
      <mesh position={[0, -frameH / 2 - 0.05, 0]} receiveShadow>
        <boxGeometry args={[frameW, 0.1, frameD]} />
        <meshPhysicalMaterial color="#18181b" metalness={0.9} roughness={0.2} />
      </mesh>

      {/* Front tension rods */}
      <mesh position={[0, frameH / 2 - 0.15, frameD / 2 + 0.02]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.015, 0.015, frameW, 12]} />
        <meshStandardMaterial color="#a1a1aa" metalness={0.9} roughness={0.1} />
      </mesh>
      <mesh position={[0, -frameH / 2 + 0.15, frameD / 2 + 0.02]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.015, 0.015, frameW, 12]} />
        <meshStandardMaterial color="#a1a1aa" metalness={0.9} roughness={0.1} />
      </mesh>

      {/* Render cells inside this module */}
      {(voltages || [3.8, 3.8, 3.8, 3.8]).map((v, i) => (
        <PrismaticCell
          key={i}
          index={i}
          voltage={v}
          totalCells={count}
          position={[(i - (count - 1) / 2) * cellSpacing, 0, 0]}
        />
      ))}
    </group>
  );
};

/* ── Battery3D Main Component ─────────────────────────────── */
interface Battery3DProps { voltages: number[]; }

export const Battery3D: React.FC<Battery3DProps> = ({ voltages }) => {
  const vv = voltages?.length === 4 ? voltages : [3.8, 3.8, 3.8, 3.8];
  const CELL_SPACING = 0.80;
  const TOTAL_CELLS = 4;

  return (
    <Canvas
      shadows
      camera={{ position: [0, 1.8, 5.0], fov: 46 }}
      dpr={[1, 1.5]}
      gl={{ antialias: true }}
    >
      {/* Premium studio light grey backdrop */}
      <color attach="background" args={['#f8fafc']} />

      <ambientLight intensity={0.90} color="#f1f5f9" />

      {/* Primary diagnostic spotlight */}
      <directionalLight
        position={[6, 9, 5]}
        intensity={2.2}
        color="#ffffff"
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-type={2}
      />
      <directionalLight position={[-6, 5, 4]} intensity={1.0} color="#e2e8f0" />
      <pointLight position={[0, 2, 6]} intensity={0.5} color="#ffffff" />
      <pointLight position={[0, -4, 0]} intensity={0.25} color="#cbd5e1" />

      {/* One Unified Active Battery Pack (4 Cells) */}
      <ModuleHousing
        count={TOTAL_CELLS}
        cellSpacing={CELL_SPACING}
        position={[0, 0, 0]}
        voltages={vv}
      />

      <OrbitControls
        enableZoom={true}
        minDistance={3.0}
        maxDistance={7}
        maxPolarAngle={Math.PI / 2 + 0.08}
        enablePan={false}
        rotateSpeed={0.55}
      />
    </Canvas>
  );
};
