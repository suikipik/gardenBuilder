import {
  BufferGeometry,
  Color,
  DataTexture,
  DoubleSide,
  Float32BufferAttribute,
  InstancedMesh,
  LinearFilter,
  LinearMipmapLinearFilter,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  type Object3D,
  Quaternion,
  RepeatWrapping,
  Vector2,
  Vector3,
} from "three";
import type { GroundAt } from "./walk";

/** Hauteur des touffes, en mètres, sur chaque sol en herbe. Les autres sols restent nus. */
const TUFTS_M: Record<string, number> = {
  ground: 0.16,
  surroundings: 0.2,
  lawn: 0.07,
  meadow: 0.4,
  // Sous les arbres, l'herbe est basse.
  woodland: 0.12,
};

/** Touffes par côté du carré qui suit le promeneur, et leur espacement : 3 600 au plus. */
const SIDE = 60;
const SPACING_M = 0.25;
/** Les touffes rapetissent jusqu'à cette distance des yeux : aucune n'apparaît d'un coup. */
const REACH_M = (SIDE / 2 - 1) * SPACING_M;
const BLADES = 7;

/** Côté de l'image d'herbe, en points puis en mètres. */
const TEXTURE_PX = 512;
const TEXTURE_M = 1.9;

/** Teinte multipliée à la couleur du sol, selon le mois compté depuis le 1er janvier. */
const TINTS: [month: number, tint: [number, number, number]][] = [
  [0, [1.02, 0.9, 0.78]],
  [2, [1, 0.92, 0.76]],
  [3.5, [0.88, 1.06, 0.7]],
  [5.5, [0.92, 1.04, 0.74]],
  // Un peu jaunie à la fin de l'été.
  [7.5, [1.14, 1.02, 0.8]],
  [9, [1, 1, 0.76]],
  [10.5, [0.96, 0.94, 0.76]],
  [12, [1.02, 0.9, 0.78]],
];

export interface Grass {
  /** Touffes de la promenade, à ajouter à la scène. */
  tufts: Mesh;
  setMonth: (month: number) => void;
  /** Place les touffes autour des yeux. */
  follow: (eye: Vector3, groundAt: GroundAt) => void;
  /** Cache les touffes hors de la promenade. */
  hide: () => void;
  /** Libère l'image, que les matières ne connaissent pas. */
  dispose: () => void;
}

/** Suite de nombres de 0 à 1, toujours la même pour une même graine. */
function sequence(seed: number) {
  let state = seed | 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let value = Math.imul(state ^ (state >>> 15), 1 | state);
    value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

/** Image répétable : brins vus de dessus dans le rouge, larges taches floues dans le vert. */
function grassTexture(anisotropy: number) {
  const size = TEXTURE_PX;
  const random = sequence(7);
  const data = new Uint8Array(size * size * 4).fill(255);
  const wrap = (value: number) => ((Math.floor(value) % size) + size) % size;
  const cells = 8;
  const levels = Array.from({ length: cells * cells }, random);
  const level = (i: number, j: number) => levels[(j % cells) * cells + (i % cells)]!;
  const smooth = (value: number) => value * value * (3 - 2 * value);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const [i, j] = [Math.floor((x * cells) / size), Math.floor((y * cells) / size)];
      const [u, v] = [smooth((x * cells) / size - i), smooth((y * cells) / size - j)];
      const near = level(i, j) * (1 - u) + level(i + 1, j) * u;
      const far = level(i, j + 1) * (1 - u) + level(i + 1, j + 1) * u;
      data[(y * size + x) * 4] = 70;
      data[(y * size + x) * 4 + 1] = 255 * (near * (1 - v) + far * v);
    }
  }
  // Les brins dessinés en dernier, les plus clairs, passent devant.
  const blades = 9000;
  for (let blade = 0; blade < blades; blade++) {
    const angle = random() * 2 * Math.PI;
    const length = 14 + 24 * random();
    const light = 60 + 90 * (blade / blades) + 60 * random();
    const [startX, startY] = [random() * size, random() * size];
    for (let step = 0; step < length; step++) {
      const x = wrap(startX + step * Math.cos(angle));
      const y = wrap(startY + step * Math.sin(angle));
      const tone = light * (0.75 + (0.35 * step) / length);
      data[(y * size + x) * 4] = tone;
      data[(y * size + wrap(x + 1)) * 4] = tone;
    }
  }
  // Moyenne ramenée à la moitié : l'image nuance la couleur du sol sans l'assombrir.
  let sum = 0;
  for (let n = 0; n < data.length; n += 4) sum += data[n]!;
  const gain = 127.5 / (sum / (size * size));
  for (let n = 0; n < data.length; n += 4) data[n] = Math.min(255, data[n]! * gain);

  const texture = new DataTexture(data, size, size);
  texture.wrapS = texture.wrapT = RepeatWrapping;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.anisotropy = anisotropy;
  texture.needsUpdate = true;
  return texture;
}

