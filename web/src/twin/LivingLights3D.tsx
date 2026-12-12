// Spatial artificial light of the registered Living lights. Every fixture is a spotlight or a point light whose
// intensity and visibility follow the confirmed device state (livingLights.ts). Lights are mounted once per canvas, so
// switching a lamp changes only numbers on existing lights and the shader program is not rebuilt.
//
// Visibility uses the light's `visible` flag. A light on a hidden floor is then left out of the lighting pass, which
// costs nothing there. The number of visible lights is bounded by the floor views, so the number of shader variants is
// small and fixed. Changing the state never changes the view, and the view never changes the state.

import { useLayoutEffect, useMemo, useRef } from "react";
import { useThree } from "@react-three/fiber";
import { Mesh, MeshStandardMaterial, Object3D, PointLight, SpotLight, type Scene } from "three";
import { LIGHT_COLOUR, emittedCandela, emissiveStrength, type FixtureLighting } from "./livingLights";
import type { Vec3 } from "./livingPrimitives";

/** Shadow map size of the downlights on High. Small on purpose: each shadow map adds a render pass. */
export const LIGHT_SHADOW_MAP_SIZE = 1024;

interface Props {
  fixtures: readonly FixtureLighting[];
  /** Whether the room bounce of downlights is drawn (the quality levels with accent lights). */
  bounce: boolean;
  /** Whether the downlights cast shadows (High only). */
  shadows: boolean;
  /** Rooms that are on the floors on screen. A light in any other room is hidden. */
  visibleRooms: ReadonlySet<string>;
  /** Changes whenever the furniture meshes are rebuilt, so the emissive parts are set again on the new meshes. */
  sceneKey: string;
}

export function LivingLights3D({ fixtures, bounce, shadows, visibleRooms, sceneKey }: Props) {
  return (
    <>
      {fixtures.map((fixture) => (
        <FixtureLight
          key={fixture.deviceId}
          fixture={fixture}
          shadows={shadows && fixture.optic === "downlight"}
          visible={visibleRooms.has(fixture.roomId)}
        />
      ))}
      {bounce &&
        fixtures
          .filter((fixture) => fixture.bounceCandela > 0)
          .map((fixture) => <RoomBounce key={`${fixture.deviceId}-bounce`} fixture={fixture} visible={visibleRooms.has(fixture.roomId)} />)}
      <FixtureEmission fixtures={fixtures} sceneKey={sceneKey} />
    </>
  );
}

/** Where a light points: straight down for a downlight, or at its aim point. */
function aimPoint(fixture: FixtureLighting): Vec3 {
  return fixture.aim ?? [fixture.at[0], 0, fixture.at[2]];
}

function FixtureLight({ fixture, shadows, visible }: { fixture: FixtureLighting; shadows: boolean; visible: boolean }) {
  const invalidate = useThree((state) => state.invalidate);
  const spot = useRef<SpotLight>(null);
  const point = useRef<PointLight>(null);
  const [aimX, aimY, aimZ] = aimPoint(fixture);
  const aim = useMemo(() => {
    const target = new Object3D();
    target.position.set(aimX, aimY, aimZ);
    return target;
  }, [aimX, aimY, aimZ]);
  // Intensity and visibility are written to the light, not passed as props: a React re-render would otherwise reset them.
  useLayoutEffect(() => {
    const light = fixture.optic === "point" ? point.current : spot.current;
    if (light === null) return;
    light.intensity = emittedCandela(fixture);
    light.visible = visible;
    invalidate();
  }, [fixture, visible, invalidate]);
  if (fixture.optic === "point") {
    return <pointLight ref={point} position={fixture.at} distance={fixture.reach} decay={2} color={LIGHT_COLOUR} />;
  }
  return (
    <>
      <primitive object={aim} />
      <spotLight
        ref={spot}
        position={fixture.at}
        target={aim}
        angle={((fixture.beamDegrees ?? 60) / 2) * (Math.PI / 180)}
        penumbra={0.35}
        distance={fixture.reach}
        decay={2}
        color={LIGHT_COLOUR}
        castShadow={shadows}
        shadow-mapSize={[LIGHT_SHADOW_MAP_SIZE, LIGHT_SHADOW_MAP_SIZE]}
        shadow-bias={-0.0005}
      />
    </>
  );
}

/**
 * A low point light at a downlight: the walls and the ceiling near the lamp receive a little light that the spot does
 * not reach. It follows the same confirmed state as its lamp and stays inside the room (reach fitted in livingLights.ts).
 */
function RoomBounce({ fixture, visible }: { fixture: FixtureLighting; visible: boolean }) {
  const invalidate = useThree((state) => state.invalidate);
  const light = useRef<PointLight>(null);
  useLayoutEffect(() => {
    if (light.current === null) return;
    light.current.intensity = fixture.lit ? fixture.bounceCandela * fixture.intensity : 0;
    light.current.visible = visible;
    invalidate();
  }, [fixture.lit, fixture.intensity, visible, invalidate, fixture.bounceCandela]);
  return <pointLight ref={light} position={fixture.at} distance={fixture.bounceReach} decay={2} color={LIGHT_COLOUR} />;
}

/** Sets the emissive strength of each fixture's visual part from its state. Parts are found by their name. */
function FixtureEmission({ fixtures, sceneKey }: { fixtures: readonly FixtureLighting[]; sceneKey: string }) {
  const scene = useThree((state) => state.scene);
  const invalidate = useThree((state) => state.invalidate);
  useLayoutEffect(() => {
    for (const fixture of fixtures) applyEmission(scene, fixture);
    invalidate();
  }, [scene, fixtures, sceneKey, invalidate]);
  return null;
}

function applyEmission(scene: Scene, fixture: FixtureLighting): void {
  const strength = emissiveStrength(fixture);
  scene.traverse((object) => {
    if (object.name !== fixture.visualRef || !(object instanceof Mesh)) return;
    const material = object.material;
    if (!(material instanceof MeshStandardMaterial)) return;
    material.emissive.set(LIGHT_COLOUR);
    material.emissiveIntensity = strength;
  });
}
