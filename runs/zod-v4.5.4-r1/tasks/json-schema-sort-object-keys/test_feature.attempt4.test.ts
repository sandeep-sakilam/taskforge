import { expect, test } from "vitest";
import * as z from "zod/v4";

const DEFAULT_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';
const SORTED_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';

function makeS() {
  return z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() });
}

// Deep clone that sorts every `required` array, so that two outputs which differ only by
// the order of `properties` keys / `required` entries compare equal with `toEqual`.
function sortRequiredDeep(value: any): any {
  if (Array.isArray(value)) return value.map(sortRequiredDeep);
  if (value && typeof value === "object") {
    const out: any = {};
    for (const key of Object.keys(value)) {
      const v = value[key];
      if (key === "required" && Array.isArray(v)) out[key] = [...v].sort();
      else out[key] = sortRequiredDeep(v);
    }
    return out;
  }
  return value;
}

test("R1, R2: default output is unchanged and sortObjectKeys: true sorts properties", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: empty params and undefined option keep declaration order", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, {}))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: undefined }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema())).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: only the exact value true enables sorting; other values do not throw", () => {
  const S = makeS();
  for (const v of ["yes", 1, "true", null, {}] as any[]) {
    expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: v }))).toBe(DEFAULT_S);
  }
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1, R2: default output unchanged for other targets while sorting applies there too", () => {
  const S = makeS();
  const d7 = z.toJSONSchema(S, { target: "draft-07" });
  expect(Object.keys(d7.properties!)).toEqual(["b", "a", "c"]);
  expect(d7.$schema).toBe("http://json-schema.org/draft-07/schema#");
  const d7s = z.toJSONSchema(S, { target: "draft-07", sortObjectKeys: true });
  expect(Object.keys(d7s.properties!)).toEqual(["a", "b", "c"]);
  expect(d7s.$schema).toBe("http://json-schema.org/draft-07/schema#");
  const oa = z.toJSONSchema(S, { target: "openapi-3.0", sortObjectKeys: true });
  expect(Object.keys(oa.properties!)).toEqual(["a", "b", "c"]);
  expect(oa.$schema).toBeUndefined();
});

test("R2: instance method returns the same result as z.toJSONSchema with the option", () => {
  const S = makeS();
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(
    JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))
  );
});

test("R2: only order changes - same keys and values as the default output", () => {
  const S = z.object({
    z: z.string().min(2).describe("zed"),
    m: z.object({ y: z.number().int(), x: z.literal("q") }),
    k: z.array(z.boolean()).optional(),
    j: z.enum(["b", "a"]),
  });
  const plain = z.toJSONSchema(S);
  const sorted = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(sorted.properties!)).toEqual(["j", "k", "m", "z"]);
  expect(sorted.required).toEqual(["j", "m", "z"]);
  expect(Object.keys((sorted.properties as any).m.properties)).toEqual(["x", "y"]);
  expect((sorted.properties as any).m.required).toEqual(["x", "y"]);
  expect(sortRequiredDeep(sorted)).toEqual(sortRequiredDeep(plain));
  // top-level keyword order is not affected
  expect(Object.keys(sorted)).toEqual(Object.keys(plain));
});

test("R2: returned payload keeps its non-enumerable ~standard property", () => {
  const S = makeS();
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(JSON.stringify(out)).toBe(SORTED_S);
  expect(Object.keys(out)).not.toContain("~standard");
  expect(out["~standard"]).toBeDefined();
  expect(typeof out["~standard"].jsonSchema.output).toBe("function");
});

test("R2: Standard JSON Schema methods honour libraryOptions.sortObjectKeys", () => {
  const S = makeS();
  const sorted = S["~standard"].jsonSchema.output({
    target: "draft-2020-12",
    libraryOptions: { sortObjectKeys: true },
  });
  expect(JSON.stringify(sorted)).toBe(SORTED_S);
  const plain = S["~standard"].jsonSchema.output({ target: "draft-2020-12" });
  expect(JSON.stringify(plain)).toBe(DEFAULT_S);
  const input = S["~standard"].jsonSchema.input({
    target: "draft-2020-12",
    libraryOptions: { sortObjectKeys: true },
  });
  expect(Object.keys((input as any).properties)).toEqual(["a", "b", "c"]);
  expect((input as any).required).toEqual(["b", "c"]);
});

