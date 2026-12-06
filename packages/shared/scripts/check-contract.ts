/**
 * Contract check: the zod schemas in src/schemas.ts must describe exactly what the API accepts and
 * returns (packages/shared/openapi.json, exported from FastAPI). Fails on:
 * - missing or extra properties
 * - a property the API requires but the client treats as optional
 * - (responses) a property the client requires but the API may omit
 * - nullability differences (API returns null, client doesn't allow it, or vice versa)
 * - different enum values
 * Run: npm run contract -w @tnc/shared
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { ZodTypeAny } from "zod";
import * as S from "../src/schemas";

type Json = Record<string, any>;
type Dir = "request" | "response";

const here = path.dirname(fileURLToPath(import.meta.url));
const spec: Json = JSON.parse(readFileSync(path.join(here, "../openapi.json"), "utf8"));
const components: Json = spec.components.schemas;
const errors: string[] = [];

/** [zod schema, OpenAPI component(s), direction] */
const PAIRS: Array<[string, ZodTypeAny, string[], Dir]> = [
  ["Garment", S.Garment, ["Garment"], "response"],
  ["GarmentUpdate", S.GarmentUpdate, ["GarmentUpdate"], "request"],
  ["TryOnResult", S.TryOnResult, ["TryOnResult"], "response"],
  ["SuggestionItem", S.SuggestionItem, ["SuggestionItem"], "response"],
  ["OutfitSuggestions", S.OutfitSuggestions, ["OutfitSuggestions"], "response"],
  ["SavedLook", S.SavedLook, ["SavedLook"], "response"],
  ["LookDetail", S.LookDetail, ["LookDetail"], "response"],
  ["LookUpdate", S.LookUpdate, ["LookUpdate"], "request"],
  ["RenderRequest", S.RenderRequest, ["RenderRequest"], "request"],
  ["Me", S.Me, ["Me"], "response"],
  ["BodyProfile", S.BodyProfile, ["BodyProfile"], "response"],
  ["BodyProfileInput", S.BodyProfileInput, ["BodyProfileIn"], "request"],
  ["TryOnRequest", S.TryOnRequest, ["TryOnRequest-Input"], "request"],
  ["SavedLookInput", S.SavedLookInput, ["SavedLookIn"], "request"],
  ["SuggestRequest", S.SuggestRequest, ["SuggestRequest"], "request"],
  ["GarmentSource", S.GarmentSource, ["GarmentSourceUpload", "GarmentSourceLink"], "request"],
];

// ---------- zod introspection (zod v3) ----------
type Unwrapped = { node: ZodTypeAny; optional: boolean; nullable: boolean };
/** A zod .default() is optional for what the client sends (request), but always present in what the
 *  client parses (response), so it only counts as optional for requests. */
function unwrap(z: ZodTypeAny, dir: Dir): Unwrapped {
  let node = z, optional = false, nullable = false;
  for (;;) {
    const t = node._def.typeName;
    if (t === "ZodOptional") { optional = true; node = node._def.innerType; }
    else if (t === "ZodDefault") { optional ||= dir === "request"; node = node._def.innerType; }
    else if (t === "ZodNullable") { nullable = true; node = node._def.innerType; }
    else if (t === "ZodEffects") node = node._def.schema;
    else return { node, optional, nullable };
  }
}
const zodEnum = (z: ZodTypeAny): string[] | null => {
  const t = z._def.typeName;
  if (t === "ZodEnum") return [...z._def.values].sort();
  if (t === "ZodLiteral") return [String(z._def.value)];
  return null;
};

