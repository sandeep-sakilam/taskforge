import { expect, test } from "vitest";
import * as z from "zod/v4";

const DEFAULT_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';
const SORTED_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';

function makeS() {
  return z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() });
}

// ---------------------------------------------------------------- R1

test("R1, R2: default and false keep declaration order while true sorts", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: empty params and undefined option are byte-identical to the default, true is not", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, {}))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: undefined }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: only the exact value true enables sorting; other values do not throw", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: "true" as any }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: 1 as any }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1, R4: default keeps nested declaration order while true sorts nested objects", () => {
  const schema = z.object({ y: z.object({ q: z.string(), p: z.string() }), x: z.string() });
  const plain: any = z.toJSONSchema(schema);
  expect(Object.keys(plain.properties)).toEqual(["y", "x"]);
  expect(Object.keys(plain.properties.y.properties)).toEqual(["q", "p"]);
  expect(plain.properties.y.required).toEqual(["q", "p"]);
  const sorted: any = z.toJSONSchema(schema, { sortObjectKeys: true });
  expect(Object.keys(sorted.properties)).toEqual(["x", "y"]);
  expect(Object.keys(sorted.properties.y.properties)).toEqual(["p", "q"]);
  expect(sorted.properties.y.required).toEqual(["p", "q"]);
});

// ---------------------------------------------------------------- R2

test("R2: function and instance method both emit the exact sorted output", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R2: only the order changes; keys, values, top-level layout and enum order are kept", () => {
  const schema = z.object({
    z: z.enum(["zz", "aa", "mm"]),
    m: z.number().int(),
    k: z.string().min(2),
    o: z.boolean().optional(),
  });
  const plain: any = z.toJSONSchema(schema);
  const sorted: any = z.toJSONSchema(schema, { sortObjectKeys: true });
  expect(sorted.properties).toEqual(plain.properties);
  expect([...sorted.required].sort()).toEqual([...plain.required].sort());
  expect(Object.keys(sorted.properties)).toEqual(["k", "m", "o", "z"]);
  expect(sorted.required).toEqual(["k", "m", "z"]);
  expect(Object.keys(sorted)).toEqual(Object.keys(plain));
  expect(sorted.properties.z.enum).toEqual(["zz", "aa", "mm"]);
});

test("R2: instance method matches z.toJSONSchema for the same combined params", () => {
  const S = z.object({
    d: z.string().default("x"),
    c: z.number().optional(),
    b: z.object({ y: z.string(), x: z.string() }),
  });
  for (const params of [
    { sortObjectKeys: true, target: "draft-07" },
    { sortObjectKeys: true, io: "input" },
    { sortObjectKeys: true, target: "openapi-3.0" },
  ] as const) {
    const fromFn: any = z.toJSONSchema(S, params as any);
    const fromMethod: any = S.toJSONSchema(params as any);
    expect(JSON.stringify(fromMethod)).toBe(JSON.stringify(fromFn));
    expect(Object.keys(fromFn.properties)).toEqual(["b", "c", "d"]);
    expect(Object.keys(fromFn.properties.b.properties)).toEqual(["x", "y"]);
  }
});

test("R2: io input computes required from input optionality and then sorts it", () => {
  const S = z.object({ z: z.string().default("x"), b: z.string(), a: z.string(), y: z.string().optional() });
  const input: any = z.toJSONSchema(S, { io: "input", sortObjectKeys: true });
  expect(Object.keys(input.properties)).toEqual(["a", "b", "y", "z"]);
  expect(input.required).toEqual(["a", "b"]);
  const output: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(output.required).toEqual(["a", "b", "z"]);
});

test("R2: Standard JSON Schema libraryOptions enable sorting; without it output is unchanged", () => {
  const S = makeS();
  const std: any = (S as any)["~standard"].jsonSchema;
  expect(JSON.stringify(std.output({ target: "draft-2020-12", libraryOptions: { sortObjectKeys: true } }))).toBe(
    SORTED_S
  );
  expect(JSON.stringify(std.output({ target: "draft-2020-12" }))).toBe(DEFAULT_S);
  expect(JSON.stringify(std.input({ target: "draft-2020-12", libraryOptions: { sortObjectKeys: true } }))).toBe(
    '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"]}'
  );
});

test("R2: returned payload keeps a non-enumerable ~standard property", () => {
  const S = makeS();
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(JSON.stringify(result)).toBe(SORTED_S);
  expect(Object.keys(result)).not.toContain("~standard");
  expect(result["~standard"]).toBeDefined();
  expect(typeof result["~standard"].jsonSchema.output).toBe("function");
});

