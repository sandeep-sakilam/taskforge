import { expect, test } from "vitest";
import * as z from "zod/v4";

const CI = { caseInsensitiveKeys: true } as const;

function issuesOf(result: { success: boolean; error?: any }) {
  expect(result.success).toBe(false);
  return result.error!.issues as any[];
}

async function withGlobalJitless(fn: () => Promise<void>): Promise<void> {
  const prev = z.config().jitless;
  z.config({ jitless: true });
  try {
    await fn();
  } finally {
    z.config({ jitless: prev });
  }
}

// ---------------------------------------------------------------------------
// R1
// ---------------------------------------------------------------------------

test("R1: every case variant of a declared key maps to the shape spelling", () => {
  const s = z.object({ contentType: z.string() }, CI);
  expect(s.parse({ CONTENTTYPE: "x" })).toEqual({ contentType: "x" });
  expect(s.parse({ contenttype: "x" })).toEqual({ contentType: "x" });
  expect(s.parse({ ContentType: "x" })).toEqual({ contentType: "x" });
  expect(s.parse({ contentType: "x" })).toEqual({ contentType: "x" });
  expect(Object.keys(s.parse({ CONTENTTYPE: "x" }))).toEqual(["contentType"]);
});

test("R1: README example output and def flag", () => {
  const Headers = z.object({ contentType: z.string() }, { caseInsensitiveKeys: true });
  expect(JSON.stringify(Headers.parse({ CONTENTTYPE: "application/json" }))).toBe(
    '{"contentType":"application/json"}'
  );
  expect(JSON.stringify(Headers.parse({ contenttype: "text/plain" }))).toBe('{"contentType":"text/plain"}');
  expect(Headers.def.caseInsensitiveKeys).toBe(true);
  expect(Headers._zod.def.caseInsensitiveKeys).toBe(true);
});

test("R1: no normalisation beyond toLowerCase (hyphen / underscore do not match)", () => {
  const s = z.object({ contentType: z.string() }, CI);
  expect(issuesOf(s.safeParse({ "content-type": "x" }))).toEqual([
    {
      code: "invalid_type",
      expected: "string",
      path: ["contentType"],
      message: "Invalid input: expected string, received undefined",
    },
  ]);
  expect(issuesOf(s.safeParse({ content_type: "x" }))).toEqual([
    {
      code: "invalid_type",
      expected: "string",
      path: ["contentType"],
      message: "Invalid input: expected string, received undefined",
    },
  ]);
  // still folds plain case variants
  expect(s.parse({ CONTENTtype: "y" })).toEqual({ contentType: "y" });
});

test("R1: folding uses toLowerCase only (no multi-character folds, no trimming)", () => {
  const s = z.object({ "straße": z.string().optional() }, CI);
  expect(s.parse({ STRASSE: "x" })).toEqual({});
  expect(s.parse({ "STRAßE": "y" })).toEqual({ "straße": "y" });
  const t = z.object({ name: z.string().optional() }, CI);
  expect(t.parse({ " NAME": "x" })).toEqual({});
  expect(t.parse({ NAME: "z" })).toEqual({ name: "z" });
  const u = z.object({ äpfel: z.number() }, CI);
  expect(u.parse({ ÄPFEL: 3 })).toEqual({ äpfel: 3 });
});

test("R1: works with strictObject and looseObject factories", () => {
  expect(z.strictObject({ contentType: z.string() }, CI).parse({ CONTENTTYPE: "x" })).toEqual({
    contentType: "x",
  });
  expect(z.looseObject({ contentType: z.string() }, CI).parse({ CONTENTTYPE: "x" })).toEqual({
    contentType: "x",
  });
  expect(z.strictObject({ contentType: z.string() }, CI).def.caseInsensitiveKeys).toBe(true);
  expect(z.looseObject({ contentType: z.string() }, CI).def.caseInsensitiveKeys).toBe(true);
});

