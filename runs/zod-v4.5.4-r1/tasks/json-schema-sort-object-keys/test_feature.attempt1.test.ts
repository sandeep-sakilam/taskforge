import { expect, test } from "vitest";
import * as z from "zod/v4";

const DEFAULT_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';
const SORTED_S =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}';

function makeS() {
  return z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() });
}

test("R1, R2: default and false keep declaration order, true sorts", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: empty params and undefined option give default output while true sorts", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, {}))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: undefined }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema())).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: false }))).toBe(DEFAULT_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R1: only the exact value true enables sorting; non-boolean values do not throw", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: "yes" as any }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: 1 as any }))).toBe(DEFAULT_S);
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R2: function form and instance method give the exact sorted output", () => {
  const S = makeS();
  expect(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))).toBe(SORTED_S);
  expect(JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))).toBe(SORTED_S);
});

test("R2: only order changes, keys and values stay the same", () => {
  const S = z.object({
    z: z.string().min(2).describe("zed"),
    m: z.array(z.number().int()),
    a: z.enum(["y", "x"]).optional(),
    k: z.literal("k"),
  });
  const plain = z.toJSONSchema(S);
  const sorted = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(sorted).toEqual(plain);
  expect(Object.keys(sorted.properties!)).toEqual(["a", "k", "m", "z"]);
  expect(sorted.required).toEqual(["k", "m", "z"]);
  expect(Object.keys(sorted)).toEqual(Object.keys(plain));
  expect((sorted.properties as any).a.enum).toEqual(["y", "x"]);
});

test("R2: Standard JSON Schema libraryOptions enable sorting; omitted keeps default", () => {
  const S = makeS();
  const sortedOut = S["~standard"].jsonSchema.output({
    target: "draft-2020-12",
    libraryOptions: { sortObjectKeys: true },
  });
  expect(JSON.stringify(sortedOut)).toBe(SORTED_S);
  const sortedIn = S["~standard"].jsonSchema.input({
    target: "draft-2020-12",
    libraryOptions: { sortObjectKeys: true },
  }) as any;
  expect(Object.keys(sortedIn.properties)).toEqual(["a", "b", "c"]);
  expect(JSON.stringify(S["~standard"].jsonSchema.output({ target: "draft-2020-12" }))).toBe(DEFAULT_S);
});

test("R2: user-supplied default values are not reordered", () => {
  const S = z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" });
  const out = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(out.properties)).toEqual(["a", "b"]);
  expect(JSON.stringify(out.default)).toBe('{"b":"x","a":"y"}');
  expect(Object.keys(out.default)).toEqual(["b", "a"]);
});

test("R2: the returned payload keeps its non-enumerable ~standard property", () => {
  const S = makeS();
  const out = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(Object.keys(out.properties!)).toEqual(["a", "b", "c"]);
  expect(Object.keys(out)).not.toContain("~standard");
  expect(out["~standard"]).toBeDefined();
  expect(Object.getOwnPropertyDescriptor(out, "~standard")!.enumerable).toBe(false);
});

test("R3: keys compared by UTF-16 code unit via function form", () => {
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
});

test("R3: keys compared by UTF-16 code unit via instance method", () => {
  const S = z.object({
    b: z.string(),
    B: z.string(),
    _c: z.string(),
    a10: z.string(),
    a2: z.string(),
    a1: z.string(),
  });
  const out = S.toJSONSchema({ sortObjectKeys: true });
  expect(JSON.stringify(Object.keys(out.properties!))).toBe('["B","_c","a1","a10","a2","b"]');
  expect(JSON.stringify(out.required)).toBe('["B","_c","a1","a10","a2","b"]');
});

test("R3: non-ASCII keys use code units, not locale or code points", () => {
  const S = z.object({
    "\u00e9": z.string(),
    z: z.string(),
    "\uff5e": z.string(),
    "\u{1F600}": z.string(),
    e: z.string(),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true });
  const expected = ["e", "z", "\u00e9", "\u{1F600}", "\uff5e"];
  expect(Object.keys(result.properties!)).toEqual(expected);
  expect(result.required).toEqual(expected);
});