test("R2: user-supplied default values are not reordered", () => {
  const S = z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["a", "b"]);
  expect(JSON.stringify(out.default)).toBe('{"b":"x","a":"y"}');
  expect(Object.keys(out.default)).toEqual(["b", "a"]);
});

test("R2: examples and keywords supplied through meta keep their given order", () => {
  const S = z.object({
    y: z.object({ b: z.string(), a: z.string() }).meta({ examples: [{ b: "1", a: "2" }] }),
    x: z.object({ d: z.string(), c: z.string() }).meta({ required: ["d", "c"] }),
  });
  const out: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties)).toEqual(["x", "y"]);
  expect(Object.keys(out.properties.y.properties)).toEqual(["a", "b"]);
  expect(out.properties.y.required).toEqual(["a", "b"]);
  expect(Object.keys(out.properties.y.examples[0])).toEqual(["b", "a"]);
  expect(Object.keys(out.properties.x.properties)).toEqual(["c", "d"]);
  expect(out.properties.x.required).toEqual(["d", "c"]);
});

test("R2: values written by the override callback are left as written", () => {
  const inner = z.object({ n: z.string(), m: z.string() });
  const S = z.object({ w: inner, v: z.object({ q: z.string(), p: z.string() }) });
  const out: any = z.toJSONSchema(S, {
    sortObjectKeys: true,
    override: (ctx) => {
      if (ctx.zodSchema === (inner as any)) {
        ctx.jsonSchema.required = ["n", "m"];
      }
    },
  });
  expect(Object.keys(out.properties)).toEqual(["v", "w"]);
  expect(out.properties.w.required).toEqual(["n", "m"]);
  expect(out.properties.v.required).toEqual(["p", "q"]);
});

// ---------------------------------------------------------------- R3

test("R3: keys are compared by UTF-16 code unit, not locale or numeric value", () => {
  const S = z.object({ b: z.string(), B: z.string(), _c: z.string(), a10: z.string(), a2: z.string(), a1: z.string() });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties)).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  expect(result.required).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
});

test("R3: code-unit ordering via the instance method", () => {
  const S = z.object({ b: z.string(), B: z.string(), _c: z.string(), a10: z.string(), a2: z.string(), a1: z.string() });
  const out: any = S.toJSONSchema({ sortObjectKeys: true });
  expect(JSON.stringify(Object.keys(out.properties))).toBe('["B","_c","a1","a10","a2","b"]');
  expect(JSON.stringify(out.required)).toBe('["B","_c","a1","a10","a2","b"]');
});

test("R3: non-ASCII keys follow UTF-16 code units (surrogates before U+FFFD)", () => {
  const S = z.object({
    "\uFFFD": z.string(),
    "\u{1F600}": z.string(),
    "\u00E9": z.string(),
    z: z.string(),
    Z: z.string(),
  });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  const expected = ["Z", "z", "\u00E9", "\u{1F600}", "\uFFFD"];
  expect(Object.keys(result.properties)).toEqual(expected);
  expect(result.required).toEqual(expected);
});

test("R3: __proto__ key stays an own property and sorts between uppercase and lowercase", () => {
  const S = z.object({ b: z.string(), ["__proto__"]: z.string(), A: z.string() });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.prototype.hasOwnProperty.call(result.properties, "__proto__")).toBe(true);
  expect(Object.keys(result.properties)).toEqual(["A", "__proto__", "b"]);
  expect(result.required).toEqual(["A", "__proto__", "b"]);
});

test("R3: integer-like keys are sorted by code unit in required", () => {
  const S = z.object({ "10": z.string(), "9": z.string(), b: z.string() });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(result.required).toEqual(["10", "9", "b"]);
  expect(Object.keys(result.properties).sort()).toEqual(["10", "9", "b"]);
});

test("R3, R4: empty objects and all-optional objects emit no required key", () => {
  const S = z.object({
    e: z.object({}),
    b: z.object({ y: z.string().optional(), x: z.string().optional() }),
  });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties)).toEqual(["b", "e"]);
  expect(result.properties.e).toEqual({ type: "object", properties: {}, additionalProperties: false });
  expect("required" in result.properties.e).toBe(false);
  expect(Object.keys(result.properties.b.properties)).toEqual(["x", "y"]);
  expect("required" in result.properties.b).toBe(false);
  expect(result.required).toEqual(["b", "e"]);
});

// ---------------------------------------------------------------- R4

test("R4: nested objects and array items are sorted at every depth", () => {
  const S = z.object({
    y: z.object({ q: z.string(), p: z.string() }),
    x: z.array(z.object({ n: z.string(), m: z.string() })),
  });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(Object.keys(result.properties.y.properties)).toEqual(["p", "q"]);
  expect(Object.keys(result.properties.x.items.properties)).toEqual(["m", "n"]);
  expect(result.properties.x.items.required).toEqual(["m", "n"]);
});

