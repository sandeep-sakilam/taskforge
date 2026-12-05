import { expect, test } from "vitest";

import * as z from "zod/v4";

const decimalsIssue = (maximum: number, path: (string | number)[] = [], message?: string) => ({
  code: "too_big",
  origin: "decimals",
  maximum,
  inclusive: true,
  path,
  message: message ?? `Too many decimal places: expected at most ${maximum}`,
});

test("R1: accepts numbers with at most 2 decimal places and returns them unchanged", () => {
  const s = z.number().maxDecimals(2);
  for (const v of [12, 12.5, 12.34, -0.05, 0]) {
    const r = s.safeParse(v);
    expect(r).toEqual({ success: true, data: v });
  }
  expect(s.parse(12.34)).toBe(12.34);
  expect(s.parse(12.5)).toBe(12.5);
});

test("R1: integers and -0 pass for any valid places, including 0", () => {
  for (const places of [0, 1, 2, 5, 17, 100]) {
    const s = z.number().maxDecimals(places);
    expect(s.safeParse(0).success).toBe(true);
    expect(s.safeParse(-0).success).toBe(true);
    expect(s.safeParse(42).success).toBe(true);
    expect(s.safeParse(-1000).success).toBe(true);
    expect(s.safeParse(Number.MAX_SAFE_INTEGER).success).toBe(true);
  }
  expect(Object.is(z.number().maxDecimals(0).parse(-0), -0)).toBe(true);
});

test("R1: example output for monetary amounts", () => {
  const price = z.number().maxDecimals(2);
  expect(price.safeParse(12.5).success).toBe(true);
  expect(price.safeParse(12.34).success).toBe(true);
  expect(price.safeParse(12.345).success).toBe(false);
  expect(price.safeParse(0.1 + 0.2).success).toBe(false);
});

test("R2: too many places yields a single too_big decimals issue with exact shape", () => {
  const r = z.number().maxDecimals(2).safeParse(12.345);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([decimalsIssue(2)]);
  expect(Object.keys(r.error!.issues[0]).sort()).toEqual(
    ["code", "inclusive", "maximum", "message", "origin", "path"].sort()
  );
});

test("R2: 0.1 + 0.2 and negative values give identical issues", () => {
  const s = z.number().maxDecimals(2);
  const a = s.safeParse(12.345);
  const b = s.safeParse(0.1 + 0.2);
  const c = s.safeParse(-12.345);
  expect(b.success).toBe(false);
  expect(c.success).toBe(false);
  expect(b.error!.issues).toEqual([decimalsIssue(2)]);
  expect(c.error!.issues).toEqual([decimalsIssue(2)]);
  expect(b.error!.issues).toEqual(a.error!.issues);
  expect(c.error!.issues).toEqual(a.error!.issues);
});

test("R2: parse throws a ZodError with the default English message", () => {
  let caught: unknown;
  try {
    z.number().maxDecimals(2).parse(12.345);
  } catch (e) {
    caught = e;
  }
  expect(caught).toBeInstanceOf(z.ZodError);
  expect((caught as z.ZodError).issues[0].message).toBe("Too many decimal places: expected at most 2");
  expect((caught as z.ZodError).issues).toHaveLength(1);
});

test("R2: issue input only present with reportInput", () => {
  const s = z.number().maxDecimals(2);
  const withInput = s.safeParse(12.345, { reportInput: true });
  expect(withInput.error!.issues).toEqual([{ ...decimalsIssue(2), input: 12.345 }]);
  const without = s.safeParse(12.345);
  expect("input" in without.error!.issues[0]).toBe(false);
});

