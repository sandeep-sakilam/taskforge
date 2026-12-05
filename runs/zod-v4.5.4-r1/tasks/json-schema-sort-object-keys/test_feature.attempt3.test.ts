import { expect, test } from "vitest";
import * as z from "zod/v4";

const DEFAULT_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';
const SORTED_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';

function makeS() {
  return z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() });
}

// ==================== R1 ====================

test("R1, R2: default and sortObjectKeys: false keep declaration order while true sorts", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1, R2: empty params and undefined option are byte-identical to the default", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, {}))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: undefined }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema())).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1, R2: only the exact value true enables sorting; non-boolean values do not throw", () => {
  const S = makeS();
  for (const value of ["yes", 1, "true", {}, null]) {
    expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: value as any }))).toBe(DEFAULT_S);
  }
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1, R5, R7: defaults keep declaration order for $defs and folded intersections while true sorts them", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T, { sortObjectKeys: false }).$defs!)).toEqual(["Zeta", "Alpha"]);
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const plain = z.toJSONSchema(I, { sortObjectKeys: false }) as any;
  expect(Object.keys(plain.properties)).toEqual(["d", "b", "c", "a"]);
  expect(plain.required).toEqual(["d", "b", "c", "a"]);
  const sorted = z.toJSONSchema(I, { sortObjectKeys: true }) as any;
  expect(Object.keys(sorted.properties)).toEqual(["a", "b", "c", "d"]);
  expect(Object.keys(z.toJSONSchema(T, { sortObjectKeys: true }).$defs!)).toEqual(["Alpha", "Zeta"]);
});

// ==================== R2 ====================

test("R2: z.toJSONSchema and the instance method give the exact sorted output", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R2: sorting changes only order, not the set of keys or values", () => {
  const S = z.object({
    z: z.string().min(2).describe("zed"),
    m: z.array(z.number().int()),
    a: z.enum(["y", "x"]).optional(),
    k: z.literal("k"),
  });
  const plain = z.toJSONSchema(S);
  const sorted = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(sorted).toEqual(plain);
  expect(JSON.stringify(sorted)).not.toBe(JSON.stringify(plain));
  expect(Object.keys(sorted.properties!)).toEqual(["a", "k", "m", "z"]);
  expect(sorted.required).toEqual(["k", "m", "z"]);
  // enum order is not changed
  expect((sorted.properties as any).a.enum).toEqual(["y", "x"]);
});

test("R2: returned payload keeps a non-enumerable ~standard property", () => {
  const S = makeS();
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(JSON.stringify(out)).toBe(SORTED_S);
  expect(Object.keys(out)).not.toContain("~standard");
  expect(typeof (out as any)["~standard"]).toBe("object");
  expect(Object.getOwnPropertyDescriptor(out, "~standard")!.enumerable).toBe(false);
});

test("R2: Standard JSON Schema libraryOptions.sortObjectKeys sorts output and input", () => {
  const S = makeS();
  const std = (S as any)["~standard"].jsonSchema;
  expect(JSON.stringify(std.output({ target: "draft-2020-12", libraryOptions: { sortObjectKeys: true } }))).toBe(
    SORTED_S
  );
  expect(JSON.stringify(std.output({ target: "draft-2020-12" }))).toBe(DEFAULT_S);
  const input = std.input({ target: "draft-2020-12", libraryOptions: { sortObjectKeys: true } });
  expect(Object.keys(input.properties)).toEqual(["a", "b", "c"]);
  expect(input.required).toEqual(["b", "c"]);
});

test("R2: io input computes required from input optionality, then sorts", () => {
  const S = z.object({ d: z.string(), c: z.string().default("x"), b: z.number(), a: z.string().optional() });
  const input = z.toJSONSchema(S, { io: "input", sortObjectKeys: true }) as any;
  expect(Object.keys(input.properties)).toEqual(["a", "b", "c", "d"]);
  expect(input.required).toEqual(["b", "d"]);
  expect(input.properties.c).toEqual({ default: "x", type: "string" });
  const output = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(output.required).toEqual(["b", "c", "d"]);
});