test("R3: integer-like keys sort by code unit in required", () => {
  const S = z.object({ "10": z.string(), "9": z.string(), b: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true });
  expect(result.required).toEqual(["10", "9", "b"]);
  expect(Object.keys(result.properties!)).toEqual(["9", "10", "b"]);
});

test("R3: __proto__ shape key is emitted as own property and sorted like any key", () => {
  const shape: Record<string, z.ZodString> = {};
  for (const k of ["b", "__proto__", "A"]) {
    Object.defineProperty(shape, k, { value: z.string(), enumerable: true, writable: true, configurable: true });
  }
  const result = z.toJSONSchema(z.object(shape), { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["A", "__proto__", "b"]);
  expect(Object.prototype.hasOwnProperty.call(result.properties, "__proto__")).toBe(true);
  expect(result.required).toEqual(["A", "__proto__", "b"]);
});

test("R4: nested objects and array items are sorted", () => {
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

test("R4: objects inside unions, tuples and record values are sorted", () => {
  const S = z.object({
    u: z.union([z.object({ q: z.string(), p: z.string() }), z.string()]),
    t: z.tuple([z.object({ s: z.string(), r: z.string() })]),
    r: z.record(z.string(), z.object({ w: z.string(), v: z.string() })),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["r", "t", "u"]);
  expect(Object.keys(result.properties.u.anyOf[0].properties)).toEqual(["p", "q"]);
  expect(result.properties.u.anyOf[0].required).toEqual(["p", "q"]);
  expect(Object.keys(result.properties.t.prefixItems[0].properties)).toEqual(["r", "s"]);
  expect(result.properties.t.prefixItems[0].required).toEqual(["r", "s"]);
  expect(Object.keys(result.properties.r.additionalProperties.properties)).toEqual(["v", "w"]);
  expect(result.properties.r.additionalProperties.required).toEqual(["v", "w"]);
});

test("R4, R5: object bodies inside $defs are sorted and id is still stripped", () => {
  const Body = z.object({ q: z.string(), p: z.number() }).meta({ id: "SortBodyDef" });
  const S = z.object({ item: Body, another: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["another", "item"]);
  expect(result.properties.item).toEqual({ $ref: "#/$defs/SortBodyDef" });
  expect(Object.keys(result.$defs.SortBodyDef.properties)).toEqual(["p", "q"]);
  expect(result.$defs.SortBodyDef.required).toEqual(["p", "q"]);
  expect(result.$defs.SortBodyDef.id).toBeUndefined();
});

test("R4: io input computes required from input optionality, then sorts", () => {
  const S = z.object({
    d: z.string(),
    b: z.string().default("x"),
    a: z.string(),
    c: z.string().optional(),
  });
  const input = z.toJSONSchema(S, { io: "input", sortObjectKeys: true }) as any;
  expect(Object.keys(input.properties)).toEqual(["a", "b", "c", "d"]);
  expect(input.required).toEqual(["a", "d"]);
  const output = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(output.required).toEqual(["a", "b", "d"]);
  expect(z.toJSONSchema(S, { io: "input" }).required).toEqual(["d", "a"]);
});

test("R4: empty and all-optional objects emit no required array", () => {
  const empty = z.toJSONSchema(z.object({}), { sortObjectKeys: true }) as any;
  expect(empty.properties).toEqual({});
  expect("required" in empty).toBe(false);
  const opt = z.toJSONSchema(z.object({ b: z.string().optional(), a: z.string().optional() }), {
    sortObjectKeys: true,
  }) as any;
  expect(Object.keys(opt.properties)).toEqual(["a", "b"]);
  expect("required" in opt).toBe(false);
});

test("R5: $defs keys sorted with true, unchanged by default", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  expect(Object.keys(z.toJSONSchema(T).$defs!)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(sorted.$defs!)).toEqual(["Alpha", "Zeta"]);
  expect(sorted.$defs!.Alpha).toEqual({ type: "number" });
  expect(sorted.$defs!.Zeta).toEqual({ type: "string" });
  expect((sorted.properties as any).a).toEqual({ $ref: "#/$defs/Zeta" });
});

test("R5: draft-07 and openapi-3.0 definitions keys are sorted", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  const d7 = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" });
  expect(Object.keys(d7.definitions!)).toEqual(["Alpha", "Zeta"]);
  expect(d7.$defs).toBeUndefined();
  const oa = z.toJSONSchema(T, { sortObjectKeys: true, target: "openapi-3.0" });
  expect(Object.keys(oa.definitions!)).toEqual(["Alpha", "Zeta"]);
  expect(Object.keys(z.toJSONSchema(T, { target: "draft-07" }).definitions!)).toEqual(["Zeta", "Alpha"]);
});

test("R5: def ids are ordered by code unit", () => {
  const T = z.object({
    a: z.string().meta({ id: "lower" }),
    b: z.number().meta({ id: "Upper" }),
    c: z.boolean().meta({ id: "_under" }),
  });
  const result = z.toJSONSchema(T, { sortObjectKeys: true });
  expect(Object.keys(result.$defs!)).toEqual(["Upper", "_under", "lower"]);
});

test("R5: draft-04 definitions keys are sorted", () => {
  const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
  const d4 = z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-04" });
  expect(Object.keys(d4.definitions!)).toEqual(["Alpha", "Zeta"]);
});

const R6_EXPECTED =
  '{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"$ref":"#/$defs/__schema0"},"b":{"$ref":"#/$defs/__schema0"},"c":{"$ref":"#/$defs/__schema1"},"d":{"$ref":"#/$defs/__schema1"}},"required":["a","b","c","d"],"additionalProperties":false,"$defs":{"__schema0":{"type":"string"},"__schema1":{"type":"number"}}}';

test("R6: auto-generated ids do not depend on declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const B = z.object({ a: s, b: s, c: n, d: n });
  const opts = { reused: "ref", sortObjectKeys: true } as const;
  expect(JSON.stringify(z.toJSONSchema(A, opts))).toBe(R6_EXPECTED);
  expect(JSON.stringify(z.toJSONSchema(B, opts))).toBe(R6_EXPECTED);
  expect(JSON.stringify(A.toJSONSchema(opts))).toBe(R6_EXPECTED);
});

test("R6: without the option auto ids follow declaration order", () => {
  const s = z.string();
  const n = z.number();
  const A = z.object({ c: n, b: s, d: n, a: s });
  const plain = z.toJSONSchema(A, { reused: "ref" }) as any;
  expect(plain.properties.c).toEqual({ $ref: "#/$defs/__schema0" });
  expect(plain.$defs.__schema0).toEqual({ type: "number" });
  expect(JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true }))).toBe(R6_EXPECTED);
});