// ---------------------------------------------------------------------------
// R2
// ---------------------------------------------------------------------------

test("R2: exact-case key wins over case-folded variants", () => {
  const A = z.object({ a: z.string() }, CI);
  expect(JSON.stringify(A.parse({ A: "upper", a: "exact" }))).toBe('{"a":"exact"}');
  expect(A.parse({ a: "exact", A: "upper" })).toEqual({ a: "exact" });
  expect(A.parse({ A: "upper" })).toEqual({ a: "upper" });
});

test("R2: without exact key, first variant in for...in order wins", () => {
  const Foo = z.object({ foo: z.string() }, CI);
  expect(JSON.stringify(Foo.parse({ FOO: "1", Foo: "2" }))).toBe('{"foo":"1"}');
  expect(Foo.parse({ Foo: "2", FOO: "1" })).toEqual({ foo: "2" });
  expect(Foo.parse({ fOO: "3", FOO: "1", Foo: "2" })).toEqual({ foo: "3" });
});

test("R2, R4: exact-case key wins even when its value is invalid", () => {
  const A = z.object({ a: z.string() }, CI);
  expect(issuesOf(A.safeParse({ A: "upper", a: 5 }))).toEqual([
    {
      code: "invalid_type",
      expected: "string",
      path: ["a"],
      message: "Invalid input: expected string, received number",
    },
  ]);
  // a folded key with a valid value parses on the same schema
  expect(A.parse({ A: "upper" })).toEqual({ a: "upper" });
});

// ---------------------------------------------------------------------------
// R3
// ---------------------------------------------------------------------------

test("R3: losing case variants and other unknown keys are stripped by z.object", () => {
  const input = { A: "upper", a: "exact", Extra: 1 };
  expect(JSON.stringify(z.object({ a: z.string() }, CI).parse(input))).toBe('{"a":"exact"}');
  expect(z.object({ foo: z.string() }, CI).parse({ FOO: "1", Foo: "2", bar: 3 })).toEqual({ foo: "1" });
});

test("R3: looseObject copies unconsumed keys under their input spelling", () => {
  const input = { A: "upper", a: "exact", Extra: 1 };
  expect(JSON.stringify(z.looseObject({ a: z.string() }, CI).parse(input))).toBe(
    '{"a":"exact","A":"upper","Extra":1}'
  );
  expect(z.looseObject({ foo: z.string() }, CI).parse({ FOO: "1", Foo: "2" })).toEqual({ foo: "1", Foo: "2" });
  // the consumed variant is not copied
  const out = z.looseObject({ contentType: z.string() }, CI).parse({ CONTENTTYPE: "x", other: true });
  expect(out).toEqual({ contentType: "x", other: true });
  expect(Object.keys(out).sort()).toEqual(["contentType", "other"]);
});

test("R3: strictObject reports unconsumed keys in one unrecognized_keys issue", () => {
  const s = z.strictObject({ a: z.string() }, CI);
  const input = { A: "upper", a: "exact", Extra: 1 };
  const r = s.safeParse(input);
  expect(issuesOf(r)).toEqual([
    { code: "unrecognized_keys", keys: ["A", "Extra"], path: [], message: 'Unrecognized keys: "A", "Extra"' },
  ]);
  expect(JSON.stringify(r.error!.issues.map((i) => [i.code, i.path, i.message]))).toBe(
    '[["unrecognized_keys",[],"Unrecognized keys: \\"A\\", \\"Extra\\""]]'
  );
  // a consumed folded key is not unrecognized
  expect(s.parse({ A: "upper" })).toEqual({ a: "upper" });
});

test("R3: strictObject with a single losing variant uses the singular message", () => {
  const r = z.strictObject({ foo: z.string() }, CI).safeParse({ FOO: "1", Foo: "2" });
  expect(issuesOf(r)).toEqual([
    { code: "unrecognized_keys", keys: ["Foo"], path: [], message: 'Unrecognized key: "Foo"' },
  ]);
  // consumed variant alone is accepted by strict mode
  expect(z.strictObject({ foo: z.string() }, CI).parse({ FOO: "1" })).toEqual({ foo: "1" });
});