test("R4: objects inside unions, tuples, record values and $defs bodies are sorted", () => {
  const S = z.object({
    u: z.union([z.object({ b: z.string(), a: z.string() }), z.string()]),
    t: z.tuple([z.object({ d: z.string(), c: z.string() }), z.number()]),
    r: z.record(z.string(), z.object({ f: z.string(), e: z.string() })),
    i: z.object({ h: z.string(), g: z.string() }).meta({ id: "R4InnerDef" }),
  });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties)).toEqual(["i", "r", "t", "u"]);
  expect(Object.keys(result.properties.u.anyOf[0].properties)).toEqual(["a", "b"]);
  expect(result.properties.u.anyOf[0].required).toEqual(["a", "b"]);
  expect(result.properties.u.anyOf[1]).toEqual({ type: "string" });
  expect(Object.keys(result.properties.t.prefixItems[0].properties)).toEqual(["c", "d"]);
  expect(result.properties.t.prefixItems[1]).toEqual({ type: "number" });
  expect(Object.keys(result.properties.r.additionalProperties.properties)).toEqual(["e", "f"]);
  expect(result.properties.r.additionalProperties.required).toEqual(["e", "f"]);
  expect(result.properties.i).toEqual({ $ref: "#/$defs/R4InnerDef" });
  expect(Object.keys(result.$defs.R4InnerDef.properties)).toEqual(["g", "h"]);
  expect(result.$defs.R4InnerDef.required).toEqual(["g", "h"]);
});

test("R4: record enum-key required and union branch order are not reordered", () => {
  const S = z.object({
    r: z.record(z.enum(["b", "a", "c"]), z.object({ y: z.string(), x: z.string() })),
    u: z.union([z.number(), z.string()]),
  });
  const result: any = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties)).toEqual(["r", "u"]);
  expect(result.properties.r.required).toEqual(["b", "a", "c"]);
  expect(Object.keys(result.properties.r.additionalProperties.properties)).toEqual(["x", "y"]);
  expect(JSON.stringify(result.properties.u)).toBe(JSON.stringify(z.toJSONSchema(S).properties!.u));
});

test("R4: draft-07 tuple items and recursive self-references are sorted", () => {
  const Node: any = z.object({
    value: z.string(),
    get children() {
      return z.array(Node);
    },
  });
  const rec: any = z.toJSONSchema(Node, { sortObjectKeys: true });
  expect(Object.keys(rec.properties)).toEqual(["children", "value"]);
  expect(rec.properties.children.items).toEqual({ $ref: "#" });
  expect(rec.required).toEqual(["children", "value"]);

  const T = z.tuple([z.object({ z: z.string(), a: z.string() })]);
  const d7: any = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" });
  expect(Object.keys(d7.items[0].properties)).toEqual(["a", "z"]);
});

// ---------------------------------------------------------------- R5

test("R5: $defs keys are sorted only when the option is on", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T).$defs!)).toEqual(["Zeta", "Alpha"]);
  const sorted: any = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(sorted.$defs)).toEqual(["Alpha", "Zeta"]);
  expect(sorted.$defs.Alpha).toEqual({ type: "number" });
  expect(sorted.$defs.Zeta).toEqual({ type: "string" });
  expect(sorted.properties.a).toEqual({ $ref: "#/$defs/Zeta" });
  expect(sorted.properties.b).toEqual({ $ref: "#/$defs/Alpha" });
});