test("R6: cycle break points do not depend on declaration order", () => {
  const build = (aFirst: boolean) => {
    const A: any = z.object({
      get next() {
        return B.optional();
      },
      v: z.string(),
    });
    const B: any = z.object({
      get next() {
        return A.optional();
      },
      w: z.number(),
    });
    return aFirst ? z.object({ a: A, b: B }) : z.object({ b: B, a: A });
  };
  const one = z.toJSONSchema(build(true), { sortObjectKeys: true });
  const two = z.toJSONSchema(build(false), { sortObjectKeys: true });
  expect(JSON.stringify(two)).toBe(JSON.stringify(one));
  expect(Object.keys(two.properties!)).toEqual(["a", "b"]);
});

test("R6: cycles throw reports the path reached in sorted order with the same message", () => {
  const A: any = z.object({
    get self() {
      return A;
    },
  });
  const Root = z.object({ y: A, x: A });
  expect(() => z.toJSONSchema(Root, { cycles: "throw" })).toThrow(
    'Cycle detected: #/properties/y/properties/self/<root>\n\nSet the `cycles` parameter to `"ref"` to resolve cyclical schemas with defs.'
  );
  expect(() => z.toJSONSchema(Root, { cycles: "throw", sortObjectKeys: true })).toThrow(
    'Cycle detected: #/properties/x/properties/self/<root>\n\nSet the `cycles` parameter to `"ref"` to resolve cyclical schemas with defs.'
  );
});