test("R2: empty objects and all-optional objects emit no required array", () => {
  const empty = z.toJSONSchema(z.object({}), { sortObjectKeys: true }) as any;
  expect(empty.properties).toEqual({});
  expect("required" in empty).toBe(false);
  const opt = z.toJSONSchema(z.object({ b: z.string().optional(), a: z.string().optional() }), {
    sortObjectKeys: true,
  }) as any;
  expect(Object.keys(opt.properties)).toEqual(["a", "b"]);
  expect("required" in opt).toBe(false);
});

test("R2: user-supplied default values are not reordered", () => {
  const S = z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" });
  const out = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(out.properties)).toEqual(["a", "b"]);
  expect(JSON.stringify(out.default)).toBe('{"b":"x","a":"y"}');
  expect(Object.keys(out.default)).toEqual(["b", "a"]);
});

test("R2: examples, const and meta-supplied keywords keep their given order", () => {
  const S = z
    .object({ b: z.string(), a: z.string(), c: z.literal("c") })
    .meta({ examples: [{ b: "1", a: "2", c: "c" }], "x-order": { z: 1, a: 2 } });
  const out = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(out.properties)).toEqual(["a", "b", "c"]);
  expect(Object.keys(out.examples[0])).toEqual(["b", "a", "c"]);
  expect(Object.keys(out["x-order"])).toEqual(["z", "a"]);

  const M = z.string().meta({ properties: { z: 1, a: 2 }, required: ["z", "a"] } as any);
  const W = z.object({ y: M, x: z.string() });
  const out2 = z.toJSONSchema(W, { sortObjectKeys: true }) as any;
  expect(Object.keys(out2.properties)).toEqual(["x", "y"]);
  expect(Object.keys(out2.properties.y.properties)).toEqual(["z", "a"]);
  expect(out2.properties.y.required).toEqual(["z", "a"]);
});

test("R2: properties written by the override callback are left as written", () => {
  const Inner = z.object({ q: z.string(), p: z.string() });
  const Root = z.object({ inner: Inner, other: z.string() });
  const out = z.toJSONSchema(Root, {
    sortObjectKeys: true,
    override: (ctx) => {
      if (ctx.zodSchema === Root) {
        ctx.jsonSchema.properties = {
          zz: { type: "string" },
          inner: ctx.jsonSchema.properties!.inner!,
          aa: { type: "number" },
        };
        ctx.jsonSchema.required = ["zz", "aa"];
      }
    },
  }) as any;
  expect(Object.keys(out.properties)).toEqual(["zz", "inner", "aa"]);
  expect(out.required).toEqual(["zz", "aa"]);
  expect(Object.keys(out.properties.inner.properties)).toEqual(["p", "q"]);
});

// ==================== R3 ====================