test("R3: unrecognized keys are listed in input spelling and input order", () => {
  const s = z.strictObject({ a: z.string() }, CI);
  expect(issuesOf(s.safeParse({ Zed: 1, A: "x", bB: 2, a: "y", Cc: 3 }))).toEqual([
    {
      code: "unrecognized_keys",
      keys: ["Zed", "A", "bB", "Cc"],
      path: [],
      message: 'Unrecognized keys: "Zed", "A", "bB", "Cc"',
    },
  ]);
  expect(issuesOf(s.safeParse({ Zed: 1, A: "x", bB: 2, Cc: 3 }))).toEqual([
    {
      code: "unrecognized_keys",
      keys: ["Zed", "bB", "Cc"],
      path: [],
      message: 'Unrecognized keys: "Zed", "bB", "Cc"',
    },
  ]);
});

test("R3: catchall validates unconsumed keys including losing variants", () => {
  const s = z.object({ a: z.string() }, CI).catchall(z.number());
  expect(issuesOf(s.safeParse({ A: "upper", a: "exact", Extra: 1 }))).toEqual([
    {
      code: "invalid_type",
      expected: "number",
      path: ["A"],
      message: "Invalid input: expected number, received string",
    },
  ]);
  expect(s.parse({ A: 2, a: "exact", Extra: 1 })).toEqual({ a: "exact", A: 2, Extra: 1 });
  // consumed variant is not seen by the catchall
  expect(s.parse({ A: "folded", Extra: 1 })).toEqual({ a: "folded", Extra: 1 });
});

// ---------------------------------------------------------------------------
// R4
// ---------------------------------------------------------------------------

test("R4: issue path uses shape spelling for a case-folded key", () => {
  const s = z.object({ contentType: z.string() }, CI);
  const r1 = s.safeParse({ CONTENTTYPE: 5 });
  expect(issuesOf(r1)).toEqual([
    {
      code: "invalid_type",
      expected: "string",
      path: ["contentType"],
      message: "Invalid input: expected string, received number",
    },
  ]);
  expect(JSON.stringify(r1.error!.issues.map((i) => [i.code, i.path, i.message]))).toBe(
    '[["invalid_type",["contentType"],"Invalid input: expected string, received number"]]'
  );
});

test("R4: missing key reports at shape-spelled path", () => {
  const s = z.object({ contentType: z.string() }, CI);
  const issues = issuesOf(s.safeParse({}));
  expect(issues).toHaveLength(1);
  expect(issues[0].path).toEqual(["contentType"]);
  expect(issues[0].message).toBe("Invalid input: expected string, received undefined");
  // and a folded key still parses on the same schema
  expect(s.parse({ contenttype: "ok" })).toEqual({ contentType: "ok" });
});

test("R4: nested issue path starts with shape spelling of the folded key", () => {
  const s = z.object({ userInfo: z.object({ age: z.number() }) }, CI);
  expect(issuesOf(s.safeParse({ USERINFO: { age: "x" } }))).toEqual([
    {
      code: "invalid_type",
      expected: "number",
      path: ["userInfo", "age"],
      message: "Invalid input: expected number, received string",
    },
  ]);
});

test("R4: refinement issues on a folded key use the shape spelling", () => {
  const s = z.object({ userName: z.string().min(3) }, CI);
  const issues = issuesOf(s.safeParse({ USERNAME: "ab" }));
  expect(issues).toHaveLength(1);
  expect(issues[0].code).toBe("too_small");
  expect(issues[0].path).toEqual(["userName"]);
});

// ---------------------------------------------------------------------------
// R5
// ---------------------------------------------------------------------------

