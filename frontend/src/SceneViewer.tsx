import { useEffect, useRef, useState } from "react";
import {
  AnimationMixer,
  Box3,
  Color,
  CustomBlending,
  DirectionalLight,
  HemisphereLight,
  InstancedMesh,
  LoopOnce,
  type Material,
  Mesh,
  MeshStandardMaterial,
  NeutralToneMapping,
  type Object3D,
  OneFactor,
  PCFShadowMap,
  PerspectiveCamera,
  Raycaster,
  Scene,
  Sphere,
  Texture,
  Vector3,
  WebGLRenderer,
  ZeroFactor,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { type Render, sceneUrl } from "./api";
import { createFalls, type Falls } from "./falling";
import { sunDirection } from "./geometry";
import { createGrass, type Grass } from "./grass";
import { phaseLabel, seasonLabel, yearLabel } from "./labels";
import { Help } from "./layout";
import {
  createFoliage,
  findFlowers,
  type Flowers,
  type Foliage,
  isLitter,
  showFlowers,
} from "./seasons";
import { useStored } from "./useStored";
import { findGround, type GroundAt, startWalk, type Walker } from "./walk";
import { WalkOverlay } from "./WalkOverlay";

/** Hauteur minimale de la caméra au-dessus d'un relief. */
const EYE_M = 1.5;

/** Avance maximale de la croissance animée entre deux images, en secondes d'animation. */
const MAX_STEP_S = 2;

/** Vitesses de lecture ; ×20 est le rythme enregistré dans la scène, soit 5 s par année. */
const SPEEDS = [0.2, 0.5, 1, 2, 5, 10, 20, 40, 100];
const DEFAULT_SPEED = 20;

/** Angle de vue vertical : vue d'ensemble, puis promenade, plus ouverte, surtout téléphone debout. */
const FOV_DEG = 45;
const WALK_FOV_DEG = { landscape: 60, portrait: 80 };

/** Pendant la promenade, seul ce qui est plus proche des yeux est coupé. */
const WALK_NEAR_M = 0.1;

/** Pendant la promenade, délai minimal entre deux calculs des ombres. */
const WALK_SHADOW_MS = 1000;

/** Délai minimal entre deux images des chutes : 30 par seconde suffisent et ménagent la batterie. */
const FALL_STEP_S = 0.03;

/** Mois affiché à l'ouverture d'une scène fixe, compté depuis le 1er janvier : mi-juin. */
const FIRST_MONTH = 5.5;

type View = "oblique" | "top" | { plantId: string };
/** Commandes de la croissance animée ; `share` va de 0 (aujourd'hui) à 1 (dernier horizon). */
interface Player {
  play: () => void;
  pause: () => void;
  seek: (share: number) => void;
}
/** Promenade à hauteur d'yeux ; `start` rend faux si aucun sol ne s'y prête. */
interface Stroll {
  start: () => boolean;
  stop: () => void;
  push: Walker["push"];
}
type PlantName ={ id: string; name: string };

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

/** Règle les matières texturées, dont les feuilles découpées dans leur image. */
function prepareMaterial(material: Material, anisotropy: number, foliage?: Foliage) {
  if (!(material instanceof MeshStandardMaterial) || !material.map) return;
  // Écorce et feuilles restent nettes vues de biais.
  for (const texture of [material.map, material.normalMap]) {
    if (texture) texture.anisotropy = anisotropy;
  }
  if (material.alphaTest === 0) return;
  // Le bord des feuilles est lissé au lieu de scintiller.
  material.alphaToCoverage = true;
  // Ce lissage ne doit pas rendre le canevas transparent, d'où un liseré clair autour des feuilles.
  material.blending = CustomBlending;
  material.blendSrc = OneFactor;
  material.blendDst = ZeroFactor;
  material.blendSrcAlpha = ZeroFactor;
  material.blendDstAlpha = OneFactor;
  // De loin, l'image réduite mêle feuilles et vide : sans renfort, le feuillage disparaîtrait.
  material.onBeforeCompile = (shader) => {
    foliage?.apply(shader);
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <alphatest_fragment>",
      `vec2 texel = vMapUv * vec2(textureSize(map, 0));
      vec2 across = dFdx(texel), down = dFdy(texel);
      float reduction = 0.5 * log2(max(dot(across, across), dot(down, down)));
      diffuseColor.a *= 1.0 + 0.15 * max(0.0, reduction);
      #include <alphatest_fragment>`,
    );
  };
  // Sans clé propre, three.js confondrait les programmes avec et sans saisons.
  material.customProgramCacheKey = () => (foliage ? `leaves-${foliage.key}` : "leaves");
}