test("R6: registry schemaN ids follow sorted walk order", () => {
  const s = z.string();
  const n = z.number();
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ c: n, b: s, d: n, a: s }), { id: "Root" });
  const result = z.toJSONSchema(reg, { reused: "ref", sortObjectKeys: true }) as any;
  expect(Object.keys(result.schemas.Root.properties)).toEqual(["a", "b", "c", "d"]);
  expect(result.schemas.Root.properties.a).toEqual({ $ref: "__shared#/$defs/schema0" });
  expect(result.schemas.Root.properties.c).toEqual({ $ref: "__shared#/$defs/schema1" });
  expect(result.schemas.__shared.$defs).toEqual({ schema0: { type: "string" }, schema1: { type: "number" } });
  expect(Object.keys(result.schemas.__shared.$defs)).toEqual(["schema0", "schema1"]);
});

test("R7: intersection-folded object is sorted", () => {
  const S = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(result.allOf).toBeUndefined();
  expect(Object.keys(result.properties)).toEqual(["a", "b", "c", "d"]);
  expect(result.required).toEqual(["a", "b", "c", "d"]);
  expect(result.additionalProperties).toBe(false);
});

test("R7: without the option the folded object keeps declaration order", () => {
  const S = z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() }));
  const plain = z.toJSONSchema(S) as any;
  expect(plain.allOf).toBeUndefined();
  expect(Object.keys(plain.properties)).toEqual(["d", "b", "c", "a"]);
  expect(plain.required).toEqual(["d", "b", "c", "a"]);
  const sorted = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(sorted.properties)).toEqual(["a", "b", "c", "d"]);
});

test("R7: nested intersection inside a property is folded and sorted", () => {
  const Inner = z.object({ z: z.string(), x: z.number() }).and(z.object({ y: z.string(), w: z.boolean() }));
  const S = z.object({ k: Inner, j: z.string() });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["j", "k"]);
  expect(result.properties.k.allOf).toBeUndefined();
  expect(Object.keys(result.properties.k.properties)).toEqual(["w", "x", "y", "z"]);
  expect(result.properties.k.required).toEqual(["w", "x", "y", "z"]);
});

test("R8: registry form sorts root schemas and __shared $defs", () => {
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
  const reg = z.registry<{ id: string }>();
  reg.add(
    z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }),
    { id: "Root" }
  );
  const plain = z.toJSONSchema(reg).schemas as any;
  expect(Object.keys(plain.Root.properties)).toEqual(["b", "a", "c"]);
  expect(Object.keys(plain.__shared.$defs)).toEqual(["Zeta", "Alpha"]);
  const sorted = z.toJSONSchema(reg, { sortObjectKeys: true }).schemas as any;
  expect(Object.keys(sorted.__shared.$defs)).toEqual(["Alpha", "Zeta"]);
});

test("R8: registry draft-07 sorts __shared definitions and keeps top-level schema order", () => {
  const reg = z.registry<{ id: string }>();
  reg.add(z.object({ y: z.string(), x: z.number().meta({ id: "Zeta" }) }), { id: "Zroot" });
  reg.add(z.object({ q: z.boolean().meta({ id: "Alpha" }), p: z.string() }), { id: "Aroot" });
  const { schemas } = z.toJSONSchema(reg, { sortObjectKeys: true, target: "draft-07" }) as any;
  expect(Object.keys(schemas)).toEqual(["Zroot", "Aroot", "__shared"]);
  expect(Object.keys(schemas.Zroot.properties)).toEqual(["x", "y"]);
  expect(Object.keys(schemas.Aroot.properties)).toEqual(["p", "q"]);
  expect(Object.keys(schemas.__shared.definitions)).toEqual(["Alpha", "Zeta"]);
});

test("R8: registry uri param combines with sorting", () => {
  const reg = z.registry<{ id: string }>();
  const Leaf = z.object({ n: z.string(), m: z.string() });
  reg.add(Leaf, { id: "Leaf" });
  reg.add(z.object({ z: Leaf, y: z.string() }), { id: "Root" });
  const { schemas } = z.toJSONSchema(reg, {
    sortObjectKeys: true,
    uri: (id) => `https://example.com/${id}.json`,
  }) as any;
  expect(Object.keys(schemas)).toEqual(["Leaf", "Root"]);
  expect(Object.keys(schemas.Root.properties)).toEqual(["y", "z"]);
  expect(schemas.Root.properties.z).toEqual({ $ref: "https://example.com/Leaf.json" });
  expect(Object.keys(schemas.Leaf.properties)).toEqual(["m", "n"]);
  expect(schemas.Leaf.$id).toBe("https://example.com/Leaf.json");
});