test("R2: user-supplied default, examples, const, enum values are not reordered", () => {
  const S = z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" });
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties!)).toEqual(["a", "b"]);
  expect(out.required).toEqual(["a", "b"]);
  expect(JSON.stringify(out.default)).toBe('{"b":"x","a":"y"}');
  expect(Object.keys(out.default as any)).toEqual(["b", "a"]);

  const E = z
    .object({ d: z.enum(["z", "y", "x"]), c: z.literal("v") })
    .meta({ examples: [{ d: "z", c: "v" }] } as any);
  const eo = z.toJSONSchema(E, { sortObjectKeys: true });
  expect(Object.keys(eo.properties!)).toEqual(["c", "d"]);
  expect((eo.properties as any).d.enum).toEqual(["z", "y", "x"]);
  expect(Object.keys((eo as any).examples[0])).toEqual(["d", "c"]);
});

test("R2: keywords supplied via .meta() named properties/required keep their order", () => {
  const M = z.object({
    y: z.string().meta({ properties: { z: { type: "string" }, a: { type: "string" } }, required: ["z", "a"] } as any),
    x: z.number(),
  });
  const out = z.toJSONSchema(M, { sortObjectKeys: true });
  expect(Object.keys(out.properties!)).toEqual(["x", "y"]);
  expect(out.required).toEqual(["x", "y"]);
  const y = (out.properties as any).y;
  expect(Object.keys(y.properties)).toEqual(["z", "a"]);
  expect(y.required).toEqual(["z", "a"]);
});

test("R2: values written by the override callback are left as written", () => {
  const inner = z.object({ q: z.string(), p: z.string() });
  const S = z.object({ w: inner, v: z.string() });
  const out = z.toJSONSchema(S, {
    sortObjectKeys: true,
    override: (ctx) => {
      if (ctx.zodSchema === inner) {
        ctx.jsonSchema.properties = { zz: { type: "string" }, aa: { type: "number" } };
        ctx.jsonSchema.required = ["zz", "aa"];
      }
    },
  });
  expect(Object.keys(out.properties!)).toEqual(["v", "w"]);
  expect(out.required).toEqual(["v", "w"]);
  const w = (out.properties as any).w;
  expect(Object.keys(w.properties)).toEqual(["zz", "aa"]);
  expect(w.required).toEqual(["zz", "aa"]);
});

test("R3: keys are compared by UTF-16 code unit", () => {
  const S = z.object({
    b: z.string(),
    B: z.string(),
    _c: z.string(),
    a10: z.string(),
    a2: z.string(),
    a1: z.string(),
  });
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties!)).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  expect(out.required).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  const viaMethod = S.toJSONSchema({ sortObjectKeys: true });
  expect(Object.keys(viaMethod.properties!)).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  expect(viaMethod.required).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
});

test("R3: code-unit order for non-ASCII and surrogate keys matches Array.prototype.sort()", () => {
  const keys = ["é", "z", "\u{1F600}", "\uFF5E", "Z", "ä", "a", "-"];
  const shape: Record<string, z.ZodString> = {};
  for (const k of keys) shape[k] = z.string();
  const out = z.toJSONSchema(z.object(shape), { sortObjectKeys: true });
  const expected = [...keys].sort();
  expect(expected).toEqual(["-", "Z", "a", "z", "ä", "é", "\u{1F600}", "\uFF5E"]);
  expect(out.required).toEqual(expected);
  expect(Object.keys(out.properties!)).toEqual(expected);
});

test("R3: integer-like keys are ordered by code unit in required", () => {
  const S = z.object({ "10": z.string(), "9": z.string(), b: z.string(), a: z.string() });
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(out.required).toEqual(["10", "9", "a", "b"]);
  expect(Object.keys(out.properties!)).toEqual(["9", "10", "a", "b"]);
  expect(z.toJSONSchema(S).required).toEqual(["10", "9", "b", "a"]);
});

test("R3: a __proto__ shape key is emitted as own property and sorted like other keys", () => {
  const shape: Record<string, z.ZodType> = {};
  shape.b = z.string();
  Object.defineProperty(shape, "__proto__", {
    value: z.number(),
    enumerable: true,
    writable: true,
    configurable: true,
  });
  shape.A = z.boolean();
  const out = z.toJSONSchema(z.object(shape), { sortObjectKeys: true });
  expect(Object.keys(out.properties!)).toEqual(["A", "__proto__", "b"]);
  expect(Object.prototype.hasOwnProperty.call(out.properties, "__proto__")).toBe(true);
  expect((out.properties as any).__proto__).toEqual({ type: "number" });
  expect(out.required).toEqual(["A", "__proto__", "b"]);
});