test("R5: draft-07 and openapi-3.0 definitions keys are sorted", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  const d7: any = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" });
  expect(Object.keys(d7.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(d7.$defs).toBeUndefined();
  const oa: any = z.toJSONSchema(T, { sortObjectKeys: true, target: "openapi-3.0" });
  expect(Object.keys(oa.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(Object.keys(z.toJSONSchema(T, { target: "draft-07" }).definitions!)).toEqual(["Zeta", "Alpha"]);
});

test("R5: def ids are sorted by code unit including auto-generated ids", () => {
  const shared = z.object({ s: z.string() });
  const T = z.object({
    m: shared,
    n: shared,
    k: z.string().meta({ id: "R5Beta" }),
    j: z.number().meta({ id: "r5alpha" }),
  });
  const result: any = z.toJSONSchema(T, { sortObjectKeys: true, reused: "ref" });
  expect(Object.keys(result.$defs)).toEqual(["R5Beta", "__schema0", "r5alpha"]);
  expect(result.$defs.__schema0).toEqual({
    type: "object",
    properties: { s: { type: "string" } },
    required: ["s"],
    additionalProperties: false,
  });
  expect(Object.keys(result.properties)).toEqual(["j", "k", "m", "n"]);
});

test("R5: root id is stripped and duplicate ids still throw the same error with sorting", () => {
  const Root = z.object({ y: z.string().meta({ id: "R5Y" }), x: z.string().meta({ id: "R5X" }) }).meta({ id: "R5Root" });
  const result: any = z.toJSONSchema(Root, { sortObjectKeys: true });
  expect(result.id).toBeUndefined();
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(Object.keys(result.$defs)).toEqual(["R5X", "R5Y"]);

  const Dup = z.object({ b: z.string().meta({ id: "R5Dup" }), a: z.number().meta({ id: "R5Dup" }) });
  expect(() => z.toJSONSchema(Dup, { sortObjectKeys: true })).toThrow(
    'Duplicate schema id "R5Dup" detected during JSON Schema conversion. Two different schemas cannot share the same id when converted together.'
  );
});

// ---------------------------------------------------------------- R6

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

test("R6: without the option auto-generated ids follow declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const plain: any = z.toJSONSchema(A, { reused: "ref" });
  expect(plain.properties.c).toEqual({ $ref: "#/$defs/__schema0" });
  expect(plain.$defs.__schema0).toEqual({ type: "number" });
  const sorted: any = z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true });
  expect(sorted.properties.c).toEqual({ $ref: "#/$defs/__schema1" });
  expect(sorted.$defs.__schema0).toEqual({ type: "string" });
});

test("R6: nested shapes and draft-07 output are independent of declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ z: z.object({ q: n, p: s }), y: n, x: s });
  const B = z.object({ x: s, y: n, z: z.object({ p: s, q: n }) });
  for (const target of ["draft-2020-12", "draft-07"] as const) {
    const a = JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true, target }));
    const b = JSON.stringify(z.toJSONSchema(B, { reused: "ref", sortObjectKeys: true, target }));
    expect(a).toBe(b);
  }
  const res: any = z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true });
  expect(res.properties.x).toEqual({ $ref: "#/$defs/__schema0" });
  expect(res.$defs.__schema0).toEqual({ type: "string" });
});

test("R6: cycle break points do not depend on declaration order", () => {
  function build(swap: boolean) {
    const X: any = z.object({
      v: z.string(),
      get y() {
        return z.array(Y);
      },
    });
    const Y: any = z.object({
      w: z.number(),
      get x() {
        return z.array(X);
      },
    });
    return swap ? z.object({ q: Y, p: X }) : z.object({ p: X, q: Y });
  }
  const first: any = z.toJSONSchema(build(false), { sortObjectKeys: true });
  const second: any = z.toJSONSchema(build(true), { sortObjectKeys: true });
  expect(JSON.stringify(first)).toBe(JSON.stringify(second));
  expect(Object.keys(first.properties)).toEqual(["p", "q"]);
  expect(first.properties.p).toEqual({ $ref: "#/$defs/__schema0" });
  expect(Object.keys(first.$defs)).toEqual(["__schema0"]);
  expect(() => z.toJSONSchema(build(true), { sortObjectKeys: true, cycles: "throw" })).toThrow("Cycle detected");
});

test("R6: registry shared schemaN ids follow sorted walk order", () => {
  const s = z.string();
  const n = z.number();
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ d: n, c: s, b: n, a: s }), { id: "R6Root" });
  const { schemas } = z.toJSONSchema(reg, { reused: "ref", sortObjectKeys: true }) as any;
  expect(Object.keys(schemas.R6Root.properties)).toEqual(["a", "b", "c", "d"]);
  expect(Object.keys(schemas.__shared.$defs)).toEqual(["schema0", "schema1"]);
  expect(schemas.__shared.$defs.schema0).toEqual({ type: "string" });
  expect(schemas.__shared.$defs.schema1).toEqual({ type: "number" });
  expect(schemas.R6Root.properties.a.$ref).toBe(schemas.R6Root.properties.c.$ref);
  expect(String(schemas.R6Root.properties.a.$ref).endsWith("/schema0")).toBe(true);
});

// ---------------------------------------------------------------- R7

test("R7: the merged object from intersection folding is sorted", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const result: any = z.toJSONSchema(I, { sortObjectKeys: true });
  expect(result.allOf).toBeUndefined();
  expect(Object.keys(result.properties)).toEqual(["a", "b", "c", "d"]);
  expect(result.required).toEqual(["a", "b", "c", "d"]);
  expect(result.additionalProperties).toBe(false);
});