test("R3: exponent notation with maxDecimals(7)", () => {
  const s = z.number().maxDecimals(7);
  expect(s.safeParse(1e-7)).toEqual({ success: true, data: 1e-7 });
  expect(s.safeParse(0.0000001)).toEqual({ success: true, data: 0.0000001 });
  expect(s.safeParse(1.23e-5).success).toBe(true);
  const r1 = s.safeParse(1.5e-7);
  expect(r1.success).toBe(false);
  expect(r1.error!.issues).toEqual([decimalsIssue(7)]);
  const r2 = s.safeParse(1e-8);
  expect(r2.success).toBe(false);
  expect(r2.error!.issues).toEqual([decimalsIssue(7)]);
  const r3 = s.safeParse(-1.5e-7);
  expect(r3.error!.issues).toEqual([decimalsIssue(7)]);
});

test("R3: maxDecimals(0) accepts integers incl. 1e21 and rejects 0.5", () => {
  const s = z.number().maxDecimals(0);
  expect(s.safeParse(5)).toEqual({ success: true, data: 5 });
  expect(s.safeParse(-3)).toEqual({ success: true, data: -3 });
  expect(s.safeParse(1e21)).toEqual({ success: true, data: 1e21 });
  expect(s.safeParse(1.5e21)).toEqual({ success: true, data: 1.5e21 });
  const r = s.safeParse(0.5);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([decimalsIssue(0)]);
  expect(r.error!.issues[0].message).toBe("Too many decimal places: expected at most 0");
  expect((r.error!.issues[0] as any).maximum).toBe(0);
});

test("R3: exact boundaries on counted places", () => {
  // 1.005 has 3 places
  expect(z.number().maxDecimals(3).safeParse(1.005).success).toBe(true);
  expect(z.number().maxDecimals(2).safeParse(1.005).success).toBe(false);
  // 1.23e-5 has 7 places
  expect(z.number().maxDecimals(7).safeParse(1.23e-5).success).toBe(true);
  expect(z.number().maxDecimals(6).safeParse(1.23e-5).success).toBe(false);
  // 0.1 + 0.2 has 17 places
  expect(z.number().maxDecimals(17).safeParse(0.1 + 0.2).success).toBe(true);
  const r = z.number().maxDecimals(16).safeParse(0.1 + 0.2);
  expect(r.error!.issues).toEqual([decimalsIssue(16)]);
  // -0.05 has 2 places
  expect(z.number().maxDecimals(2).safeParse(-0.05).success).toBe(true);
  expect(z.number().maxDecimals(1).safeParse(-0.05).error!.issues).toEqual([decimalsIssue(1)]);
  // 12.345 / -12.345 have 3 places
  expect(z.number().maxDecimals(3).safeParse(-12.345).success).toBe(true);
});

test("R3: large places values are valid", () => {
  const s = z.number().maxDecimals(100);
  expect(s.safeParse(0.1 + 0.2).success).toBe(true);
  expect(s.safeParse(1.5e-50).success).toBe(true);
  expect(s.safeParse(1e-100).success).toBe(true);
  expect(s.safeParse(123.456789).success).toBe(true);
  const r = s.safeParse(1e-101);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([decimalsIssue(100)]);
});

test("R4: standalone factory produces the same issues as the method", () => {
  const a = z.number().check(z.maxDecimals(2)).safeParse(1.234);
  const b = z.number().maxDecimals(2).safeParse(1.234);
  expect(a.success).toBe(false);
  expect(a.error!.issues).toEqual(b.error!.issues);
  expect(a.error!.issues).toEqual([decimalsIssue(2)]);
  expect(z.number().check(z.maxDecimals(2)).safeParse(1.23)).toEqual({ success: true, data: 1.23 });
});

test("R4: factory def has check and places", () => {
  const c = z.maxDecimals(2);
  expect(c._zod.def.check).toBe("max_decimals");
  expect((c._zod.def as any).places).toBe(2);
  const c0 = z.maxDecimals(0);
  expect(c0._zod.def.check).toBe("max_decimals");
  expect((c0._zod.def as any).places).toBe(0);
});