test("R3: keys are compared by UTF-16 code unit", () => {
  const S = z.object({
    b: z.string(),
    B: z.string(),
    _c: z.string(),
    a10: z.string(),
    a2: z.string(),
    a1: z.string(),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(result.properties!)).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  expect(result.required).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  const viaMethod = S.toJSONSchema({ sortObjectKeys: true });
  expect(Object.keys(viaMethod.properties!)).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
  expect(viaMethod.required).toEqual(["B", "_c", "a1", "a10", "a2", "b"]);
});

test("R3: non-ASCII keys follow code-unit order, not code point or locale order", () => {
  const S = z.object({
    "\uFF5E": z.string(),
    "\u00E9": z.string(),
    "\u{1F600}": z.string(),
    z: z.string(),
    Z: z.string(),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true });
  const expected = ["Z", "z", "\u00E9", "\u{1F600}", "\uFF5E"];
  expect(Object.keys(result.properties!)).toEqual(expected);
  expect(result.required).toEqual(expected);
});

test("R3: integer-like keys are sorted by code unit in required", () => {
  const S = z.object({ "10": z.string(), "9": z.string(), b: z.string(), "1": z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(result.required).toEqual(["1", "10", "9", "b"]);
  const S2 = z.object({ "9": z.string(), "10": z.string() });
  expect(z.toJSONSchema(S2, { sortObjectKeys: true }).required).toEqual(["10", "9"]);
});

test("R3: a __proto__ key is emitted as an own property and sorted like any other key", () => {
  const S = z.object({ b: z.string(), ["__proto__"]: z.string(), A: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["A", "__proto__", "b"]);
  expect(Object.prototype.hasOwnProperty.call(result.properties, "__proto__")).toBe(true);
  expect(result.required).toEqual(["A", "__proto__", "b"]);
});

// ==================== R4 ====================

test("R4: sorting applies to nested objects and arrays of objects", () => {
  const S = z.object({
    y: z.object({ q: z.string(), p: z.string() }),
    x: z.array(z.object({ n: z.string(), m: z.string() })),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(result.required).toEqual(["x", "y"]);
  expect(Object.keys(result.properties.y.properties)).toEqual(["p", "q"]);
  expect(result.properties.y.required).toEqual(["p", "q"]);
  expect(Object.keys(result.properties.x.items.properties)).toEqual(["m", "n"]);
  expect(result.properties.x.items.required).toEqual(["m", "n"]);
});

test("R4: objects inside unions and tuples are sorted, branch and item order unchanged", () => {
  const U = z.union([z.object({ b: z.string(), a: z.string() }), z.object({ d: z.number(), c: z.number() })]);
  const u = z.toJSONSchema(U, { sortObjectKeys: true }) as any;
  expect(Object.keys(u.anyOf[0].properties)).toEqual(["a", "b"]);
  expect(Object.keys(u.anyOf[1].properties)).toEqual(["c", "d"]);
  expect(u.anyOf[0].required).toEqual(["a", "b"]);

  const T = z.tuple([z.object({ y: z.string(), x: z.string() }), z.object({ w: z.string(), v: z.string() })]);
  const t = z.toJSONSchema(T, { sortObjectKeys: true }) as any;
  expect(Object.keys(t.prefixItems[0].properties)).toEqual(["x", "y"]);
  expect(Object.keys(t.prefixItems[1].properties)).toEqual(["v", "w"]);
  expect(t.prefixItems[1].required).toEqual(["v", "w"]);
});

test("R4: record value schemas are sorted while enum-keyed record required keeps enum order", () => {
  const R = z.record(z.enum(["b", "a"]), z.object({ d: z.string(), c: z.string() }));
  const r = z.toJSONSchema(R, { sortObjectKeys: true }) as any;
  expect(Object.keys(r.additionalProperties.properties)).toEqual(["c", "d"]);
  expect(r.additionalProperties.required).toEqual(["c", "d"]);
  expect(r.required).toEqual(["b", "a"]);
  expect(r.propertyNames.enum).toEqual(["b", "a"]);

  const R2 = z.record(z.string(), z.object({ k: z.string(), j: z.string() }));
  const r2 = z.toJSONSchema(R2, { sortObjectKeys: true }) as any;
  expect(Object.keys(r2.additionalProperties.properties)).toEqual(["j", "k"]);
});

test("R4, R5: object bodies inside $defs are sorted", () => {
  const Inner = z.object({ q: z.string(), p: z.number() }).meta({ id: "Inner" });
  const S = z.object({ y: Inner, x: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(result.properties.y).toEqual({ $ref: "#/$defs/Inner" });
  expect(Object.keys(result.$defs.Inner.properties)).toEqual(["p", "q"]);
  expect(result.$defs.Inner.required).toEqual(["p", "q"]);
});

test("R4, R5: a root with .meta({ id }) is emitted as today with its body sorted in $defs", () => {
  const Root = z
    .object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) })
    .meta({ id: "Root" });
  const plain = z.toJSONSchema(Root) as any;
  const sorted = z.toJSONSchema(Root, { sortObjectKeys: true }) as any;
  expect(sorted.$ref).toBe(plain.$ref);
  expect(sorted.properties).toEqual(plain.properties);
  expect(sorted.$defs).toEqual(plain.$defs);
  expect(Object.keys(plain.$defs)).toEqual(["Root", "Zeta", "Alpha"]);
  expect(Object.keys(sorted.$defs)).toEqual(["Alpha", "Root", "Zeta"]);
  expect(Object.keys(sorted.$defs.Root.properties)).toEqual(["a", "b", "c"]);
  expect(sorted.$defs.Root.required).toEqual(["a", "b", "c"]);
  expect(sorted.$defs.Root.id).toBeUndefined();
});

test("R4: objects behind wrappers, catchall and nullable are sorted", () => {
  const S = z.object({
    w: z.object({ b: z.string(), a: z.string() }).nullable(),
    v: z.object({ d: z.string(), c: z.string() }).optional(),
    u: z.object({ f: z.string(), e: z.string() }).catchall(z.number()),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["u", "v", "w"]);
  expect(result.required).toEqual(["u", "w"]);
  expect(Object.keys(result.properties.w.anyOf[0].properties)).toEqual(["a", "b"]);
  expect(result.properties.w.anyOf[1]).toEqual({ type: "null" });
  expect(Object.keys(result.properties.v.properties)).toEqual(["c", "d"]);
  expect(Object.keys(result.properties.u.properties)).toEqual(["e", "f"]);
  expect(result.properties.u.additionalProperties).toEqual({ type: "number" });
});

// ==================== R5 ====================

test("R5: $defs are sorted by key only when the option is on", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T).$defs!)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(sorted.$defs!)).toEqual(["Alpha", "Zeta"]);
  expect(sorted.$defs).toEqual({ Alpha: { type: "number" }, Zeta: { type: "string" } });
  expect(sorted.properties).toEqual({ a: { $ref: "#/$defs/Zeta" }, b: { $ref: "#/$defs/Alpha" } });
});

test("R5: draft-07 and openapi-3.0 definitions are sorted", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  const d7 = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" }) as any;
  expect(Object.keys(d7.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(d7.properties.a).toEqual({ $ref: "#/definitions/Zeta" });
  const oa = z.toJSONSchema(T, { sortObjectKeys: true, target: "openapi-3.0" }) as any;
  expect(Object.keys(oa.definitions)).toEqual(["Alpha", "Zeta"]);
  const d4 = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-04" }) as any;
  expect(Object.keys(d4.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(Object.keys(z.toJSONSchema(T, { target: "draft-07" }).definitions!)).toEqual(["Zeta", "Alpha"]);
});

test("R5: def ids are ordered by code unit", () => {
  const T = z.object({
    a: z.string().meta({ id: "beta" }),
    b: z.string().meta({ id: "_x" }),
    c: z.string().meta({ id: "Gamma" }),
    d: z.string().meta({ id: "alpha" }),
  });
  const result = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(result.$defs!)).toEqual(["Gamma", "_x", "alpha", "beta"]);
});

test("R5: duplicate id detection throws the same message with sorting on", () => {
  const T = z.object({ b: z.string().meta({ id: "Zeta" }), a: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T, { sortObjectKeys: true }).$defs!)).toEqual(["Alpha", "Zeta"]);
  const D = z.object({ x: z.string().meta({ id: "Dup" }), y: z.number().meta({ id: "Dup" }) });
  expect(() => z.toJSONSchema(D, { sortObjectKeys: true })).toThrow(
    'Duplicate schema id "Dup" detected during JSON Schema conversion. Two different schemas cannot share the same id when converted together.'
  );
});

// ==================== R6 ====================

const R6_EXPECTED =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"$ref":"#/$defs/__schema0"},"b":{"$ref":"#/$defs/__schema0"},"c":{"$ref":"#/$defs/__schema1"},"d":{"$ref":"#/$defs/__schema1"}},"required":["a","b","c","d"],"additionalProperties":false,"$defs":{"__schema0":{"type":"string"},"__schema1":{"type":"number"}}}';

