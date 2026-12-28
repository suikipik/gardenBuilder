import { Color, type Material, type Mesh, MeshDepthMaterial } from "three";

/** Calendrier d'un feuillage, lu dans la scène. Les mois sont comptés depuis le 1er janvier. */
interface Calendar {
  out_months: [number, number];
  turn_months: [number, number];
  fall_months: [number, number];
  kept_share: number;
  color_linear: [number, number, number];
  luminance: number;
}

/** Ouverture puis chute des fleurs. Au-delà de 12, les mois sont ceux de l'année suivante. */
interface Blooming {
  open_months: [number, number];
  fade_months: [number, number];
}

type Shader = Parameters<Material["onBeforeCompile"]>[0];

/** Feuillage ou fleurs dont l'aspect dépend du mois. */
export interface Foliage {
  /** Distingue les programmes d'affichage : three.js confondrait feuilles et fleurs. */
  key: string;
  setMonth: (month: number) => void;
  /** Ajoute les saisons au programme d'affichage de la matière. */
  apply: (shader: Shader) => void;
  /** Matière des ombres : une feuille tombée n'en porte plus. */
  shadow: MeshDepthMaterial;
}

/** Fleurs d'une plante : hors saison, ou si la plante est trop jeune, elles ne sont pas dessinées. */
export interface Flowers {
  mesh: Mesh;
  blooming: Blooming;
  /** Première année où la plante est assez grande pour fleurir. */
  fromYear: number;
}

/** Durée pendant laquelle les jeunes feuilles foncent, en mois. */
const DARKENING_MONTHS = 1.5;

const progress = (month: number, [start, end]: [number, number]) =>
  Math.min(1, Math.max(0, (month - start) / (end - start)));

/**
 * État du feuillage : parts de feuilles nouvelles et tombées, avancement de la couleur d'automne,
 * et du vert tendre. Les feuilles qui ne sont pas nouvelles sont celles de l'automne.
 */
export function foliageState(calendar: Calendar, month: number) {
  const { out_months: out, turn_months: turn, fall_months: fall, kept_share: kept } = calendar;
  if (month >= turn[0]) {
    return {
      fresh: 0,
      turned: progress(month, turn),
      fallen: progress(month, fall) * (1 - kept),
      tender: 0,
    };
  }
  return {
    fresh: progress(month, out),
    turned: 1,
    fallen: 1 - kept,
    tender: 1 - progress(month, [out[1], out[1] + DARKENING_MONTHS]),
  };
}

/** Parts de fleurs ouvertes et tombées. Une floraison d'hiver continue après le 1er janvier. */
export function bloomState({ open_months: open, fade_months: fade }: Blooming, month: number) {
  const since = month < open[0] ? month + 12 : month;
  return { opened: progress(since, open), faded: progress(since, fade) };
}

/** Montre ou cache les fleurs d'une plante ; rend vrai si elle est en fleurs. */
export function showFlowers({ mesh, blooming, fromYear }: Flowers, month: number, year: number) {
  const { opened, faded } = bloomState(blooming, month);
  // Année où cette floraison a commencé : une plante n'entre pas en fleurs au milieu de l'hiver.
  const began = month < blooming.open_months[0] ? year - 1 : year;
  mesh.visible = opened > 0 && faded < 1 && (fromYear === 0 || began >= fromYear);
  return mesh.visible;
}

/** Fleurs portées par un maillage ; rien s'il s'agit de bois ou de feuilles. */
export function findFlowers(material: Material, mesh: Mesh): Flowers | undefined {
  const blooming = material.userData.blooming as Blooming | undefined;
  if (!blooming) return;
  // Le nœud de la plante est le groupe de ses maillages.
  return { mesh, blooming, fromYear: mesh.parent?.userData.flowers_from_year ?? 0 };
}

const VERTEX = `
attribute float _rank;
varying float vRank;
`;

const FRAGMENT = `
varying float vRank;
uniform float seasonFresh;
uniform float seasonTurned;
uniform float seasonFallen;
uniform float seasonTender;
uniform float seasonLuminance;
uniform vec3 seasonColor;
`;

// Le brun du rameau dessiné dans l'image ne change pas : il reste visible sans ses feuilles.
const FRAGMENT_SEASON = `
#include <map_fragment>
{
  vec3 leaf = diffuseColor.rgb;
  float leafy = smoothstep(-0.18, -0.04, (leaf.g - leaf.r) / max(leaf.g + leaf.r, 1e-4));
  if (vRank < seasonFresh) {
    diffuseColor.rgb *= mix(vec3(1.0), vec3(1.35, 1.2, 0.8), seasonTender * leafy);
  } else {
    float turned = smoothstep(0.0, 1.0, 1.5 * seasonTurned - 0.5 * vRank);
    float shade = dot(leaf, vec3(0.2126, 0.7152, 0.0722)) / seasonLuminance;
    diffuseColor.rgb = mix(leaf, seasonColor * shade, turned * leafy);
    if (vRank < seasonFallen) diffuseColor.a *= 1.0 - leafy;
  }
}
`;

const FLOWER_FRAGMENT = `
varying float vRank;
uniform float bloomOpened;
uniform float bloomFaded;
`;

// Les premières fleurs ouvertes sont les premières tombées.
const FLOWER_SEASON = `
#include <map_fragment>
if (vRank >= bloomOpened || vRank < bloomFaded) discard;
`;

type Uniforms = Record<string, { value: unknown }>;

/** Programmes d'affichage et d'ombre d'une matière qui change avec le mois. */
function seasonal(key: string, uniforms: Uniforms, head: string, body: string) {
  const apply = (shader: Shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader =
      VERTEX +
      shader.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nvRank = _rank;");
    shader.fragmentShader =
      head + shader.fragmentShader.replace("#include <map_fragment>", body);
  };
  const shadow = new MeshDepthMaterial();
  shadow.onBeforeCompile = apply;
  shadow.customProgramCacheKey = () => key;
  return { key, apply, shadow };
}

/** Prépare les saisons d'une matière ; rien si la scène ne lui donne pas de calendrier. */
export function createFoliage(material: Material, mesh: Mesh): Foliage | undefined {
  if (!mesh.geometry.hasAttribute("_rank")) return;
  const blooming = material.userData.blooming as Blooming | undefined;
  if (blooming) {
    const uniforms = { bloomOpened: { value: 1 }, bloomFaded: { value: 0 } };
    return {
      ...seasonal("flowers", uniforms, FLOWER_FRAGMENT, FLOWER_SEASON),
      setMonth: (month) => {
        const { opened, faded } = bloomState(blooming, month);
        uniforms.bloomOpened.value = opened;
        uniforms.bloomFaded.value = faded;
      },
    };
  }
  const calendar = material.userData.seasons as Calendar | undefined;
  if (!calendar) return;
  const uniforms = {
    seasonFresh: { value: 1 },
    seasonTurned: { value: 0 },
    seasonFallen: { value: 0 },
    seasonTender: { value: 0 },
    seasonLuminance: { value: calendar.luminance },
    seasonColor: { value: new Color().fromArray(calendar.color_linear) },
  };
  return {
    ...seasonal("seasons", uniforms, FRAGMENT, FRAGMENT_SEASON),
    setMonth: (month) => {
      const state = foliageState(calendar, month);
      uniforms.seasonFresh.value = state.fresh;
      uniforms.seasonTurned.value = state.turned;
      uniforms.seasonFallen.value = state.fallen;
      uniforms.seasonTender.value = state.tender;
    },
  };
}