test("R4: example with standalone factory and exponent notation", () => {
  const tiny = z.number().check(z.maxDecimals(7));
  expect(tiny.safeParse(1e-7).success).toBe(true);
  expect(tiny.safeParse(1.5e-7).success).toBe(false);
  expect(z.number().check(z.maxDecimals(0)).safeParse(0.5).error!.issues).toEqual([decimalsIssue(0)]);
});

test("R5: string, error and message params set a custom message", () => {
  const variants = [
    z.number().maxDecimals(2, "Use whole cents"),
    z.number().maxDecimals(2, { error: "Use whole cents" }),
    z.number().maxDecimals(2, { message: "Use whole cents" }),
    z.number().check(z.maxDecimals(2, "Use whole cents")),
    z.number().check(z.maxDecimals(2, { error: "Use whole cents" })),
  ];
  for (const s of variants) {
    const r = s.safeParse(1.234);
    expect(r.success).toBe(false);
    expect(r.error!.issues).toEqual([decimalsIssue(2, [], "Use whole cents")]);
  }
});

test("R5: error map function receives the decimals issue", () => {
  const seen: any[] = [];
  const s = z.number().maxDecimals(2, {
    error: (iss: any) => {
      seen.push({ code: iss.code, origin: iss.origin, maximum: iss.maximum, inclusive: iss.inclusive });
      return `max ${iss.maximum}`;
    },
  });
  const r = s.safeParse(1.234);
  expect(r.error!.issues).toEqual([decimalsIssue(2, [], "max 2")]);
  expect(seen).toEqual([{ code: "too_big", origin: "decimals", maximum: 2, inclusive: true }]);
});

test("R5: check-level message outranks parse-context error, which outranks locale", () => {
  const ctxError = () => "from ctx";
  const r1 = z.number().maxDecimals(2).safeParse(1.234, { error: ctxError });
  expect(r1.error!.issues).toEqual([decimalsIssue(2, [], "from ctx")]);
  const r2 = z.number().maxDecimals(2, "from check").safeParse(1.234, { error: ctxError });
  expect(r2.error!.issues).toEqual([decimalsIssue(2, [], "from check")]);
});

test("R5: abort stops further checks, without abort both issues are reported", () => {
  const aborted = z.number().maxDecimals(1, { abort: true }).max(10).safeParse(12.34);
  expect(aborted.success).toBe(false);
  expect(aborted.error!.issues).toEqual([decimalsIssue(1)]);

  const notAborted = z.number().maxDecimals(1).max(10).safeParse(12.34);
  expect(notAborted.error!.issues).toHaveLength(2);
  expect(notAborted.error!.issues[0]).toEqual(decimalsIssue(1));
  expect(notAborted.error!.issues[1]).toEqual({
    code: "too_big",
    origin: "number",
    maximum: 10,
    inclusive: true,
    path: [],
    message: "Too big: expected number to be <=10",
  });
});

test("R6: method throws plain Error for invalid places", () => {
  const cases: [unknown, string][] = [
    [-1, "-1"],
    [1.5, "1.5"],
    [Number.NaN, "NaN"],
    [Number.POSITIVE_INFINITY, "Infinity"],
    [Number.NEGATIVE_INFINITY, "-Infinity"],
    [-0.5, "-0.5"],
  ];
  for (const [places, str] of cases) {
    let caught: unknown;
    try {
      z.number().maxDecimals(places as number);
    } catch (e) {
      caught = e;
    }
    expect(caught).toBeInstanceOf(Error);
    expect(caught).not.toBeInstanceOf(z.ZodError);
    expect((caught as Error).message).toBe(`maxDecimals() expects a non-negative integer, received ${str}`);
  }
});