test("R6: auto-generated ids do not depend on declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const B = z.object({ a: s, b: s, c: n, d: n });
  expect(JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true }))).toBe(R6_EXPECTED);
  expect(JSON.stringify(z.toJSONSchema(B, { reused: "ref", sortObjectKeys: true }))).toBe(R6_EXPECTED);
});

test("R6: without the option the declaration order numbers the ids", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const plain = z.toJSONSchema(A, { reused: "ref" }) as any;
  expect(plain.properties.c).toEqual({ $ref: "#/$defs/__schema0" });
  expect(plain.$defs.__schema0).toEqual({ type: "number" });
  expect(JSON.stringify(A.toJSONSchema({ reused: "ref", sortObjectKeys: true }))).toBe(R6_EXPECTED);
});

test("R6: nested shapes in different declaration orders give identical output", () => {
  const s = z.string();
  const n = z.number();
  const b = z.boolean();
  const A = z.object({ z: z.object({ q: b, p: n }), y: s, x: n, w: b, v: s });
  const B = z.object({ v: s, w: b, x: n, y: s, z: z.object({ p: n, q: b }) });
  const opts = { reused: "ref", sortObjectKeys: true } as const;
  const a = JSON.stringify(z.toJSONSchema(A, opts));
  expect(a).toBe(JSON.stringify(z.toJSONSchema(B, opts)));
  expect(JSON.stringify(z.toJSONSchema(A, { reused: "ref" }))).not.toBe(
    JSON.stringify(z.toJSONSchema(B, { reused: "ref" }))
  );
  const parsed = JSON.parse(a);
  expect(Object.keys(parsed.properties)).toEqual(["v", "w", "x", "y", "z"]);
  expect(parsed.properties.v).toEqual({ $ref: "#/$defs/__schema0" });
  expect(parsed.$defs.__schema0).toEqual({ type: "string" });
});