test("R3: empty object and all-optional object emit no required, as today", () => {
  const empty = z.toJSONSchema(z.object({}), { sortObjectKeys: true });
  expect(empty.properties).toEqual({});
  expect("required" in empty).toBe(false);

  const opt = z.toJSONSchema(z.object({ b: z.string().optional(), a: z.number().optional() }), {
    sortObjectKeys: true,
  });
  expect(Object.keys(opt.properties!)).toEqual(["a", "b"]);
  expect("required" in opt).toBe(false);
});

test("R3: with io input, required follows input optionality and is sorted", () => {
  const S = z.object({
    d: z.string().default("x"),
    c: z.string(),
    b: z.number().optional(),
    a: z.string(),
  });
  const input = z.toJSONSchema(S, { io: "input", sortObjectKeys: true });
  expect(Object.keys(input.properties!)).toEqual(["a", "b", "c", "d"]);
  expect(input.required).toEqual(["a", "c"]);
  const output = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(output.required).toEqual(["a", "c", "d"]);
  expect(z.toJSONSchema(S, { io: "input" }).required).toEqual(["c", "a"]);
});

test("R4: nested objects and objects inside arrays are sorted", () => {
  const S = z.object({
    y: z.object({ q: z.string(), p: z.string() }),
    x: z.array(z.object({ n: z.string(), m: z.string() })),
  });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["x", "y"]);
  expect(out.required).toEqual(["x", "y"]);
  expect(Object.keys(out.properties.y.properties)).toEqual(["p", "q"]);
  expect(out.properties.y.required).toEqual(["p", "q"]);
  expect(Object.keys(out.properties.x.items.properties)).toEqual(["m", "n"]);
  expect(out.properties.x.items.required).toEqual(["m", "n"]);
});

test("R4: objects inside unions, tuples and record values are sorted; array order kept", () => {
  const S = z.object({
    u: z.union([z.string(), z.object({ b: z.string(), a: z.string() })]),
    t: z.tuple([z.object({ d: z.number(), c: z.number() }), z.string()]),
    r: z.record(z.string(), z.object({ f: z.boolean(), e: z.boolean() })),
  });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["r", "t", "u"]);
  expect(out.properties.u.anyOf[0]).toEqual({ type: "string" });
  expect(Object.keys(out.properties.u.anyOf[1].properties)).toEqual(["a", "b"]);
  expect(out.properties.u.anyOf[1].required).toEqual(["a", "b"]);
  expect(Object.keys(out.properties.t.prefixItems[0].properties)).toEqual(["c", "d"]);
  expect(out.properties.t.prefixItems[0].required).toEqual(["c", "d"]);
  expect(out.properties.t.prefixItems[1]).toEqual({ type: "string" });
  expect(Object.keys(out.properties.r.additionalProperties.properties)).toEqual(["e", "f"]);
  expect(out.properties.r.additionalProperties.required).toEqual(["e", "f"]);
});

test("R4: object bodies inside $defs are sorted", () => {
  const Inner = z.object({ k: z.string(), j: z.string() }).meta({ id: "InnerSortedDef" });
  const S = z.object({ w: Inner, v: z.string() });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["v", "w"]);
  expect(out.properties.w).toEqual({ $ref: "#/$defs/InnerSortedDef" });
  expect(Object.keys(out.$defs.InnerSortedDef.properties)).toEqual(["j", "k"]);
  expect(out.$defs.InnerSortedDef.required).toEqual(["j", "k"]);
  expect("id" in out.$defs.InnerSortedDef).toBe(false);
});

test("R4: record with enum keys keeps required in enum order while sibling objects sort", () => {
  const S = z.object({
    rec: z.record(z.enum(["zz", "aa", "mm"]), z.string()),
    obj: z.object({ zz: z.string(), aa: z.string() }),
  });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["obj", "rec"]);
  expect(out.properties.rec.required).toEqual(["zz", "aa", "mm"]);
  expect(out.properties.obj.required).toEqual(["aa", "zz"]);
});

test("R5: $defs are sorted by key and default order is unchanged", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T).$defs!)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(sorted.$defs!)).toEqual(["Alpha", "Zeta"]);
  expect(sorted.$defs!.Alpha).toEqual({ type: "number" });
  expect(sorted.$defs!.Zeta).toEqual({ type: "string" });
  expect(Object.keys(sorted.properties!)).toEqual(["a", "b"]);
  expect((sorted.properties as any).a).toEqual({ $ref: "#/$defs/Zeta" });
  expect((sorted.properties as any).b).toEqual({ $ref: "#/$defs/Alpha" });
});