test("R6: standalone factory throws plain Error for invalid places", () => {
  expect(() => z.maxDecimals(-1)).toThrow(new Error("maxDecimals() expects a non-negative integer, received -1"));
  expect(() => z.maxDecimals(1.5)).toThrow(new Error("maxDecimals() expects a non-negative integer, received 1.5"));
  expect(() => z.maxDecimals(Number.NaN)).toThrow(
    new Error("maxDecimals() expects a non-negative integer, received NaN")
  );
  expect(() => z.maxDecimals(Number.POSITIVE_INFINITY)).toThrow(
    new Error("maxDecimals() expects a non-negative integer, received Infinity")
  );
  let caught: unknown;
  try {
    z.maxDecimals(-1);
  } catch (e) {
    caught = e;
  }
  expect(caught).toBeInstanceOf(Error);
  expect((caught as Error).message).toBe("maxDecimals() expects a non-negative integer, received -1");
});

test("R6: non-number places throw with String(places) in the message", () => {
  expect(() => z.number().maxDecimals("2" as any)).toThrow(
    new Error("maxDecimals() expects a non-negative integer, received 2")
  );
  expect(() => z.maxDecimals(undefined as any)).toThrow(
    new Error("maxDecimals() expects a non-negative integer, received undefined")
  );
  // valid places do not throw
  expect(() => z.number().maxDecimals(0)).not.toThrow();
  expect(() => z.maxDecimals(100)).not.toThrow();
});

test("R7: composes with other checks in order and reports nested path", () => {
  const r = z.object({ price: z.number().max(10).maxDecimals(1) }).safeParse({ price: 12.34 });
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([
    {
      code: "too_big",
      origin: "number",
      maximum: 10,
      inclusive: true,
      path: ["price"],
      message: "Too big: expected number to be <=10",
    },
    decimalsIssue(1, ["price"]),
  ]);
});

test("R7: custom message with nested path (example)", () => {
  const order = z.object({ total: z.number().maxDecimals(2, "Use whole cents") });
  const r = order.safeParse({ total: 9.999 });
  expect(r.error!.issues).toEqual([decimalsIssue(2, ["total"], "Use whole cents")]);
  expect(order.parse({ total: 9.99 })).toEqual({ total: 9.99 });
});

test("R7: chaining twice keeps both checks in declaration order", () => {
  const s = z.number().maxDecimals(3).maxDecimals(1);
  expect(s.safeParse(1.2).success).toBe(true);
  expect(s.safeParse(1.25).error!.issues).toEqual([decimalsIssue(1)]);
  expect(s.safeParse(1.2345).error!.issues).toEqual([decimalsIssue(3), decimalsIssue(1)]);
  const arr = z.array(z.number().maxDecimals(1)).safeParse([1.1, 2.22]);
  expect(arr.error!.issues).toEqual([decimalsIssue(1, [1])]);
});

test("R7: method returns a new schema of the same class and leaves the original unchanged", () => {
  const base = z.number();
  const s = base.maxDecimals(2);
  expect(s).not.toBe(base);
  expect(s).toBeInstanceOf(z.ZodNumber);
  expect(base.safeParse(1.234)).toEqual({ success: true, data: 1.234 });
  expect(s.safeParse(1.234).success).toBe(false);

  const i = z.int().maxDecimals(0);
  expect(i).toBeInstanceOf(z.ZodNumberFormat);
  expect(i.safeParse(5)).toEqual({ success: true, data: 5 });
  expect(i.safeParse(5.5).success).toBe(false);

  const f = z.float64().maxDecimals(2);
  expect(f).toBeInstanceOf(z.ZodNumberFormat);
  expect(f.safeParse(1.23)).toEqual({ success: true, data: 1.23 });
  expect(f.safeParse(1.234).error!.issues).toEqual([decimalsIssue(2)]);
});

test("R8: Infinity gives only the existing invalid_type issue", () => {
  const r = z.number().maxDecimals(2).safeParse(Number.POSITIVE_INFINITY);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([
    {
      expected: "number",
      code: "invalid_type",
      received: "Infinity",
      path: [],
      message: "Invalid input: expected number, received Infinity",
    },
  ]);
  expect(r.error!.issues).toEqual(z.number().safeParse(Number.POSITIVE_INFINITY).error!.issues);
});