test("R5: declared keys differing only by case, spec examples", () => {
  const s = z.object({ a: z.string().optional(), A: z.string().optional() }, CI);
  expect(s.parse({ a: "x" })).toEqual({ a: "x" });
  expect(s.parse({ a: "x", A: "y" })).toEqual({ a: "x", A: "y" });
  expect(s.parse({ a: "x", aa: "z" })).toEqual({ a: "x" });
  const t = z.object({ a: z.string().optional(), A: z.string().optional(), b: z.string().optional() }, CI);
  expect(t.parse({ a: "x", B: "w" })).toEqual({ a: "x", b: "w" });
});

test("R5: an exact match for another declared key is never folded onto a different key", () => {
  const s = z.object({ a: z.string().optional(), A: z.string().optional(), c: z.string().optional() }, CI);
  expect(s.parse({ A: "y" })).toEqual({ A: "y" });
  expect(Object.keys(s.parse({ a: "x" }))).toEqual(["a"]);
  expect(s.parse({ A: "y", C: "c" })).toEqual({ A: "y", c: "c" });
});

test("R5: remaining declared keys take untaken variants in shape order", () => {
  const s = z.object({ ab: z.string().optional(), AB: z.string().optional() }, CI);
  expect(s.parse({ Ab: "1", aB: "2" })).toEqual({ ab: "1", AB: "2" });
  expect(s.parse({ aB: "2", Ab: "1" })).toEqual({ ab: "2", AB: "1" });
  expect(s.parse({ Ab: "1" })).toEqual({ ab: "1" });
  expect(s.parse({ AB: "9", Ab: "1" })).toEqual({ ab: "1", AB: "9" });
});

test("R5, R3: declared keys differing by case do not throw and leftovers follow strict mode", () => {
  const make = () => z.strictObject({ a: z.string().optional(), A: z.string().optional() }, CI);
  expect(make).not.toThrow();
  expect(issuesOf(make().safeParse({ a: "x", aa: "z" }))).toEqual([
    { code: "unrecognized_keys", keys: ["aa"], path: [], message: 'Unrecognized key: "aa"' },
  ]);
  const s = z.strictObject({ ab: z.string().optional(), AB: z.string().optional() }, CI);
  expect(issuesOf(s.safeParse({ Ab: "1", aB: "2", AB_: 3, ab: "0" }))).toEqual([
    { code: "unrecognized_keys", keys: ["aB", "AB_"], path: [], message: 'Unrecognized keys: "aB", "AB_"' },
  ]);
  expect(s.parse({ ab: "0", aB: "2" })).toEqual({ ab: "0", AB: "2" });
});

// ---------------------------------------------------------------------------
// R6
// ---------------------------------------------------------------------------

test("R6: without the option keys stay case-sensitive while the flagged schema folds", () => {
  const plain = z.object({ contentType: z.string() });
  const issues = issuesOf(plain.safeParse({ CONTENTTYPE: "x" }));
  expect(issues).toHaveLength(1);
  expect(issues[0].path).toEqual(["contentType"]);
  expect(issues[0].message).toBe("Invalid input: expected string, received undefined");
  expect(plain.def.caseInsensitiveKeys).toBeUndefined();

  const flagged = z.object({ contentType: z.string() }, CI);
  expect(flagged.safeParse({ CONTENTTYPE: "x" }).success).toBe(true);
});

test("R6: caseInsensitiveKeys false / undefined keeps exact-case behaviour", () => {
  const off = z.object({ contentType: z.string() }, { caseInsensitiveKeys: false });
  expect(off.parse({ contentType: "x", CONTENTTYPE: "y" })).toEqual({ contentType: "x" });
  expect(off.safeParse({ CONTENTTYPE: "y" }).success).toBe(false);
  const undef = z.object({ contentType: z.string() }, { caseInsensitiveKeys: undefined });
  expect(undef.safeParse({ CONTENTTYPE: "y" }).success).toBe(false);
  expect(z.looseObject({ a: z.string() }, { caseInsensitiveKeys: false }).parse({ a: "x", A: "y" })).toEqual({
    a: "x",
    A: "y",
  });

  const on = z.object({ contentType: z.string() }, { caseInsensitiveKeys: true });
  expect(on.parse({ CONTENTTYPE: "y" })).toEqual({ contentType: "y" });
});