/** Touffe d'un mètre de haut, que chaque copie met à sa taille. */
function tuftGeometry() {
  const random = sequence(11);
  const positions: number[] = [];
  const colors: number[] = [];
  const indices: number[] = [];
  for (let blade = 0; blade < BLADES; blade++) {
    const angle = ((blade + random()) / BLADES) * 2 * Math.PI;
    const [dx, dz] = [Math.cos(angle), Math.sin(angle)];
    const [foot, lean] = [0.05 + 0.25 * random(), 0.25 + 0.55 * random()];
    const [height, half] = [0.65 + 0.35 * random(), 0.05];
    const first = positions.length / 3;
    // Pied, milieu puis pointe, de plus en plus penchés et clairs.
    for (const [up, out, width, light] of [
      [0, foot, half, 0.55],
      [0.55, foot + 0.3 * lean, 0.8 * half, 0.9],
      [1, foot + lean, 0, 1.3],
    ] as const) {
      for (const side of width ? [-1, 1] : [0]) {
        positions.push(
          dx * out - dz * side * width,
          up * height,
          dz * out + dx * side * width,
        );
        colors.push(light, light, light);
      }
    }
    indices.push(first, first + 1, first + 2, first + 1, first + 3, first + 2);
    indices.push(first + 2, first + 3, first + 4);
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(positions, 3));
  // Tournées vers le ciel : les touffes reçoivent la même lumière que le sol.
  const normals = positions.map((_, index) => (index % 3 === 1 ? 1 : 0));
  geometry.setAttribute("normal", new Float32BufferAttribute(normals, 3));
  geometry.setAttribute("color", new Float32BufferAttribute(colors, 3));
  geometry.setIndex(indices);
  return geometry;
}

const kindOf = (surface: Object3D): string =>
  surface.userData.kind ?? surface.parent?.userData.kind ?? "";

