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

type Shader = Parameters<Material["onBeforeCompile"]>[0];

export interface Foliage {
  setMonth: (month: number) => void;
  /** Ajoute les saisons au programme d'affichage de la matière. */
  apply: (shader: Shader) => void;
  /** Matière des ombres : une feuille tombée n'en porte plus. */
  shadow: MeshDepthMaterial;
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

/** Prépare les saisons d'une matière ; rien si la scène ne lui donne pas de calendrier. */
export function createFoliage(material: Material, mesh: Mesh): Foliage | undefined {
  const calendar = material.userData.seasons as Calendar | undefined;
  if (!calendar || !mesh.geometry.hasAttribute("_rank")) return;
  const uniforms = {
    seasonFresh: { value: 1 },
    seasonTurned: { value: 0 },
    seasonFallen: { value: 0 },
    seasonTender: { value: 0 },
    seasonLuminance: { value: calendar.luminance },
    seasonColor: { value: new Color().fromArray(calendar.color_linear) },
  };
  const apply = (shader: Shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader =
      VERTEX +
      shader.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nvRank = _rank;");
    shader.fragmentShader =
      FRAGMENT + shader.fragmentShader.replace("#include <map_fragment>", FRAGMENT_SEASON);
  };
  const shadow = new MeshDepthMaterial();
  shadow.onBeforeCompile = apply;
  return {
    apply,
    shadow,
    setMonth: (month) => {
      const state = foliageState(calendar, month);
      uniforms.seasonFresh.value = state.fresh;
      uniforms.seasonTurned.value = state.turned;
      uniforms.seasonFallen.value = state.fallen;
      uniforms.seasonTender.value = state.tender;
    },
  };
}