test("R5: draft-07 and openapi-3.0 definitions are sorted by key", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  const d7 = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" });
  expect(Object.keys(d7.definitions!)).toEqual(["Alpha", "Zeta"]);
  expect("$defs" in d7).toBe(false);
  const oa = z.toJSONSchema(T, { sortObjectKeys: true, target: "openapi-3.0" });
  expect(Object.keys(oa.definitions!)).toEqual(["Alpha", "Zeta"]);
  expect(Object.keys(z.toJSONSchema(T, { target: "draft-07" }).definitions!)).toEqual(["Zeta", "Alpha"]);
});

test("R5: $defs ordering uses code-unit order and keeps JSON Pointer escaping", () => {
  const T = z.object({
    p: z.string().meta({ id: "b/x" }),
    q: z.number().meta({ id: "B" }),
    r: z.boolean().meta({ id: "a~1" }),
  });
  const out: any = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(out.$defs)).toEqual(["B", "a~1", "b/x"]);
  expect(out.properties.p).toEqual({ $ref: "#/$defs/b~1x" });
  expect(out.properties.r).toEqual({ $ref: "#/$defs/a~01" });
});

test("R6: output including auto-generated ids does not depend on declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const B = z.object({ a: s, b: s, c: n, d: n });
  const expected =
    '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"$ref":"#/$defs/__schema0"},"b":{"$ref":"#/$defs/__schema0"},"c":{"$ref":"#/$defs/__schema1"},"d":{"$ref":"#/$defs/__schema1"}},"required":["a","b","c","d"],"additionalProperties":false,"$defs":{"__schema0":{"type":"string"},"__schema1":{"type":"number"}}}';
  expect(JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true }))).toBe(expected);
  expect(JSON.stringify(z.toJSONSchema(B, { reused: "ref", sortObjectKeys: true }))).toBe(expected);
});

test("R6: without the option, auto ids follow declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const plain: any = z.toJSONSchema(A, { reused: "ref" });
  expect(plain.properties.c).toEqual({ $ref: "#/$defs/__schema0" });
  expect(plain.properties.b).toEqual({ $ref: "#/$defs/__schema1" });
  expect(plain.$defs.__schema0).toEqual({ type: "number" });
  const sorted: any = z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true });
  expect(sorted.properties.c).toEqual({ $ref: "#/$defs/__schema1" });
  expect(sorted.$defs.__schema1).toEqual({ type: "number" });
});

test("R6: nested reused shapes yield identical output regardless of declaration order", () => {
  const tag = z.string().min(1);
  const point = z.object({ y: z.number(), x: z.number() });
  const A = z.object({
    zeta: z.object({ second: tag, first: point }),
    alpha: z.array(point),
    mid: tag,
  });
  const B = z.object({
    alpha: z.array(point),
    mid: tag,
    zeta: z.object({ first: point, second: tag }),
  });
  for (const target of ["draft-2020-12", "draft-07"] as const) {
    const a = JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true, target }));
    const b = JSON.stringify(z.toJSONSchema(B, { reused: "ref", sortObjectKeys: true, target }));
    expect(a).toBe(b);
  }
  const out: any = z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["alpha", "mid", "zeta"]);
  expect(Object.keys(out.$defs)).toEqual([...Object.keys(out.$defs)].sort());
});

test("R6: cycles: throw still throws the same kind of error with sorting on", () => {
  const Node: any = z.object({
    value: z.string(),
    get next() {
      return Node.optional();
    },
  });
  const Root = z.object({ y: z.string(), x: Node });
  expect(() => z.toJSONSchema(Root, { sortObjectKeys: true, cycles: "throw" })).toThrow(/^Cycle detected: #\//);
  const ok: any = z.toJSONSchema(Root, { sortObjectKeys: true });
  expect(Object.keys(ok.properties)).toEqual(["x", "y"]);
});

test("R6: duplicate id detection throws the same message with sorting on", () => {
  const a = z.string().meta({ id: "DupSortedId" });
  const b = z.number().meta({ id: "DupSortedId" });
  const S = z.object({ b: a, a: b });
  expect(() => z.toJSONSchema(S, { sortObjectKeys: true })).toThrow(
    'Duplicate schema id "DupSortedId" detected during JSON Schema conversion. Two different schemas cannot share the same id when converted together.'
  );
  const T = z.object({ d: z.string(), c: z.string() });
  expect(Object.keys(z.toJSONSchema(T, { sortObjectKeys: true }).properties!)).toEqual(["c", "d"]);
});

test("R7: merged object from intersection folding is sorted", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const out: any = z.toJSONSchema(I, { sortObjectKeys: true });
  expect("allOf" in out).toBe(false);
  expect(Object.keys(out.properties)).toEqual(["a", "b", "c", "d"]);
  expect(out.required).toEqual(["a", "b", "c", "d"]);
  expect(out.additionalProperties).toBe(false);
});