test("R6: only boolean true turns the feature on", () => {
  for (const v of [1, "true", "yes", {}]) {
    const s = z.object({ a: z.string() }, { caseInsensitiveKeys: v as any });
    expect(s.safeParse({ A: "x" }).success).toBe(false);
  }
  expect(z.object({ a: z.string() }, { caseInsensitiveKeys: true }).parse({ A: "x" })).toEqual({ a: "x" });
});

test("R6: default strict/loose objects keep exact-case unknown-key handling", () => {
  const strictPlain = z.strictObject({ a: z.string() });
  expect(issuesOf(strictPlain.safeParse({ A: "x", a: "y" }))).toEqual([
    { code: "unrecognized_keys", keys: ["A"], path: [], message: 'Unrecognized key: "A"' },
  ]);
  expect(z.looseObject({ a: z.string() }).parse({ A: "x", a: "y" })).toEqual({ a: "y", A: "x" });

  // flagged strict accepts a single folded key
  expect(z.strictObject({ a: z.string() }, CI).parse({ A: "x" })).toEqual({ a: "x" });
});

test("R6: string params behave as today and leave the flag unset; object params with error still fold", () => {
  const withMsg = z.object({ a: z.string() }, "custom message");
  expect(withMsg.def.caseInsensitiveKeys).toBeUndefined();
  expect(withMsg.safeParse({ A: "x" }).success).toBe(false);
  expect(issuesOf(withMsg.safeParse("x"))[0].message).toBe("custom message");

  const flagged = z.object({ a: z.string() }, { caseInsensitiveKeys: true, error: "bad object" });
  expect(flagged.parse({ A: "x" })).toEqual({ a: "x" });
  expect(issuesOf(flagged.safeParse("x"))).toEqual([
    { code: "invalid_type", expected: "object", path: [], message: "bad object" },
  ]);
});

test("R6: non-object input is rejected unchanged by a flagged schema", () => {
  const s = z.object({ a: z.string() }, CI);
  for (const input of ["x", null, ["a"], 5]) {
    const issues = issuesOf(s.safeParse(input));
    expect(issues).toHaveLength(1);
    expect(issues[0].code).toBe("invalid_type");
    expect(issues[0].expected).toBe("object");
    expect(issues[0].path).toEqual([]);
  }
  expect(s.parse({ A: "ok" })).toEqual({ a: "ok" });
});

// ---------------------------------------------------------------------------
// R7
// ---------------------------------------------------------------------------

test("R7: extend + strict keep the flag (spec example)", () => {
  const derived = z.object({ a: z.string() }, CI).extend({ bB: z.number() }).strict();
  expect(JSON.stringify(derived.parse({ A: "x", BB: 1 }))).toBe('{"a":"x","bB":1}');
  expect(derived.def.caseInsensitiveKeys).toBe(true);
  expect(derived._zod.def.caseInsensitiveKeys).toBe(true);
});

test("R7: extend, safeExtend, pick, omit keep the flag", () => {
  const base = z.object({ a: z.string(), bB: z.number() }, CI);

  const ext = base.extend({ cC: z.boolean() });
  expect(ext.def.caseInsensitiveKeys).toBe(true);
  expect(ext.parse({ A: "x", BB: 1, CC: true })).toEqual({ a: "x", bB: 1, cC: true });

  const safeExt = base.safeExtend({ dD: z.string() });
  expect(safeExt.def.caseInsensitiveKeys).toBe(true);
  expect(safeExt.parse({ A: "x", bb: 2, DD: "d" })).toEqual({ a: "x", bB: 2, dD: "d" });

  const picked = base.pick({ bB: true });
  expect(picked.def.caseInsensitiveKeys).toBe(true);
  expect(picked.parse({ BB: 3, A: "ignored" })).toEqual({ bB: 3 });

  const omitted = base.omit({ a: true });
  expect(omitted.def.caseInsensitiveKeys).toBe(true);
  expect(omitted.parse({ Bb: 4 })).toEqual({ bB: 4 });
});

