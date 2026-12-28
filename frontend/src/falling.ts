import {
  type Camera,
  DynamicDrawUsage,
  Euler,
  Float32BufferAttribute,
  Group,
  InstancedMesh,
  type Material,
  Matrix4,
  Mesh,
  type Object3D,
  PlaneGeometry,
  Quaternion,
  Vector3,
} from "three";
import { type Blooming, isLitter, progress } from "./seasons";

/** Façon de tomber, lue dans la matière d'un tapis au sol. */
interface Falling {
  source: "leaves" | "flowers" | "fruits";
  size_m: number;
  /** Au plus fort de la chute, par mètre carré de tapis. */
  per_m2_s: number;
  /** Sans vitesse, chute libre. */
  speed_m_s: number | null;
  sway_m: number;
  sway_hz: number;
  spin_hz: number;
  roll_hz: number;
  tilt_rad: number;
}

/** Tout ce qui tombe d'une même matière, dessiné d'un coup. */
interface Cloud {
  mesh: InstancedMesh;
  falling: Falling;
}

/** Une plante et le tapis qu'elle forme. */
interface Source {
  cloud: Cloud;
  carpet: Mesh;
  plant: Mesh;
  blooming: Blooming;
  /** Centre de chaque carré du tapis, puis l'année où la couronne l'atteint. */
  patches: Float32Array;
  side: number;
  patchArea: number;
  center: Vector3;
  radius: number;
  /** Chutes par seconde, avant de tenir compte de la distance. */
  rate: number;
}

interface Flight {
  source: Source;
  start: Vector3;
  end: Vector3;
  age: number;
  duration: number;
  phase: number;
  turn: 1 | -1;
}

export interface Falls {
  /** Ce qui tombe, à ajouter à la scène. */
  group: Group;
  /** `year` : année de la croissance animée, comptée depuis 0. */
  setMonth: (month: number, year: number) => void;
  /** Éteintes, plus rien n'est en l'air. */
  enable: (on: boolean) => void;
  /** Vrai s'il reste quelque chose à animer. */
  active: () => boolean;
  step: (seconds: number, camera: Camera) => void;
}

/** Nombre d'éléments en l'air ou à peine posés, toutes plantes confondues. */
const MAX_FLIGHTS = 220;

/** Temps passé au sol avant de se fondre dans le tapis, et durée de cet effacement. */
const REST_S = 1.5;
const FADE_S = 0.5;

/** Distance, au-delà de la plante la plus proche, où les chutes sont deux fois plus rares ou plus. */
const NEAR_M = 15;

/** De loin, une feuille est agrandie pour rester visible, dans cette limite. */
const MIN_VIEW_ANGLE = 0.004;
const MAX_ZOOM = 4;

const GRAVITY_M_S2 = 9.81;

/** Une feuille part d'un sommet du feuillage : le tapis déborde un peu, rien ne se pose plus loin. */
const REACH_SIDES = 1.5;

const within = (value: number) => (Math.random() * 2 - 1) * value;

/** Feuille à plat, la pointe vers `z`. Son image est la dernière des quatre cases du tapis. */
function leafGeometry(carpet: Mesh) {
  const geometry = new PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
  const { position, uv } = geometry.attributes;
  // Marge : la case voisine ne déborde pas.
  const place = (value: number) => 0.505 + 0.49 * (value + 0.5);
  const color = carpet.geometry.getAttribute("color");
  const tint = [color.getX(0), color.getY(0), color.getZ(0), 1];
  const colors: number[] = [];
  for (let n = 0; n < position!.count; n++) {
    uv!.setXY(n, place(position!.getX(n)), place(position!.getZ(n)));
    colors.push(...tint);
  }
  const constant = (value: number) =>
    new Float32BufferAttribute(new Array<number>(position!.count).fill(value), 1);
  geometry.setAttribute("color", new Float32BufferAttribute(colors, 4));
  // Même programme d'affichage que le tapis : premier rang, et déjà atteint par la couronne.
  geometry.setAttribute("_rank", constant(0));
  geometry.setAttribute("_year", constant(-1));
  return geometry;
}

/** Centres des carrés d'un tapis ; chacun compte quatre sommets à la suite. */
function readPatches(carpet: Mesh) {
  const position = carpet.geometry.getAttribute("position");
  const year = carpet.geometry.getAttribute("_year");
  const patches = new Float32Array(position.count);
  const corner = new Vector3();
  const opposite = new Vector3();
  for (let n = 0; n + 3 < position.count; n += 4) {
    corner.fromBufferAttribute(position, n).applyMatrix4(carpet.matrixWorld);
    opposite.fromBufferAttribute(position, n + 2).applyMatrix4(carpet.matrixWorld);
    corner.add(opposite).multiplyScalar(0.5);
    patches.set([corner.x, corner.y, corner.z, year.getX(n)], n);
  }
  return patches;
}