test("R7: without the option, folded intersection keeps declaration order", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const plain: any = z.toJSONSchema(I);
  expect("allOf" in plain).toBe(false);
  expect(Object.keys(plain.properties)).toEqual(["d", "b", "c", "a"]);
  expect(plain.required).toEqual(["d", "b", "c", "a"]);
  const sorted: any = z.toJSONSchema(I, { sortObjectKeys: true });
  expect(Object.keys(sorted.properties)).toEqual(["a", "b", "c", "d"]);
});

test("R7: nested folded intersection is sorted at depth", () => {
  const I = z.object({ z: z.number(), m: z.number().optional() }).and(z.object({ k: z.string(), b: z.string() }));
  const S = z.object({ wrap: I, alpha: z.string() });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["alpha", "wrap"]);
  expect("allOf" in out.properties.wrap).toBe(false);
  expect(Object.keys(out.properties.wrap.properties)).toEqual(["b", "k", "m", "z"]);
  expect(out.properties.wrap.required).toEqual(["b", "k", "z"]);
});

test("R8: registry form sorts schema properties and __shared $defs", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }), {
    id: "Root",
  });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true });
  expect(Object.keys(schemas.Root.properties!)).toEqual(["a", "b", "c"]);
  expect(schemas.Root.required).toEqual(["a", "b", "c"]);
  expect(Object.keys(schemas.__shared.$defs!)).toEqual(["Alpha", "Zeta"]);
  expect(schemas.__shared.$defs!.Alpha).toEqual({ type: "boolean" });
  expect(schemas.__shared.$defs!.Zeta).toEqual({ type: "number" });
});

test("R8: registry form without the option keeps declaration order", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }), {
    id: "Root",
  });
  const plain = z.toJSONSchema(reg).schemas;
  expect(Object.keys(plain.Root.properties!)).toEqual(["b", "a", "c"]);
  expect(plain.Root.required).toEqual(["b", "a", "c"]);
  expect(Object.keys(plain.__shared.$defs!)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(reg, { sortObjectKeys: true }).schemas;
  expect(Object.keys(sorted.__shared.$defs!)).toEqual(["Alpha", "Zeta"]);
});

test("R8: registry top-level schemas keep insertion order; draft-07 shared definitions are sorted", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ y: z.string().meta({ id: "Yak" }), x: z.string() }), { id: "Zed" });
  reg.add(z.object({ q: z.number().meta({ id: "Bee" }), p: z.number() }), { id: "Abe" });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true, target: "draft-07" });
  expect(Object.keys(schemas)).toEqual(["Zed", "Abe", "__shared"]);
  expect(Object.keys(schemas.__shared.definitions!)).toEqual(["Bee", "Yak"]);
  expect(Object.keys(schemas.Zed.properties!)).toEqual(["x", "y"]);
  expect(Object.keys(schemas.Abe.properties!)).toEqual(["p", "q"]);
});

test("R8: registry form with uri sorts properties and keeps refs", () => {
  const reg = z.registry<{ id: string }>();
  const Shared = z.object({ n: z.string(), m: z.string() });
  reg.add(z.object({ s: Shared, r: z.string() }), { id: "One" });
  reg.add(z.object({ v: Shared, u: z.string() }), { id: "Two" });
  const { schemas } = z.toJSONSchema(reg, {
    sortObjectKeys: true,
    uri: (id) => `https://example.com/${id}.json`,
  });
  expect(schemas.One.$id).toBe("https://example.com/One.json");
  expect(Object.keys(schemas.One.properties!)).toEqual(["r", "s"]);
  expect(schemas.One.required).toEqual(["r", "s"]);
  expect(Object.keys(schemas.Two.properties!)).toEqual(["u", "v"]);
});