test("R7: partial, exactPartial, required keep the flag", () => {
  const base = z.object({ a: z.string(), bB: z.number().optional() }, CI);

  const partial = base.partial();
  expect(partial.def.caseInsensitiveKeys).toBe(true);
  expect(partial.parse({ BB: 1 })).toEqual({ bB: 1 });
  expect(partial.parse({})).toEqual({});

  const exact = base.exactPartial();
  expect(exact.def.caseInsensitiveKeys).toBe(true);
  expect(exact.parse({ A: "x" })).toEqual({ a: "x" });

  const req = base.required();
  expect(req.def.caseInsensitiveKeys).toBe(true);
  expect(req.parse({ A: "x", bb: 2 })).toEqual({ a: "x", bB: 2 });
  expect(req.safeParse({ A: "x" }).success).toBe(false);
});

test("R7: strict, strip, loose, passthrough, catchall keep the flag", () => {
  const base = z.object({ a: z.string() }, CI);
  const input = { A: "x", Extra: 1 };

  const strict = base.strict();
  expect(strict.def.caseInsensitiveKeys).toBe(true);
  expect(issuesOf(strict.safeParse(input))).toEqual([
    { code: "unrecognized_keys", keys: ["Extra"], path: [], message: 'Unrecognized key: "Extra"' },
  ]);
  expect(strict.parse({ A: "x" })).toEqual({ a: "x" });

  const strip = strict.strip();
  expect(strip.def.caseInsensitiveKeys).toBe(true);
  expect(strip.parse(input)).toEqual({ a: "x" });

  const loose = base.loose();
  expect(loose.def.caseInsensitiveKeys).toBe(true);
  expect(loose.parse(input)).toEqual({ a: "x", Extra: 1 });

  const passthrough = base.passthrough();
  expect(passthrough.def.caseInsensitiveKeys).toBe(true);
  expect(passthrough.parse(input)).toEqual({ a: "x", Extra: 1 });

  const catchall = base.catchall(z.number());
  expect(catchall.def.caseInsensitiveKeys).toBe(true);
  expect(catchall.parse(input)).toEqual({ a: "x", Extra: 1 });
});

test("R7: merge on a flagged receiver keeps the flag", () => {
  const merged = z.object({ a: z.string() }, CI).merge(z.object({ bB: z.number() }));
  expect(merged.def.caseInsensitiveKeys).toBe(true);
  expect(merged.parse({ A: "x", BB: 1 })).toEqual({ a: "x", bB: 1 });
});

test("R7: chained derivations keep the flag", () => {
  const derived = z
    .looseObject({ a: z.string(), b: z.number() }, CI)
    .omit({ b: true })
    .extend({ cC: z.string().optional() })
    .partial()
    .strict();
  expect(derived.def.caseInsensitiveKeys).toBe(true);
  expect(derived.parse({ A: "1", CC: "2" })).toEqual({ a: "1", cC: "2" });
});

// ---------------------------------------------------------------------------
// R8
// ---------------------------------------------------------------------------

test("R8: parseAsync and parse with jitless context (spec example)", async () => {
  const s = z.object({ n: z.number() }, CI);
  expect(JSON.stringify(await s.parseAsync({ N: 1 }))).toBe('{"n":1}');
  expect(JSON.stringify(s.parse({ N: 1 }, { jitless: true }))).toBe('{"n":1}');
});

