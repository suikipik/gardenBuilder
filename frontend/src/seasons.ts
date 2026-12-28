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

/** Apparition puis chute. Au-delà de 12, les mois sont ceux de l'année suivante. */
export interface Blooming {
  /** Fleurs et chatons, fruits, ou pétales et feuilles au sol. Absent des anciennes scènes : fleurs. */
  kind?: "flowers" | "fruits" | "litter";
  open_months: [number, number];
  fade_months: [number, number];
  /** Passage d'une couleur à celle de l'image, et grossissement s'il y en a un. */
  ripening?: {
    turn_months: [number, number];
    swell_months: [number, number] | null;
    color_linear: [number, number, number];
    luminance: number;
  };
}

type Shader = Parameters<Material["onBeforeCompile"]>[0];

/** Feuillage, fleurs, fruits ou tapis au sol dont l'aspect dépend du mois. */
export interface Foliage {
  /** Distingue les programmes d'affichage : three.js confondrait feuilles et fleurs. */
  key: string;
  /** `year` : année de la croissance animée, comptée depuis 0. */
  setMonth: (month: number, year: number) => void;
  /** Ajoute les saisons au programme d'affichage de la matière. */
  apply: (shader: Shader) => void;
  /** Matière des ombres : une feuille tombée n'en porte plus. */
  shadow: MeshDepthMaterial;
}

/**
 * Fleurs, fruits ou tapis d'une plante : hors saison, ou si la plante est trop jeune, ils ne sont
 * pas dessinés.
 */
export interface Flowers {
  mesh: Mesh;
  blooming: Blooming;
  /** Première année où la plante est assez grande pour fleurir. */
  fromYear: number;
}

/** Durée pendant laquelle les jeunes feuilles foncent, en mois. */
const DARKENING_MONTHS = 1.5;

export const progress = (month: number, [start, end]: [number, number]) =>
  Math.min(1, Math.max(0, (month - start) / (end - start)));

/** Départ et fin en douceur : peu de chutes au début et à la fin, beaucoup au milieu. */
const eased = (share: number) => share * share * (3 - 2 * share);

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
      fallen: eased(progress(month, fall)) * (1 - kept),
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

/** Taille d'un fruit qui vient de se former, en part de sa taille finale. */
const YOUNG_FRUIT_SIZE = 0.35;

/**
 * Parts de fleurs ou de fruits apparus et tombés, taille et avancement de la couleur.
 * Une floraison d'hiver continue après le 1er janvier.
 */
export function bloomState(blooming: Blooming, month: number) {
  const { open_months: open, fade_months: fade, ripening } = blooming;
  const since = month < open[0] ? month + 12 : month;
  const swollen = ripening?.swell_months ? progress(since, ripening.swell_months) : 1;
  return {
    opened: eased(progress(since, open)),
    faded: eased(progress(since, fade)),
    size: YOUNG_FRUIT_SIZE + (1 - YOUNG_FRUIT_SIZE) * swollen,
    turned: ripening ? progress(since, ripening.turn_months) : 1,
  };
}

/** Montre ou cache les fleurs, les fruits ou le tapis d'une plante ; rend vrai s'ils se voient. */
export function showFlowers({ mesh, blooming, fromYear }: Flowers, month: number, year: number) {
  const { opened, faded } = bloomState(blooming, month);
  // Année où cette floraison a commencé : une plante n'entre pas en fleurs au milieu de l'hiver.
  const began = month < blooming.open_months[0] ? year - 1 : year;
  mesh.visible = opened > 0 && faded < 1 && (fromYear === 0 || began >= fromYear);
  return mesh.visible;
}

/** Fleurs, fruits ou tapis portés par un maillage ; rien s'il s'agit de bois ou de feuilles. */
export function findFlowers(material: Material, mesh: Mesh): Flowers | undefined {
  const blooming = material.userData.blooming as Blooming | undefined;
  if (!blooming) return;
  // Le nœud de la plante est le groupe de ses maillages ; un tapis est un maillage seul.
  const node = isLitter(mesh) ? mesh : mesh.parent;
  return { mesh, blooming, fromYear: node?.userData.flowers_from_year ?? 0 };
}

/** Vrai pour un tapis de pétales ou de feuilles, posé au ras du sol. */
export const isLitter = (mesh: Mesh) => mesh.geometry.hasAttribute("_year");

const VERTEX = `
attribute float _rank;
varying float vRank;
#ifdef LITTER
attribute float _year;
varying float vYear;
#endif
`;

const VERTEX_SEASON = `
#include <begin_vertex>
vRank = _rank;
#ifdef LITTER
vYear = _year;
#endif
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
uniform float bloomSize;
uniform float bloomTurned;
uniform float bloomLuminance;
uniform vec3 bloomColor;
#ifdef LITTER
varying float vYear;
uniform float bloomYear;
#endif
`;

// Un fruit grossit depuis son attache, en haut au milieu de sa case ; l'image en compte quatre.
// Les premières fleurs ouvertes sont les premières tombées.
const FLOWER_SEASON = `
{
  vec2 corner = floor(vMapUv * 2.0) * 0.5;
  vec2 attach = corner + vec2(0.25, 0.0);
  vec2 place = attach + (vMapUv - attach) / bloomSize;
  vec4 bloom = texture2D(map, place);
  if (any(lessThan(place, corner)) || any(greaterThan(place, corner + 0.5))) discard;
  if (vRank >= bloomOpened || vRank < bloomFaded) discard;
  #ifdef LITTER
  // La couronne n'a pas encore atteint cet endroit.
  if (vYear > bloomYear) discard;
  #endif
  float shade = min(2.0, dot(bloom.rgb, vec3(0.2126, 0.7152, 0.0722)) / bloomLuminance);
  bloom.rgb = mix(bloomColor * shade, bloom.rgb, bloomTurned);
  diffuseColor *= bloom;
}
`;

type Uniforms = Record<string, { value: unknown }>;

/** Programmes d'affichage et d'ombre d'une matière qui change avec le mois. */
function seasonal(key: string, uniforms: Uniforms, head: string, body: string, define = "") {
  const apply = (shader: Shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader =
      define + VERTEX + shader.vertexShader.replace("#include <begin_vertex>", VERTEX_SEASON);
    shader.fragmentShader =
      define + head + shader.fragmentShader.replace("#include <map_fragment>", body);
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
    const { ripening } = blooming;
    const uniforms = {
      bloomOpened: { value: 1 },
      bloomFaded: { value: 0 },
      bloomSize: { value: 1 },
      bloomTurned: { value: 1 },
      bloomLuminance: { value: ripening?.luminance ?? 1 },
      bloomColor: { value: new Color().fromArray(ripening?.color_linear ?? [1, 1, 1]) },
      bloomYear: { value: 0 },
    };
    const [key, define] = isLitter(mesh) ? ["litter", "#define LITTER\n"] : ["flowers", ""];
    return {
      ...seasonal(key, uniforms, FLOWER_FRAGMENT, FLOWER_SEASON, define),
      setMonth: (month, year) => {
        const { opened, faded, size, turned } = bloomState(blooming, month);
        uniforms.bloomOpened.value = opened;
        uniforms.bloomFaded.value = faded;
        uniforms.bloomSize.value = size;
        uniforms.bloomTurned.value = turned;
        uniforms.bloomYear.value = year + month / 12;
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