test("R2, R4: examples, enum values and record enum required keep their order", () => {
  const S = z
    .object({
      r: z.record(z.enum(["b", "a"]), z.string()),
      e: z.enum(["y", "x"]),
    })
    .meta({ examples: [{ r: { b: "1", a: "2" }, e: "y" }] });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["e", "r"]);
  expect(result.properties.e.enum).toEqual(["y", "x"]);
  expect(result.properties.r.required).toEqual(["b", "a"]);
  expect(Object.keys(result.examples[0])).toEqual(["r", "e"]);
  expect(Object.keys(result.examples[0].r)).toEqual(["b", "a"]);
});

test("R4: keywords supplied through meta are not reordered", () => {
  const S = z.object({
    inner: z.object({ d: z.string(), c: z.string() }).meta({ required: ["d", "c"] } as any),
    b: z.string(),
  });
  const result = z.toJSONSchema(S, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["b", "inner"]);
  expect(Object.keys(result.properties.inner.properties)).toEqual(["c", "d"]);
  expect(result.properties.inner.required).toEqual(["d", "c"]);
});

test("R4: anything written by the override callback is left as written", () => {
  const Inner = z.object({ q: z.string(), p: z.string() });
  const S = z.object({ y: Inner, x: z.string() });
  const result = z.toJSONSchema(S, {
    sortObjectKeys: true,
    override: (ctx) => {
      if (ctx.zodSchema === (Inner as any)) {
        ctx.jsonSchema.properties = { z: { type: "string" }, w: { type: "string" } };
        ctx.jsonSchema.required = ["z", "w"];
      }
    },
  }) as any;
  expect(Object.keys(result.properties)).toEqual(["x", "y"]);
  expect(Object.keys(result.properties.y.properties)).toEqual(["z", "w"]);
  expect(result.properties.y.required).toEqual(["z", "w"]);
});

test("R4: unrepresentable error unchanged and unrepresentable any combines with sorting", () => {
  const S = z.object({ b: z.bigint(), a: z.string() });
  expect(() => z.toJSONSchema(S, { sortObjectKeys: true })).toThrow("BigInt cannot be represented in JSON Schema");
  const result = z.toJSONSchema(S, { sortObjectKeys: true, unrepresentable: "any" }) as any;
  expect(Object.keys(result.properties)).toEqual(["a", "b"]);
  expect(result.properties.b).toEqual({});
});

test("R5: duplicate id detection throws the same error with sorting on", () => {
  const S = z.object({
    b: z.string().meta({ id: "DupSortId" }),
    a: z.number().meta({ id: "DupSortId" }),
  });
  const msg =
    'Duplicate schema id "DupSortId" detected during JSON Schema conversion. Two different schemas cannot share the same id when converted together.';
  expect(() => z.toJSONSchema(S)).toThrow(msg);
  expect(() => z.toJSONSchema(S, { sortObjectKeys: true })).toThrow(msg);
  const ok = z.object({ b: z.string().meta({ id: "UniqB" }), a: z.number().meta({ id: "UniqA" }) });
  expect(Object.keys(z.toJSONSchema(ok, { sortObjectKeys: true }).$defs!)).toEqual(["UniqA", "UniqB"]);
});

test("R6: id-less recursive root still self-references with # under sorting", () => {
  const Node: any = z.object({
    value: z.string(),
    get children() {
      return z.array(Node);
    },
  });
  const result = z.toJSONSchema(Node, { sortObjectKeys: true }) as any;
  expect(Object.keys(result.properties)).toEqual(["children", "value"]);
  expect(result.properties.children.items).toEqual({ $ref: "#" });
  expect(result.$defs).toBeUndefined();
});