test("R7: without the option the folded intersection keeps declaration order", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const plain: any = z.toJSONSchema(I);
  expect(Object.keys(plain.properties)).toEqual(["d", "b", "c", "a"]);
  expect(plain.required).toEqual(["d", "b", "c", "a"]);
  const sorted: any = I.toJSONSchema({ sortObjectKeys: true });
  expect(Object.keys(sorted.properties)).toEqual(["a", "b", "c", "d"]);
});

test("R7: folded intersection with optional keys, draft-07 and nested position is sorted", () => {
  const I = z
    .object({ d: z.string().optional(), b: z.string() })
    .and(z.object({ c: z.string(), a: z.string().optional() }));
  const S = z.object({ w: I, v: z.string() });
  for (const target of ["draft-2020-12", "draft-07"] as const) {
    const result: any = z.toJSONSchema(S, { sortObjectKeys: true, target });
    expect(Object.keys(result.properties)).toEqual(["v", "w"]);
    expect(result.properties.w.allOf).toBeUndefined();
    expect(Object.keys(result.properties.w.properties)).toEqual(["a", "b", "c", "d"]);
    expect(result.properties.w.required).toEqual(["b", "c"]);
  }
});

test("R7: intersection distributed over a union yields sorted branches", () => {
  const I = z.object({ z: z.string() }).and(z.union([z.object({ a: z.string() }), z.object({ m: z.string() })]));
  const result: any = z.toJSONSchema(I, { sortObjectKeys: true });
  expect(Array.isArray(result.anyOf)).toBe(true);
  expect(Object.keys(result.anyOf[0].properties)).toEqual(["a", "z"]);
  expect(result.anyOf[0].required).toEqual(["a", "z"]);
  expect(Object.keys(result.anyOf[1].properties)).toEqual(["m", "z"]);
  expect(result.anyOf[1].required).toEqual(["m", "z"]);
});

// ---------------------------------------------------------------- R8

test("R8: registry form sorts schema properties and __shared $defs", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(
    z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }),
    { id: "Root" }
  );
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true }) as any;
  expect(Object.keys(schemas.Root.properties)).toEqual(["a", "b", "c"]);
  expect(schemas.Root.required).toEqual(["a", "b", "c"]);
  expect(Object.keys(schemas.__shared.$defs)).toEqual(["Alpha", "Zeta"]);
  expect(schemas.__shared.$defs.Alpha).toEqual({ type: "boolean" });
  expect(schemas.__shared.$defs.Zeta).toEqual({ type: "number" });
});

test("R8: registry form without the option keeps declaration order", () => {
  const make = () => {
    const reg = z.registry<{ id: string }>();
    reg.add(
      z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }),
      { id: "Root" }
    );
    return reg;
  };
  const plain = z.toJSONSchema(make()).schemas as any;
  expect(Object.keys(plain.Root.properties)).toEqual(["b", "a", "c"]);
  expect(Object.keys(plain.__shared.$defs)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(make(), { sortObjectKeys: true }).schemas as any;
  expect(Object.keys(sorted.Root.properties)).toEqual(["a", "b", "c"]);
});

test("R8: top-level schemas keep registry insertion order while bodies are sorted", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ y: z.string(), x: z.string() }), { id: "Zed" });
  reg.add(z.object({ n: z.string(), m: z.string() }), { id: "Apple" });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true }) as any;
  expect(Object.keys(schemas)).toEqual(["Zed", "Apple"]);
  expect(Object.keys(schemas.Zed.properties)).toEqual(["x", "y"]);
  expect(Object.keys(schemas.Apple.properties)).toEqual(["m", "n"]);
  expect(schemas.Apple.required).toEqual(["m", "n"]);
});

test("R8: registry draft-07 __shared definitions are sorted and uri refs still work", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(
    z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }),
    { id: "Root" }
  );
  const d7 = z.toJSONSchema(reg, { sortObjectKeys: true, target: "draft-07" }).schemas as any;
  expect(Object.keys(d7.__shared.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(Object.keys(d7.Root.properties)).toEqual(["a", "b", "c"]);

  const withUri = z.toJSONSchema(reg, {
    sortObjectKeys: true,
    uri: (id) => `https://example.com/${id}.json`,
  }).schemas as any;
  expect(withUri.Root.$id).toBe("https://example.com/Root.json");
  expect(withUri.Root.properties.a).toEqual({ $ref: "https://example.com/__shared.json#/$defs/Zeta" });
  expect(Object.keys(withUri.Root.properties)).toEqual(["a", "b", "c"]);
  expect(Object.keys(withUri.__shared.$defs)).toEqual(["Alpha", "Zeta"]);
});