/** Libère la matière et ses images, que `Material.dispose` laisse en mémoire. */
function disposeMaterial(material: Material) {
  for (const value of Object.values(material)) if (value instanceof Texture) value.dispose();
  material.dispose();
}

/** Viewer en lecture seule : il affiche le GLB produit et ne connaît rien des règles du jardin. */
export default function SceneViewer({ render }: { render: Render }) {
  const container = useRef<HTMLDivElement>(null);
  const show = useRef<(view: View) => void>(undefined);
  const [message, setMessage] = useState("Chargement de la scène…");
  const [error, setError] = useState("");
  const [plants, setPlants] = useState<PlantName[]>([]);
  const player = useRef<Player>(undefined);
  const [playing, setPlaying] = useState(false);
  const [share, setShare] = useState(0);
  const [storedSpeed, setStoredSpeed] = useStored("garden-growth-speed", () => DEFAULT_SPEED);
  const speed = SPEEDS.includes(storedSpeed) ? storedSpeed : DEFAULT_SPEED;
  // Lue à chaque image : changer de vitesse ne recharge pas la scène.
  const currentSpeed = useRef(speed);
  const setSeason = useRef<(month: number) => void>(undefined);
  // Faux pour une scène créée avant les saisons, ou sans plante qui change ni fleurisse.
  const [seasonal, setSeasonal] = useState(false);
  const [month, setMonth] = useState(FIRST_MONTH);
  const [blooming, setBlooming] = useState(false);
  // Faux pour une scène créée avant les chutes, ou sans plante qui perde quelque chose.
  const [canFall, setCanFall] = useState(false);
  const [falling, setFalling] = useStored(
    "garden-falls",
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const currentFalling = useRef(falling);
  const enableFalls = useRef<(on: boolean) => void>(undefined);
  const stage = useRef<HTMLDivElement>(null);
  const stroll = useRef<Stroll>(undefined);
  const [walking, setWalking] = useState(false);
  const animated = Boolean(render.spec.growth);
  const years = render.spec.horizon_years;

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
    let frameId = 0;
    const scene = new Scene();
    scene.background = new Color("#dce8ee");
    const camera = new PerspectiveCamera(FOV_DEG);
    const controls = new OrbitControls(camera, renderer.domElement);
    // On ne passe pas sous le sol.
    controls.maxPolarAngle = Math.PI / 2 - 0.02;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = PCFShadowMap;
    renderer.toneMapping = NeutralToneMapping;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    element.append(renderer.domElement);

    let walker: Walker | undefined;
    let walkFrame = 0;
    // Pendant la promenade, l'image et les ombres à refaire attendent leur tour.
    let stale = false;
    let staleShadows = false;
    // Le plein écran se ferme en plusieurs temps : la vue d'ensemble se recadre à chaque taille.
    let reframing = false;

    const foliages = new Map<Material, Foliage>();
    const flowers: Flowers[] = [];
    let grass: Grass | undefined;
    /** Change herbe, feuillages, fleurs, fruits, tapis et ombres, sans redessiner. `year` part de 0. */
    function showMonth(value: number, year = 0) {
      grass?.setMonth(value);
      for (const foliage of foliages.values()) foliage.setMonth(value, year);
      const shown = flowers.filter((one) => showFlowers(one, value, year));
      setBlooming(shown.some(({ blooming: { kind = "flowers" } }) => kind === "flowers"));
      if (walker) staleShadows = true;
      else renderer.shadowMap.needsUpdate = true;
      falls?.setMonth(value, year);
      wakeFalls();
    }

    let falls: Falls | undefined;
    let fallFrame = 0;
    let fellAt: number | undefined;
    // Pendant la lecture, l'image est déjà refaite sans cesse.
    let reading = false;
    /** Les chutes suivent le temps réel, pas la vitesse de lecture ; rien ne tourne hors saison. */
    function animateFalls(now: number) {
      fallFrame = 0;
      if (!falls) return;
      const elapsed = fellAt === undefined ? FALL_STEP_S : (now - fellAt) / 1000;
      if (elapsed >= FALL_STEP_S) {
        falls.step(Math.min(0.1, elapsed), camera);
        fellAt = now;
        if (walker) stale = true;
        else if (!reading) renderer.render(scene, camera);
      }
      if (falls.active()) fallFrame = requestAnimationFrame(animateFalls);
      else fellAt = undefined;
    }
    function wakeFalls() {
      if (!fallFrame && falls?.active()) fallFrame = requestAnimationFrame(animateFalls);
    }

    const ground: Object3D[] = [];
    const down = new Raycaster();
    /** Sur un relief, la caméra pourrait passer sous une colline. */
    function stayAboveGround() {
      if (!render.spec.parcel.terrain) return;
      down.set(camera.position.clone().setY(1000), new Vector3(0, -1, 0));
      const [hit] = down.intersectObjects(ground);
      if (!hit || camera.position.y >= hit.point.y + EYE_M) return;
      camera.position.y = hit.point.y + EYE_M;
      camera.lookAt(controls.target);
    }
    // Hors lecture, on ne redessine que si la caméra, la taille ou la scène change.
    const draw = () => {
      if (walker) {
        stale = true;
        return;
      }
      stayAboveGround();
      renderer.render(scene, camera);
    };
    controls.addEventListener("change", draw);
    function fit() {
      const { clientWidth, clientHeight } = element;
      if (!clientWidth || !clientHeight) return;
      renderer.setSize(clientWidth, clientHeight);
      camera.aspect = clientWidth / clientHeight;
      const walkFov = WALK_FOV_DEG[camera.aspect < 1 ? "portrait" : "landscape"];
      camera.fov = walker ? walkFov : FOV_DEG;
      camera.updateProjectionMatrix();
      // Redimensionner efface l'image : on la refait sans attendre.
      if (walker) renderer.render(scene, camera);
      else if (reframing) show.current?.("oblique");
      else draw();
    }
    controls.addEventListener("start", () => {
      reframing = false;
    });
    const observer = new ResizeObserver(fit);
    observer.observe(element);

    async function load() {
      const response = await fetch(sceneUrl(render), { signal: abort.signal });
      if (!response.ok) throw new Error(`fichier introuvable (HTTP ${response.status})`);
      const { scene: garden, animations } = await new GLTFLoader().parseAsync(
        await response.arrayBuffer(),
        "",
      );
      if (abort.signal.aborted) return;
      scene.add(garden);
      const [growth] = animations;
      const mixer = growth && new AnimationMixer(garden);
      if (growth && mixer) {
        const action = mixer.clipAction(growth);
        // Sinon la dernière image de la boucle serait la première.
        action.setLoop(LoopOnce, 1);
        action.clampWhenFinished = true;
        action.play();
        // Cadrage sur le jardin adulte : rien ne sort de l'image pendant la lecture.
        mixer.setTime(growth.duration);
        garden.updateMatrixWorld(true);
      }

      // Encombrement de chaque plante, à sa plus grande taille.
      const found = new Map<string, Box3>();
      garden.traverse((object) => {
        if (!(object instanceof Mesh) || !object.geometry.morphAttributes.position) return;
        // Le chargeur surestime l'encombrement des formes animées, ce qui éloignerait la caméra.
        object.geometry.computeBoundingBox();
        object.geometry.computeBoundingSphere();
      });
      const anisotropy = renderer.capabilities.getMaxAnisotropy();
      // Comme sur le plan, les zones qui débordent de la parcelle ne comptent pas.
      const focus = new Box3();
      garden.traverse((object) => {
        if (object.userData.plant_id) {
          // Une plante animée a plusieurs formes : on mesure celle qui est affichée, l'adulte.
          const box = new Box3().setFromObject(object, Boolean(growth));
          found.set(object.userData.plant_id, box);
          focus.union(box);
        }
        if (object.userData.kind === "ground") focus.expandByObject(object);
        if (object instanceof Mesh) {
          object.receiveShadow = true;
          const isGround = Boolean(object.userData.kind ?? object.parent?.userData.kind);
          if (isGround) ground.push(object);
          // Ni un sol plat ni un tapis de feuilles ne portent d'ombre ; un relief, si.
          object.castShadow = isGround ? Boolean(render.spec.parcel.terrain) : !isLitter(object);
          for (const material of [object.material].flat() as Material[]) {
            const foliage = foliages.get(material) ?? createFoliage(material, object);
            if (foliage) {
              foliages.set(material, foliage);
              object.customDepthMaterial = foliage.shadow;
              const bouquets = findFlowers(material, object);
              if (bouquets) flowers.push(bouquets);
            }
            prepareMaterial(material, anisotropy, foliage);
          }
        }
      });
      grass = createGrass(ground, anisotropy);
      if (grass) scene.add(grass.tufts);
      falls = createFalls(garden, (copy, original) =>
        prepareMaterial(copy, anisotropy, foliages.get(original)),
      );
      if (falls) {
        // Hors du jardin : le cadrage n'en tient pas compte.
        scene.add(falls.group);
        falls.enable(currentFalling.current);
        setCanFall(true);
      }
      enableFalls.current = (on) => {
        falls?.enable(on);
        wakeFalls();
        draw();
      };
      setSeasonal(foliages.size > 0);
      setMonth(FIRST_MONTH);
      showMonth(FIRST_MONTH);
      setSeason.current = (value) => {
        showMonth(value);
        draw();
      };

      const { center, radius } = new Box3().setFromObject(garden).getBoundingSphere(new Sphere());
      const { sun, parcel } = render.spec;
      const toSun = new Vector3(
        ...sunDirection(sun.sun_azimuth_deg, sun.sun_elevation_deg, parcel.north_angle_deg),
      );
      const light = new DirectionalLight("#fff4dd", 2.6);
      light.position.copy(center).addScaledVector(toSun, radius * 2);
      light.target.position.copy(center);
      light.castShadow = true;
      light.shadow.mapSize.set(4096, 4096);
      Object.assign(light.shadow.camera, {
        left: -radius,
        right: radius,
        top: radius,
        bottom: -radius,
        near: 0,
        far: radius * 4,
      });
      light.shadow.normalBias = radius / 1000;
      // Les ombres ne sont recalculées que si les plantes changent.
      renderer.shadowMap.autoUpdate = false;
      renderer.shadowMap.needsUpdate = true;
      scene.add(light, light.target, new HemisphereLight("#ffffff", "#8a9a78", 1.6));

      const near = radius / 200;
      camera.near = near;
      camera.far = radius * 12;
      camera.updateProjectionMatrix();
      controls.maxDistance = radius * 6;
      show.current = (view) => {
        if (view !== "oblique") reframing = false;
        let box = focus;
        let away = view === "top" ? new Vector3(0, 1, 0.001) : new Vector3(0, 0.6, 1);
        if (typeof view === "object") {
          const plant = found.get(view.plantId);
          if (!plant) return;
          box = plant;
          // À hauteur d'homme, le soleil dans le dos et un peu de côté pour garder du relief.
          away = new Vector3(toSun.x, 0, toSun.z).normalize();
          away.applyAxisAngle(new Vector3(0, 1, 0), 0.6).setY(0.08);
        }
        controls.target.copy(frame(camera, box, away));
        controls.update();
        draw();
      };
      let groundAt: GroundAt | undefined;
      const follow = () => {
        if (groundAt) grass?.follow(camera.position, groundAt);
      };
      stroll.current = {
        start: () => {
          if (walker) return true;
          groundAt ??= findGround(ground);
          walker = startWalk(camera, renderer.domElement, render.spec, groundAt);
          if (!walker) return false;
          controls.enabled = false;
          camera.near = Math.min(near, WALK_NEAR_M);
          walker.step(0);
          follow();
          fit();
          let last: number | undefined;
          let shadowsAt = 0;
          const advance = (now: number) => {
            walkFrame = requestAnimationFrame(advance);
            const seconds = last === undefined ? 0 : Math.min(0.1, (now - last) / 1000);
            last = now;
            if (walker?.step(seconds)) {
              follow();
              stale = true;
            }
            if (staleShadows && now - shadowsAt >= WALK_SHADOW_MS) {
              renderer.shadowMap.needsUpdate = true;
              staleShadows = false;
              shadowsAt = now;
              stale = true;
            }
            // Immobile et sans pousse, rien n'est redessiné : la batterie dure plus longtemps.
            if (stale) renderer.render(scene, camera);
            stale = false;
          };
          walkFrame = requestAnimationFrame(advance);
          return true;
        },
        stop: () => {
          if (!walker) return;
          cancelAnimationFrame(walkFrame);
          walker.stop();
          walker = undefined;
          grass?.hide();
          staleShadows = false;
          renderer.shadowMap.needsUpdate = true;
          controls.enabled = true;
          camera.near = near;
          reframing = true;
          fit();
        },
        push: (right, ahead) => walker?.push(right, ahead),
      };
      if (growth && mixer) {
        let time = 0;
        let last: number | undefined;
        const seek = (seconds: number) => {
          time = Math.min(growth.duration, Math.max(0, seconds));
          // Une action terminée ne revient pas en arrière sans être relancée.
          mixer.clipAction(growth).reset();
          mixer.setTime(time);
          // Chaque année de croissance va de janvier à décembre.
          const elapsed = (time / growth.duration) * years;
          showMonth((elapsed % 1) * 12, Math.floor(elapsed));
          setShare(time / growth.duration);
        };
        const pause = () => {
          cancelAnimationFrame(frameId);
          last = undefined;
          reading = false;
          setPlaying(false);
        };
        const tick = (now: number) => {
          // Un onglet masqué ne fait pas sauter des années au retour, mais une machine lente
          // garde le bon rythme, avec moins d'images.
          const elapsed = last === undefined ? 0 : (now - last) / 1000;
          seek(time + Math.min(MAX_STEP_S, (elapsed * currentSpeed.current) / DEFAULT_SPEED));
          last = now;
          draw();
          if (time < growth.duration) frameId = requestAnimationFrame(tick);
          else pause();
        };
        player.current = {
          play: () => {
            cancelAnimationFrame(frameId);
            if (time >= growth.duration) seek(0);
            reading = true;
            setPlaying(true);
            frameId = requestAnimationFrame(tick);
          },
          pause,
          seek: (value) => {
            pause();
            seek(value * growth.duration);
            draw();
          },
        };
        seek(0);
      }
      show.current("oblique");
      const count = found.size;
      setMessage(`Scène chargée : ${count} plante${count > 1 ? "s" : ""}`);
      setPlants(render.spec.plants.map((plant) => ({ id: plant.plant_id, name: plant.name })));
    }

    load().catch((cause: Error) => {
      if (!abort.signal.aborted) setError(`La scène n'a pas pu être chargée : ${cause.message}.`);
    });

    return () => {
      abort.abort();
      cancelAnimationFrame(frameId);
      cancelAnimationFrame(walkFrame);
      cancelAnimationFrame(fallFrame);
      enableFalls.current = undefined;
      setCanFall(false);
      walker?.stop();
      stroll.current = undefined;
      setWalking(false);
      show.current = undefined;
      player.current = undefined;
      setSeason.current = undefined;
      for (const foliage of foliages.values()) foliage.shadow.dispose();
      grass?.dispose();
      observer.disconnect();
      controls.dispose();
      scene.traverse((object) => {
        if (object instanceof DirectionalLight) object.dispose();
        if (!(object instanceof Mesh)) return;
        if (object instanceof InstancedMesh) object.dispose();
        object.geometry.dispose();
        for (const material of [object.material].flat() as Material[]) disposeMaterial(material);
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [render]);

  const moment = seasonal ? seasonLabel(share * years, years, blooming) : yearLabel(share * years);

  function quitWalk() {
    stroll.current?.stop();
    setWalking(false);
  }

  const fallsButton = canFall && (
    <button
      type="button"
      onClick={() => {
        currentFalling.current = !falling;
        setFalling(() => !falling);
        enableFalls.current?.(!falling);
      }}
    >
      {falling ? "Couper les chutes" : "Montrer les chutes"}
    </button>
  );

  // Sous la scène, ou par-dessus pendant la promenade.
  const settings = (
    <>
      {animated && plants.length > 0 && (
        <div className="toolbar player" role="group" aria-label="Croissance animée">
          <button
            type="button"
            className="primary"
            onClick={() => (playing ? player.current?.pause() : player.current?.play())}
          >
            {playing ? "Pause" : "Lecture"}
          </button>
          <label>
            Vitesse{" "}
            <select
              value={speed}
              onChange={(event) => {
                const value = Number(event.target.value);
                currentSpeed.current = value;
                setStoredSpeed(() => value);
              }}
            >
              {SPEEDS.map((value) => (
                <option key={value} value={value}>
                  ×{value.toLocaleString("fr-FR")}
                </option>
              ))}
            </select>
          </label>
          <input
            type="range"
            min={0}
            max={years}
            step={0.05}
            value={share * years}
            aria-label="Année"
            aria-valuetext={moment}
            onChange={(event) => player.current?.seek(Number(event.target.value) / years)}
          />
          <span className="moment">{moment}</span>
          {fallsButton}
          <small>Croissance indicative, pas une prédiction.</small>
        </div>
      )}
      {!animated && seasonal && plants.length > 0 && (
        <div className="toolbar player" role="group" aria-label="Saisons">
          <label htmlFor="month">Mois</label>
          <input
            id="month"
            type="range"
            min={0}
            max={11.75}
            step={0.25}
            value={month}
            aria-valuetext={phaseLabel(month, blooming)}
            onChange={(event) => {
              const value = Number(event.target.value);
              setMonth(value);
              setSeason.current?.(value);
            }}
          />
          <span className="moment">{phaseLabel(month, blooming)}</span>
          {fallsButton}
          <small>Dates et couleurs indicatives. Le soleil ne change pas.</small>
        </div>
      )}
    </>
  );

  if (error) return <p role="alert">{error}</p>;
  return (
    <>
      <div className={walking ? "scene walking" : "scene"} ref={stage} tabIndex={-1}>
        <div className="view" ref={container} role="img" aria-label="Scène 3D du jardin" />
        {walking && (
          <WalkOverlay
            stage={stage}
            onMove={(right, ahead) => stroll.current?.push(right, ahead)}
            onQuit={quitWalk}
          >
            {settings}
          </WalkOverlay>
        )}
      </div>
      <div className="toolbar">
        <button
          type="button"
          disabled={plants.length === 0}
          onClick={() => {
            if (stroll.current?.start()) setWalking(true);
            else setMessage("Promenade impossible : aucun sol où se placer dans la parcelle.");
          }}
        >
          Se promener
        </button>
        <button type="button" onClick={() => show.current?.("oblique")}>
          Vue d'ensemble
        </button>
        <button type="button" onClick={() => show.current?.("top")}>
          Vue de dessus
        </button>
        {plants.length > 0 && (
          <label>
            Voir de près{" "}
            <select
              value=""
              onChange={(event) => show.current?.({ plantId: event.target.value })}
            >
              <option value="" disabled>
                Choisir une plante
              </option>
              {plants.map((plant, index) => (
                <option key={plant.id} value={plant.id}>
                  {index + 1}. {plant.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <span role="status">{message}</span>
      </div>
      {!walking && settings}
      <Help>
        Glissez pour tourner, molette pour zoomer, clic droit pour déplacer. Les plantes
        détaillées ont l'aspect indicatif de leur espèce, les autres volumes sont schématiques ; positions,
        hauteurs, couronnes et soleil sont ceux de la simulation. L'herbe, les arbres des
        boisements et la végétation des broussailles sont un décor : la simulation les ignore. « Se promener » place vos yeux à
        1,60 m du sol, en plein écran.
      </Help>
    </>
  );
}