test("R6: cycle errors report the path reached through sorted key order", () => {
  const NodeBA: any = z.object({
    get b() {
      return NodeBA;
    },
    get a() {
      return NodeBA;
    },
  });
  const NodeAB: any = z.object({
    get a() {
      return NodeAB;
    },
    get b() {
      return NodeAB;
    },
  });
  const message = (fn: () => unknown): string => {
    try {
      fn();
    } catch (e: any) {
      return e.message;
    }
    return "no error";
  };
  const sortedBA = message(() => z.toJSONSchema(NodeBA, { cycles: "throw", sortObjectKeys: true }));
  const sortedAB = message(() => z.toJSONSchema(NodeAB, { cycles: "throw", sortObjectKeys: true }));
  const plainAB = message(() => z.toJSONSchema(NodeAB, { cycles: "throw" }));
  expect(sortedBA).toMatch(/^Cycle detected: #\/properties\/[ab]\/<root>/);
  expect(sortedBA).toBe(sortedAB);
  expect(sortedBA).toBe(plainAB);
});

test("R6: recursive schemas with cycles: ref are independent of declaration order", () => {
  const NodeBA: any = z.object({
    name: z.string(),
    get children() {
      return z.array(NodeBA);
    },
    get b() {
      return z.object({ y: z.string(), x: NodeBA.optional() });
    },
  });
  const NodeAB: any = z.object({
    get b() {
      return z.object({ x: NodeAB.optional(), y: z.string() });
    },
    get children() {
      return z.array(NodeAB);
    },
    name: z.string(),
  });
  const a = z.toJSONSchema(NodeBA, { sortObjectKeys: true }) as any;
  const b = z.toJSONSchema(NodeAB, { sortObjectKeys: true }) as any;
  expect(JSON.stringify(a)).toBe(JSON.stringify(b));
  expect(Object.keys(a.properties)).toEqual(["b", "children", "name"]);
  expect(a.required).toEqual(["b", "children", "name"]);
  expect(Object.keys(a.properties.b.properties)).toEqual(["x", "y"]);
  expect(a.properties.b.properties.x).toEqual({ $ref: "#" });
  expect(a.properties.children.items).toEqual({ $ref: "#" });
});

// ==================== R7 ====================

test("R7: the folded intersection object is sorted", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const result = z.toJSONSchema(I, { sortObjectKeys: true }) as any;
  expect(result.allOf).toBeUndefined();
  expect(Object.keys(result.properties)).toEqual(["a", "b", "c", "d"]);
  expect(result.required).toEqual(["a", "b", "c", "d"]);
  expect(result.additionalProperties).toBe(false);
});