/** Habille d'herbe les sols qui en portent. Décor du viewer : la scène ne change pas. */
export function createGrass(ground: Object3D[], anisotropy: number): Grass | undefined {
  const surfaces = ground.filter(
    (surface): surface is Mesh => surface instanceof Mesh && kindOf(surface) in TUFTS_M,
  );
  if (surfaces.length === 0) return;
  const texture = grassTexture(anisotropy);
  const season = { value: new Color(1, 1, 1) };
  const eyeAt = { value: new Vector2() };

  const materials = new Set(surfaces.map(({ material }) => material as MeshStandardMaterial));
  for (const material of materials) {
    material.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, { grassMap: { value: texture }, grassSeason: season });
      shader.vertexShader =
        "varying vec2 vGrass;\n" +
        shader.vertexShader.replace(
          "#include <begin_vertex>",
          `#include <begin_vertex>
          vGrass = (modelMatrix * vec4(transformed, 1.0)).xz;`,
        );
      // Deux échelles de taches, tournées, pour que la répétition ne se voie pas de loin.
      shader.fragmentShader =
        "varying vec2 vGrass;\nuniform sampler2D grassMap;\nuniform vec3 grassSeason;\n" +
        shader.fragmentShader.replace(
          "#include <map_fragment>",
          `#include <map_fragment>
          {
            float blades = texture2D(grassMap, vGrass / ${TEXTURE_M.toFixed(2)}).r;
            vec2 turned = mat2(0.8, -0.6, 0.6, 0.8) * vGrass;
            float patches = 0.5 * texture2D(grassMap, turned / 9.0).g
              + 0.5 * texture2D(grassMap, vGrass / 31.0).g;
            diffuseColor.rgb *= grassSeason * (0.3 + 1.4 * blades);
            diffuseColor.rgb *= mix(vec3(0.84, 0.92, 0.84), vec3(1.16, 1.08, 1.1), patches);
          }`,
        );
    };
    material.customProgramCacheKey = () => "grass";
    material.needsUpdate = true;
  }

  const blades = new MeshStandardMaterial({ vertexColors: true, roughness: 1, side: DoubleSide });
  blades.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { grassSeason: season, grassEye: eyeAt });
    shader.vertexShader =
      "uniform vec2 grassEye;\n" +
      shader.vertexShader.replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        transformed *= 1.0 - smoothstep(${(0.65 * REACH_M).toFixed(2)}, ${REACH_M.toFixed(2)},
          distance(instanceMatrix[3].xz, grassEye));`,
      );
    shader.fragmentShader =
      "uniform vec3 grassSeason;\n" +
      shader.fragmentShader
        .replace(
          "#include <color_fragment>",
          "#include <color_fragment>\ndiffuseColor.rgb *= grassSeason;",
        )
        // Le dos d'un brin est éclairé comme sa face.
        .replace(
          "#include <normal_fragment_begin>",
          "#include <normal_fragment_begin>\nnormal = normalize(vNormal);",
        );
  };
  blades.customProgramCacheKey = () => "tufts";
  const tufts = new InstancedMesh(tuftGeometry(), blades, SIDE * SIDE);
  // Les copies se déplacent avec le promeneur : leur encombrement n'est pas suivi.
  tufts.frustumCulled = false;
  tufts.receiveShadow = true;
  tufts.visible = false;

  // Case du sol tenue par chaque copie : en marchant, seules celles du bord changent.
  const held: string[] = new Array<string>(SIDE * SIDE).fill("");
  let center = "";
  const matrix = new Matrix4();
  const place = new Vector3();
  const rotation = new Quaternion();
  const scale = new Vector3();
  const up = new Vector3(0, 1, 0);
  const color = new Color();

  function plant(slot: number, i: number, j: number, groundAt: GroundAt) {
    // La même case porte toujours la même touffe.
    const random = sequence(Math.imul(i, 73856093) ^ Math.imul(j, 19349663));
    const x = (i + random()) * SPACING_M;
    const z = (j + random()) * SPACING_M;
    const spot = groundAt(x, z);
    const tall = spot && TUFTS_M[kindOf(spot.surface)];
    if (!spot || !tall) {
      tufts.setMatrixAt(slot, matrix.makeScale(0, 0, 0));
      return;
    }
    const height = tall * (0.6 + 0.7 * random());
    const width = 0.08 + 0.3 * height;
    place.set(x, spot.height, z);
    rotation.setFromAxisAngle(up, random() * 2 * Math.PI);
    tufts.setMatrixAt(slot, matrix.compose(place, rotation, scale.set(width, height, width)));
    color.copy((spot.surface.material as MeshStandardMaterial).color);
    tufts.setColorAt(slot, color.multiplyScalar(0.85 + 0.35 * random()));
  }

  return {
    tufts,
    setMonth: (month) => {
      const after = Math.max(1, TINTS.findIndex(([at]) => at >= month));
      const [[from, before], [to, next]] = [TINTS[after - 1]!, TINTS[after]!];
      const share = Math.min(1, Math.max(0, (month - from) / (to - from)));
      season.value.setRGB(...before).lerp(color.setRGB(...next), share);
    },
    follow: (eye, groundAt) => {
      tufts.visible = true;
      eyeAt.value.set(eye.x, eye.z);
      const [column, row] = [Math.round(eye.x / SPACING_M), Math.round(eye.z / SPACING_M)];
      if (center === `${column}/${row}`) return;
      center = `${column}/${row}`;
      const wrap = (value: number) => ((value % SIDE) + SIDE) % SIDE;
      for (let i = column - SIDE / 2; i < column + SIDE / 2; i++) {
        for (let j = row - SIDE / 2; j < row + SIDE / 2; j++) {
          const slot = wrap(i) * SIDE + wrap(j);
          const cell = `${i}/${j}`;
          if (held[slot] === cell) continue;
          held[slot] = cell;
          plant(slot, i, j, groundAt);
        }
      }
      tufts.instanceMatrix.needsUpdate = true;
      if (tufts.instanceColor) tufts.instanceColor.needsUpdate = true;
    },
    hide: () => {
      tufts.visible = false;
    },
    dispose: () => texture.dispose(),
  };
}