test("R8: same results in parse, safeParse, parseAsync, safeParseAsync and jitless context", async () => {
  const s = z.object({ a: z.string() }, CI);
  const input = { A: "upper", a: "exact", Extra: 1 };
  const folded = { FOO: "1", Foo: "2" };
  const t = z.object({ foo: z.string() }, CI);

  // repeated sync parse (compiled path)
  expect(s.parse(input)).toEqual({ a: "exact" });
  expect(s.parse({ A: "upper" })).toEqual({ a: "upper" });
  expect(s.parse({ A: "upper" })).toEqual({ a: "upper" });
  expect(s.safeParse({ A: "upper" })).toEqual({ success: true, data: { a: "upper" } });
  expect(await s.parseAsync({ A: "upper" })).toEqual({ a: "upper" });
  expect(await s.safeParseAsync({ A: "upper" })).toEqual({ success: true, data: { a: "upper" } });
  expect(s.parse({ A: "upper" }, { jitless: true })).toEqual({ a: "upper" });
  expect(await s.parseAsync(input)).toEqual({ a: "exact" });
  expect(s.parse(input, { jitless: true })).toEqual({ a: "exact" });

  expect(t.parse(folded)).toEqual({ foo: "1" });
  expect(await t.parseAsync(folded)).toEqual({ foo: "1" });
  expect(t.parse(folded, { jitless: true })).toEqual({ foo: "1" });
});

test("R8: issues are identical across sync, async and jitless modes", async () => {
  const s = z.strictObject({ contentType: z.string() }, CI);
  const input = { CONTENTTYPE: 5, Extra: 1 };
  const expected = [
    {
      code: "invalid_type",
      expected: "string",
      path: ["contentType"],
      message: "Invalid input: expected string, received number",
    },
    { code: "unrecognized_keys", keys: ["Extra"], path: [], message: 'Unrecognized key: "Extra"' },
  ];
  expect(issuesOf(s.safeParse(input))).toEqual(expected);
  expect(issuesOf(s.safeParse(input))).toEqual(expected);
  expect(issuesOf(await s.safeParseAsync(input))).toEqual(expected);
  expect(issuesOf(s.safeParse(input, { jitless: true }))).toEqual(expected);
  await expect(s.parseAsync(input)).rejects.toThrow();
});

test("R8: z.config({ jitless: true }) gives the same results", async () => {
  await withGlobalJitless(async () => {
    const s = z.object({ n: z.number() }, CI);
    const a = z.object({ a: z.string() }, CI);
    const loose = z.looseObject({ a: z.string() }, CI);
    const strict = z.strictObject({ a: z.string() }, CI);
    const ct = z.object({ contentType: z.string() }, CI);

    expect(s.parse({ N: 1 })).toEqual({ n: 1 });
    expect(s.parse({ N: 1 })).toEqual({ n: 1 });
    expect(a.parse({ A: "upper", a: "exact" })).toEqual({ a: "exact" });
    expect(loose.parse({ A: "upper", a: "exact", Extra: 1 })).toEqual({
      a: "exact",
      A: "upper",
      Extra: 1,
    });
    expect(issuesOf(strict.safeParse({ A: "upper", a: "exact", Extra: 1 }))).toEqual([
      { code: "unrecognized_keys", keys: ["A", "Extra"], path: [], message: 'Unrecognized keys: "A", "Extra"' },
    ]);
    expect(issuesOf(ct.safeParse({ CONTENTTYPE: 5 }))[0].path).toEqual(["contentType"]);
    expect(await s.parseAsync({ N: 1 })).toEqual({ n: 1 });
  });
});

test("R8: async field schemas resolve under folded keys", async () => {
  const s = z.object({ token: z.string().refine(async (v) => v.length > 2) }, CI);
  expect(await s.parseAsync({ TOKEN: "abc" })).toEqual({ token: "abc" });
  const r = await s.safeParseAsync({ Token: "a" });
  expect(issuesOf(r)[0].path).toEqual(["token"]);
});

// ---------------------------------------------------------------------------
// Edge cases
// ---------------------------------------------------------------------------