test("R7: without the option the folded intersection keeps member order", () => {
  const I = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const plain = z.toJSONSchema(I) as any;
  expect(Object.keys(plain.properties)).toEqual(["d", "b", "c", "a"]);
  expect(plain.required).toEqual(["d", "b", "c", "a"]);
  const sorted = I.toJSONSchema({ sortObjectKeys: true }) as any;
  expect(Object.keys(sorted.properties)).toEqual(["a", "b", "c", "d"]);
});

test("R7: nested folded intersections with optional keys are sorted", () => {
  const I = z.object({ z: z.string().optional(), m: z.number() }).and(z.object({ k: z.string(), b: z.boolean() }));
  const S = z.object({ y: I, x: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(result.properties.y.allOf).toBeUndefined();
  expect(Object.keys(result.properties.y.properties)).toEqual(["b", "k", "m", "z"]);
  expect(result.properties.y.required).toEqual(["b", "k", "m"]);
});

// ==================== R8 ====================

test("R8: registry form sorts schema properties and __shared $defs", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }), {
    id: "Root",
  });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true }) as any;
  expect(Object.keys(schemas.Root.properties)).toEqual(["a", "b", "c"]);
  expect(schemas.Root.required).toEqual(["a", "b", "c"]);
  expect(Object.keys(schemas.__shared.$defs)).toEqual(["Alpha", "Zeta"]);
  expect(schemas.__shared.$defs.Alpha).toEqual({ type: "boolean" });
  expect(schemas.__shared.$defs.Zeta).toEqual({ type: "number" });
});

test("R8: registry without the option keeps declaration order", () => {
  const make = () => {
    const reg = z.registry<{ id: string }>();
    reg.add(z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }), {
      id: "Root",
    });
    return reg;
  };
  const plain = z.toJSONSchema(make()).schemas as any;
  expect(Object.keys(plain.Root.properties)).toEqual(["b", "a", "c"]);
  expect(Object.keys(plain.__shared.$defs)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(make(), { sortObjectKeys: true }).schemas as any;
  expect(Object.keys(sorted.Root.properties)).toEqual(["a", "b", "c"]);
});

test("R8: registry top-level schemas keep insertion order and draft-07 shared definitions are sorted", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ y: z.string(), x: z.number().meta({ id: "Zeta" }) }), { id: "Zed" });
  reg.add(z.object({ q: z.string().meta({ id: "Alpha" }), p: z.string() }), { id: "Abc" });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true, target: "draft-07" }) as any;
  expect(Object.keys(schemas)).toEqual(["Zed", "Abc", "__shared"]);
  expect(Object.keys(schemas.Zed.properties)).toEqual(["x", "y"]);
  expect(Object.keys(schemas.Abc.properties)).toEqual(["p", "q"]);
  expect(Object.keys(schemas.__shared.definitions)).toEqual(["Alpha", "Zeta"]);
  expect(schemas.Zed.properties.x).toEqual({ $ref: "__shared#/definitions/Zeta" });
});

test("R8: registry form with uri sorts and references other registry schemas", () => {
  const reg = z.registry<{ id: string }>();
  const User = z.object({ name: z.string(), age: z.number() });
  reg.add(User, { id: "User" });
  reg.add(z.object({ user: User, id: z.string() }), { id: "Post" });
  const { schemas } = z.toJSONSchema(reg, {
    sortObjectKeys: true,
    uri: (id) => `https://example.com/${id}.json`,
  }) as any;
  expect(Object.keys(schemas)).toEqual(["User", "Post"]);
  expect(Object.keys(schemas.User.properties)).toEqual(["age", "name"]);
  expect(Object.keys(schemas.Post.properties)).toEqual(["id", "user"]);
  expect(schemas.Post.required).toEqual(["id", "user"]);
  expect(schemas.Post.properties.user).toEqual({ $ref: "https://example.com/User.json" });
  expect(schemas.Post.$id).toBe("https://example.com/Post.json");
});