test("R8: wrong base type gives exactly one invalid_type issue", () => {
  const s = z.number().maxDecimals(2);
  const r1 = s.safeParse("1.234");
  expect(r1.error!.issues).toHaveLength(1);
  expect(r1.error!.issues[0].code).toBe("invalid_type");
  const r2 = s.safeParse(Number.NaN);
  expect(r2.error!.issues).toHaveLength(1);
  expect(r2.error!.issues[0].code).toBe("invalid_type");
  const r3 = s.safeParse(Number.NEGATIVE_INFINITY);
  expect(r3.error!.issues).toHaveLength(1);
  expect(r3.error!.issues[0].code).toBe("invalid_type");
});

test("R8: check on z.any() ignores non-finite and non-number values", () => {
  const s = z.any().check(z.maxDecimals(2));
  expect(s.safeParse("1.234")).toEqual({ success: true, data: "1.234" });
  expect(s.safeParse(10n)).toEqual({ success: true, data: 10n });
  const nan = s.safeParse(Number.NaN);
  expect(nan.success).toBe(true);
  expect(Number.isNaN(nan.data)).toBe(true);
  expect(s.safeParse(Number.POSITIVE_INFINITY)).toEqual({ success: true, data: Number.POSITIVE_INFINITY });
  expect(s.safeParse(Number.NEGATIVE_INFINITY)).toEqual({ success: true, data: Number.NEGATIVE_INFINITY });
  // finite numbers are still checked
  expect(s.safeParse(1.234).error!.issues).toEqual([decimalsIssue(2)]);
});

test("R2, R5: non-English locale keeps code, origin, maximum and inclusive", () => {
  const r = z.number().maxDecimals(2).safeParse(12.345, { error: z.locales.fr().localeError });
  expect(r.success).toBe(false);
  expect(r.error!.issues).toHaveLength(1);
  const issue = r.error!.issues[0] as any;
  expect(issue.code).toBe("too_big");
  expect(issue.origin).toBe("decimals");
  expect(issue.maximum).toBe(2);
  expect(issue.inclusive).toBe(true);
  expect(typeof issue.message).toBe("string");
});

test("R1, R2: existing number checks and messages are unchanged alongside maxDecimals", () => {
  const s = z.number().maxDecimals(2).multipleOf(0.5);
  expect(s.safeParse(1.5).success).toBe(true);
  const r = s.safeParse(1.25);
  expect(r.error!.issues).toEqual([
    {
      code: "not_multiple_of",
      origin: "number",
      divisor: 0.5,
      path: [],
      message: "Invalid number: must be a multiple of 0.5",
    },
  ]);
  expect(z.string().max(3).safeParse("abcd").error!.issues[0].message).toBe(
    "Too big: expected string to have <=3 characters"
  );
  expect(z.number().max(10).maxDecimals(2).safeParse(11).error!.issues[0].message).toBe(
    "Too big: expected number to be <=10"
  );
});

test("R1: introspection and JSON Schema output unchanged by maxDecimals", () => {
  const plain = z.number().min(1).max(100);
  const withDec = z.number().min(1).max(100).maxDecimals(2);
  expect(withDec.minValue).toBe(plain.minValue);
  expect(withDec.maxValue).toBe(plain.maxValue);
  expect(withDec.isInt).toBe(plain.isInt);
  expect(withDec.isFinite).toBe(plain.isFinite);
  expect(withDec.format).toBe(plain.format);
  expect(z.toJSONSchema(z.number().maxDecimals(2))).toEqual(z.toJSONSchema(z.number()));
  expect(z.toJSONSchema(withDec)).toEqual(z.toJSONSchema(plain));
  expect(withDec.safeParse(1.234).success).toBe(false);
});