test("R1, R4: empty input reports missing required keys, omits optional, applies defaults", () => {
  const s = z.object({ req: z.string(), opt: z.string().optional(), dflt: z.string().default("d") }, CI);
  const issues = issuesOf(s.safeParse({}));
  expect(issues).toHaveLength(1);
  expect(issues[0].path).toEqual(["req"]);
  expect(issues[0].message).toBe("Invalid input: expected string, received undefined");

  const t = z.object({ opt: z.string().optional(), dflt: z.string().default("d") }, CI);
  expect(t.parse({})).toEqual({ dflt: "d" });
  expect(Object.keys(t.parse({}))).toEqual(["dflt"]);
  expect(t.parse({ DFLT: "x", OPT: "o" })).toEqual({ opt: "o", dflt: "x" });
});

test("R1: present-but-undefined folded key counts as present", () => {
  const s = z.object({ contentType: z.string().optional() }, CI);
  const out = s.parse({ CONTENTTYPE: undefined });
  expect(out).toEqual({ contentType: undefined });
  expect(Object.keys(out)).toEqual(["contentType"]);
  expect("contentType" in out).toBe(true);

  const jl = s.parse({ CONTENTTYPE: undefined }, { jitless: true });
  expect(Object.keys(jl)).toEqual(["contentType"]);
});

test("R1: symbol keys match by identity only while string keys fold", () => {
  const sym = Symbol("Key");
  const s = z.object({ [sym]: z.string(), name: z.string() } as any, CI);
  const out: any = s.parse({ [sym]: "s", NAME: "n" });
  expect(out[sym]).toBe("s");
  expect(out.name).toBe("n");

  const r = s.safeParse({ [Symbol("Key")]: "s", NAME: "n" });
  const issues = issuesOf(r);
  expect(issues).toHaveLength(1);
  expect(issues[0].path).toEqual([sym]);
});

test("R1: case-insensitive matching enumerates input keys with for...in", () => {
  const s = z.object({ a: z.string().optional() }, CI);
  const hidden: any = {};
  Object.defineProperty(hidden, "A", { value: "x", enumerable: false });
  expect(s.parse(hidden)).toEqual({});

  const inherited = Object.create({ A: "from-proto" });
  expect(s.parse(inherited)).toEqual({ a: "from-proto" });
});

test("R3: undeclared __proto__ input key is never assigned onto the output prototype", () => {
  const input = JSON.parse('{"__proto__": {"polluted": true}, "A": "v"}');
  const loose = z.looseObject({ a: z.string() }, CI).parse(input) as any;
  expect(loose.a).toBe("v");
  expect(Object.getPrototypeOf(loose)).toBe(Object.prototype);
  expect(loose.polluted).toBeUndefined();

  const strict = z.strictObject({ a: z.string() }, CI).safeParse(input);
  expect(issuesOf(strict)).toEqual([
    { code: "unrecognized_keys", keys: ["__proto__"], path: [], message: 'Unrecognized key: "__proto__"' },
  ]);
});

test("R1: the flag is not inherited by nested object schemas", () => {
  const s = z.object({ inner: z.object({ x: z.number() }) }, CI);
  expect(s.parse({ INNER: { x: 1 } })).toEqual({ inner: { x: 1 } });
  expect(issuesOf(s.safeParse({ INNER: { X: 1 } }))).toEqual([
    {
      code: "invalid_type",
      expected: "number",
      path: ["inner", "x"],
      message: "Invalid input: expected number, received undefined",
    },
  ]);

  const both = z.object({ inner: z.object({ x: z.number() }, CI) }, CI);
  expect(both.parse({ INNER: { X: 1 } })).toEqual({ inner: { x: 1 } });
});

test("R1: values flow through field transforms under the shape spelling", () => {
  const s = z.object({ count: z.string().transform((v) => Number(v)) }, CI);
  expect(s.parse({ COUNT: "42" })).toEqual({ count: 42 });
});
