import { useEffect, useRef, useState } from "react";
import {
  Box3,
  Color,
  DirectionalLight,
  HemisphereLight,
  type Material,
  Mesh,
  PCFShadowMap,
  PerspectiveCamera,
  Scene,
  Sphere,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { type Render, sceneUrl } from "./api";
import { sunDirection } from "./geometry";

type View = "oblique" | "top";

/** Recule la caméra juste assez, dans la direction `away`, pour que la boîte tienne dans la vue. */
function frame(camera: PerspectiveCamera, box: Box3, away: Vector3) {
  const center = box.getCenter(new Vector3());
  const toCamera = away.clone().normalize();
  const right = new Vector3(0, 1, 0).cross(toCamera).normalize();
  const up = toCamera.clone().cross(right);
  const tanY = Math.tan((camera.fov * Math.PI) / 360);
  let distance = 0;
  for (const x of [box.min.x, box.max.x]) {
    for (const y of [box.min.y, box.max.y]) {
      for (const z of [box.min.z, box.max.z]) {
        const corner = new Vector3(x, y, z).sub(center);
        const half = Math.max(
          Math.abs(corner.dot(right)) / (tanY * camera.aspect),
          Math.abs(corner.dot(up)) / tanY,
        );
        distance = Math.max(distance, half + corner.dot(toCamera));
      }
    }
  }
  camera.position.copy(center).addScaledVector(toCamera, distance * 1.08);
  return center;
}

/** Viewer en lecture seule : il affiche le GLB produit et ne connaît rien des règles du jardin. */
export default function SceneViewer({ render }: { render: Render }) {
  const container = useRef<HTMLDivElement>(null);
  const show = useRef<(view: View) => void>(undefined);
  const [message, setMessage] = useState("Chargement de la scène…");
  const [error, setError] = useState("");

  useEffect(() => {
    const element = container.current!;
    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ antialias: true });
    } catch {
      setError("Ce navigateur ne peut pas afficher la 3D : WebGL est indisponible.");
      return;
    }
    const abort = new AbortController();
    const scene = new Scene();
    scene.background = new Color("#dce8ee");
    const camera = new PerspectiveCamera(45);
    const controls = new OrbitControls(camera, renderer.domElement);
    // On ne passe pas sous le sol.
    controls.maxPolarAngle = Math.PI / 2 - 0.02;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = PCFShadowMap;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    element.append(renderer.domElement);

    // Rien ne bouge seul : on ne redessine que si la caméra, la taille ou la scène change.
    const draw = () => renderer.render(scene, camera);
    controls.addEventListener("change", draw);
    const observer = new ResizeObserver(() => {
      const { clientWidth, clientHeight } = element;
      if (!clientWidth || !clientHeight) return;
      renderer.setSize(clientWidth, clientHeight);
      camera.aspect = clientWidth / clientHeight;
      camera.updateProjectionMatrix();
      draw();
    });
    observer.observe(element);

    async function load() {
      const response = await fetch(sceneUrl(render), { signal: abort.signal });
      if (!response.ok) throw new Error(`fichier introuvable (HTTP ${response.status})`);
      const { scene: garden } = await new GLTFLoader().parseAsync(
        await response.arrayBuffer(),
        "",
      );
      if (abort.signal.aborted) return;
      scene.add(garden);

      let plants = 0;
      // Comme sur le plan, les zones qui débordent de la parcelle ne comptent pas.
      const focus = new Box3();
      garden.traverse((object) => {
        if (object.userData.plant_id) plants += 1;
        if (object.userData.plant_id || object.userData.kind === "ground") {
          focus.expandByObject(object);
        }
        if (object instanceof Mesh) {
          object.receiveShadow = true;
          // Le sol est plat : seules les plantes portent une ombre.
          object.castShadow = !(object.userData.kind ?? object.parent?.userData.kind);
        }
      });

      const { center, radius } = new Box3().setFromObject(garden).getBoundingSphere(new Sphere());
      const { sun, parcel } = render.spec;
      const toSun = new Vector3(
        ...sunDirection(sun.sun_azimuth_deg, sun.sun_elevation_deg, parcel.north_angle_deg),
      );
      const light = new DirectionalLight("#fff4dd", 2.6);
      light.position.copy(center).addScaledVector(toSun, radius * 2);
      light.target.position.copy(center);
      light.castShadow = true;
      light.shadow.mapSize.set(2048, 2048);
      Object.assign(light.shadow.camera, {
        left: -radius,
        right: radius,
        top: radius,
        bottom: -radius,
        near: 0,
        far: radius * 4,
      });
      light.shadow.normalBias = radius / 1000;
      // Rien ne bouge : les ombres sont calculées une seule fois.
      renderer.shadowMap.autoUpdate = false;
      renderer.shadowMap.needsUpdate = true;
      scene.add(light, light.target, new HemisphereLight("#ffffff", "#8a9a78", 1.6));

      camera.near = radius / 200;
      camera.far = radius * 12;
      camera.updateProjectionMatrix();
      controls.maxDistance = radius * 6;
      show.current = (view) => {
        const away = view === "top" ? new Vector3(0, 1, 0.001) : new Vector3(0, 0.6, 1);
        controls.target.copy(frame(camera, focus, away));
        controls.update();
        draw();
      };
      show.current("oblique");
      setMessage(`Scène chargée : ${plants} plante${plants > 1 ? "s" : ""}`);
    }

    load().catch((cause: Error) => {
      if (!abort.signal.aborted) setError(`La scène n'a pas pu être chargée : ${cause.message}.`);
    });

    return () => {
      abort.abort();
      show.current = undefined;
      observer.disconnect();
      controls.dispose();
      scene.traverse((object) => {
        if (object instanceof DirectionalLight) object.dispose();
        if (!(object instanceof Mesh)) return;
        object.geometry.dispose();
        for (const material of [object.material].flat() as Material[]) material.dispose();
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [render]);

  if (error) return <p role="alert">{error}</p>;
  return (
    <>
      <div className="toolbar">
        <button type="button" onClick={() => show.current?.("oblique")}>
          Vue d'ensemble
        </button>
        <button type="button" onClick={() => show.current?.("top")}>
          Vue de dessus
        </button>
        <span role="status">{message}</span>
      </div>
      <div className="scene" ref={container} role="img" aria-label="Scène 3D du jardin" />
      <p className="hint">
        Glissez pour tourner, molette pour zoomer, clic droit pour déplacer. Les volumes sont
        schématiques ; positions, hauteurs, couronnes et soleil sont ceux de la simulation.
      </p>
    </>
  );
}