/** Ce qui se détache : feuilles, fleurs ou fruits de la plante. */
function findPart(plant: Object3D, source: Falling["source"]): Mesh | undefined {
  let found: Mesh | undefined;
  plant.traverse((object) => {
    if (!(object instanceof Mesh)) return;
    const { seasons, blooming } = (object.material as Material).userData;
    if (source === "leaves" ? seasons : (blooming as Blooming | undefined)?.kind === source) {
      found ??= object;
    }
  });
  return found;
}

/**
 * Chutes de feuilles, de pétales et de fruits, au rythme réel quelle que soit la vitesse de
 * lecture. Rien si la scène n'en décrit pas. `dress` règle la copie d'une matière du tapis.
 */
export function createFalls(
  garden: Object3D,
  dress: (copy: Material, original: Material) => void,
): Falls | undefined {
  garden.updateMatrixWorld(true);
  const plants = new Map<string, Object3D>();
  const carpets: Mesh[] = [];
  garden.traverse((object) => {
    if (object.userData.plant_id) plants.set(object.userData.plant_id, object);
    if (object instanceof Mesh && isLitter(object)) carpets.push(object);
  });

  const clouds = new Map<Material, Cloud>();
  const sources: Source[] = [];
  for (const carpet of carpets) {
    const original = carpet.material as Material;
    const falling = original.userData.falling as Falling | undefined;
    const node = plants.get(carpet.userData.litter_of);
    const plant = falling && node && findPart(node, falling.source);
    if (!plant) continue;
    let cloud = clouds.get(original);
    if (!cloud) {
      const material = original.clone();
      dress(material, original);
      const mesh = new InstancedMesh(leafGeometry(carpet), material, MAX_FLIGHTS);
      mesh.instanceMatrix.setUsage(DynamicDrawUsage);
      mesh.frustumCulled = false;
      mesh.receiveShadow = true;
      mesh.visible = false;
      cloud = { mesh, falling };
      clouds.set(original, cloud);
    }
    const patches = readPatches(carpet);
    const position = carpet.geometry.getAttribute("position");
    const first = new Vector3().fromBufferAttribute(position, 0);
    const side = first.distanceTo(new Vector3().fromBufferAttribute(position, 1));
    carpet.geometry.computeBoundingBox();
    const size = carpet.geometry.boundingBox!.getSize(new Vector3());
    const radius = (size.x + size.z) / 4;
    sources.push({
      cloud,
      carpet,
      plant,
      blooming: original.userData.blooming as Blooming,
      patches,
      side,
      patchArea: (Math.PI * radius ** 2) / (patches.length / 4),
      center: carpet.getWorldPosition(new Vector3()),
      radius,
      rate: 0,
    });
  }
  if (sources.length === 0) return;
  const group = new Group();
  for (const { mesh } of clouds.values()) group.add(mesh);

  let enabled = true;
  let now = 0;
  let debt = 0;
  let flights: Flight[] = [];
  const matrix = new Matrix4();
  const place = new Vector3();
  const scale = new Vector3();
  const euler = new Euler(0, 0, 0, "YXZ");
  const rotation = new Quaternion();
  const facing = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), Math.PI / 2);

  /** Détache un élément, s'il y a un tapis pour le recevoir : ni sur l'eau, ni hors du terrain. */
  function launch(source: Source): void {
    const { plant, patches, side } = source;
    const { speed_m_s: speed, sway_m: sway } = source.cloud.falling;
    const { count } = plant.geometry.getAttribute("position");
    const start = new Vector3();
    // Tient compte de la taille du moment : la forme affichée est celle de l'année.
    plant.getVertexPosition(Math.floor(Math.random() * count), start);
    start.applyMatrix4(plant.matrixWorld);
    const end = new Vector3(start.x + within(2 * sway), 0, start.z + within(2 * sway));
    let nearest = -1;
    let least = (REACH_SIDES * side) ** 2;
    for (let n = 0; n < patches.length; n += 4) {
      if (patches[n + 3]! > now) continue;
      const gap = (patches[n]! - end.x) ** 2 + (patches[n + 2]! - end.z) ** 2;
      if (gap < least) [nearest, least] = [n, gap];
    }
    if (nearest < 0) return;
    // Ramené sur le carré, dont la hauteur est celle du sol.
    const pull = Math.min(1, side / 2 / Math.max(1e-6, Math.sqrt(least)));
    const [x, y, z] = [patches[nearest]!, patches[nearest + 1]!, patches[nearest + 2]!];
    end.set(x + (end.x - x) * pull, y + 0.02, z + (end.z - z) * pull);
    const drop = start.y - end.y;
    if (drop < 0.15) return;
    const duration = speed
      ? drop / (speed * (0.8 + 0.4 * Math.random()))
      : Math.sqrt((2 * drop) / GRAVITY_M_S2);
    flights.push({
      source,
      start,
      end,
      age: 0,
      duration,
      phase: Math.random() * 2 * Math.PI,
      turn: Math.random() < 0.5 ? 1 : -1,
    });
  }

  /** Répartit les départs entre les plantes, surtout les plus proches. */
  function launchAll(seconds: number, camera: Camera) {
    const shedding = sources.filter(({ rate }) => rate > 0);
    if (shedding.length === 0) {
      debt = 0;
      return;
    }
    const gaps = shedding.map(({ center, radius }) =>
      Math.max(0, center.distanceTo(camera.position) - radius),
    );
    const closest = Math.min(...gaps);
    const rates = shedding.map(
      ({ rate }, index) => rate / (1 + ((gaps[index]! - closest) / NEAR_M) ** 2),
    );
    const total = rates.reduce((sum, rate) => sum + rate, 0);
    debt = Math.min(MAX_FLIGHTS, debt + total * seconds);
    for (; debt >= 1; debt--) {
      if (flights.length >= MAX_FLIGHTS) {
        debt = 0;
        return;
      }
      let draw = Math.random() * total;
      const chosen = rates.findIndex((rate) => (draw -= rate) <= 0);
      launch(shedding[Math.max(0, chosen)]!);
    }
  }

  function pose({ source, start, end, age, duration, phase, turn }: Flight, camera: Camera) {
    const { falling } = source.cloud;
    const share = Math.min(1, age / duration);
    place.lerpVectors(start, end, share);
    if (falling.speed_m_s === null) {
      // Un fruit est rond : son image fait toujours face aux yeux.
      place.y = start.y + (end.y - start.y) * share ** 2 + falling.size_m / 2;
      rotation.copy(camera.quaternion).multiply(facing);
    } else {
      // Le mouvement naît au départ et s'éteint à l'arrivée : la feuille se pose à plat.
      const free = Math.max(0, Math.min(1, age / 0.5, (duration - age) / 0.5));
      const swing = 2 * Math.PI * falling.sway_hz * age + phase;
      place.x += falling.sway_m * free * Math.sin(swing) * Math.cos(phase);
      place.z += falling.sway_m * free * Math.sin(swing) * Math.sin(phase);
      const flown = Math.min(age, duration);
      euler.set(
        falling.tilt_rad * free * Math.cos(swing),
        phase + turn * 2 * Math.PI * falling.spin_hz * flown,
        // Un nombre entier de tours, pour finir à plat sans à-coup.
        turn * 2 * Math.PI * Math.round(falling.roll_hz * duration) * share,
      );
      rotation.setFromEuler(euler);
    }
    const distance = place.distanceTo(camera.position);
    const zoom = Math.max(1, Math.min(MAX_ZOOM, (distance * MIN_VIEW_ANGLE) / falling.size_m));
    const left = Math.min(1, (duration + REST_S - age) / FADE_S);
    scale.setScalar(Math.max(1e-4, falling.size_m * zoom * left));
    return matrix.compose(place, rotation, scale);
  }

  return {
    group,
    setMonth: (month, year) => {
      now = year + month / 12;
      for (const source of sources) {
        // Le tapis est caché hors saison, ou si la plante est trop jeune pour fleurir.
        const done = source.carpet.visible ? progress(month, source.blooming.open_months) : 0;
        // Peu au début, beaucoup au plus fort, puis presque plus.
        const strength = 4 * done * (1 - done);
        source.rate = 0;
        if (strength === 0) continue;
        let reached = 0;
        for (let n = 3; n < source.patches.length; n += 4) {
          if (source.patches[n]! <= now) reached++;
        }
        source.rate = strength * source.cloud.falling.per_m2_s * reached * source.patchArea;
      }
    },
    enable: (on) => {
      enabled = on;
      if (on) return;
      flights = [];
      debt = 0;
      for (const { mesh } of clouds.values()) mesh.visible = false;
    },
    active: () => enabled && (flights.length > 0 || sources.some(({ rate }) => rate > 0)),
    step: (seconds, camera) => {
      if (!enabled) return;
      for (const flight of flights) flight.age += seconds;
      flights = flights.filter(({ age, duration }) => age < duration + REST_S);
      launchAll(seconds, camera);
      for (const { mesh } of clouds.values()) mesh.count = 0;
      for (const flight of flights) {
        const { mesh } = flight.source.cloud;
        mesh.setMatrixAt(mesh.count++, pose(flight, camera));
      }
      for (const { mesh } of clouds.values()) {
        mesh.visible = mesh.count > 0;
        mesh.instanceMatrix.needsUpdate = true;
      }
    },
  };
}