// ---------- OpenAPI helpers ----------
const resolve = (s: Json): Json => (s.$ref ? components[s.$ref.split("/").pop()!] : s);
function splitNull(s: Json): { schema: Json; nullable: boolean } {
  const variants: Json[] | undefined = s.anyOf ?? s.oneOf;
  if (variants) {
    const rest = variants.filter((v) => v.type !== "null");
    return { schema: rest.length === 1 ? rest[0]! : { anyOf: rest }, nullable: rest.length !== variants.length };
  }
  return { schema: s, nullable: s.type === "null" };
}
const apiEnum = (s: Json): string[] | null =>
  s.enum ? [...s.enum].map(String).sort() : s.const !== undefined ? [String(s.const)] : null;

// ---------- comparison ----------
function compareObject(where: string, z: ZodTypeAny, api: Json, dir: Dir) {
  if (z._def.typeName !== "ZodObject") return errors.push(`${where}: zod is ${z._def.typeName}, API is an object`);
  const shape: Record<string, ZodTypeAny> = z._def.shape();
  const props: Json = api.properties ?? {};
  const required = new Set<string>(api.required ?? []);
  for (const key of Object.keys(props)) if (!(key in shape)) errors.push(`${where}.${key}: in API, missing in zod`);
  for (const key of Object.keys(shape)) {
    if (!(key in props)) { errors.push(`${where}.${key}: in zod, missing in API`); continue; }
    const zu = unwrap(shape[key]!, dir);
    if (required.has(key) && zu.optional) errors.push(`${where}.${key}: API requires it, zod marks it optional`);
    if (dir === "response" && !required.has(key) && !zu.optional)
      errors.push(`${where}.${key}: zod requires it, API may omit it`);
    compareValue(`${where}.${key}`, zu, props[key], dir);
  }
}

function compareValue(where: string, zu: Unwrapped, apiProp: Json, dir: Dir) {
  const { schema, nullable } = splitNull(apiProp);
  if (nullable && !zu.nullable) errors.push(`${where}: API may return null, zod does not allow null`);
  if (!nullable && zu.nullable) errors.push(`${where}: zod allows null, API never sends null`);
  const target = resolve(schema);
  const zt = zu.node._def.typeName;

  const ze = zodEnum(zu.node), ae = apiEnum(target);
  if (ze || ae) {
    if (JSON.stringify(ze) !== JSON.stringify(ae)) errors.push(`${where}: enum ${JSON.stringify(ze)} vs API ${JSON.stringify(ae)}`);
    return;
  }
  if (zt === "ZodObject") return compareObject(where, zu.node, target, dir);
  if (zt === "ZodArray") {
    if (target.type !== "array") return errors.push(`${where}: zod array, API ${target.type}`);
    return compareValue(`${where}[]`, unwrap(zu.node._def.type, dir), target.items, dir);
  }
  const scalar: Record<string, string[]> = {
    ZodString: ["string"], ZodNumber: ["number", "integer"], ZodBoolean: ["boolean"],
  };
  if (scalar[zt] && !scalar[zt]!.includes(target.type)) errors.push(`${where}: zod ${zt}, API ${target.type}`);
}

for (const [name, zod, apiNames, dir] of PAIRS) {
  const missing = apiNames.filter((n) => !components[n]);
  if (missing.length) { errors.push(`${name}: API schema(s) not found: ${missing.join(", ")}`); continue; }
  if (zod._def.typeName === "ZodDiscriminatedUnion") {
    const options: ZodTypeAny[] = [...zod._def.options];
    if (options.length !== apiNames.length) errors.push(`${name}: ${options.length} zod variants vs ${apiNames.length} API`);
    options.forEach((opt, i) => compareObject(`${name}[${apiNames[i]}]`, opt, components[apiNames[i]!], dir));
  } else {
    compareObject(name, zod, components[apiNames[0]!], dir);
  }
}

if (errors.length) {
  console.error(`Contract check failed (${errors.length}): packages/shared/src/schemas.ts vs API\n`);
  for (const e of errors) console.error(`  ✗ ${e}`);
  console.error("\nFix the zod schema or the API model, then run `npm run contract:update` if the API changed.");
  process.exit(1);
}
console.log(`Contract check passed: ${PAIRS.length} models match the API.`);
