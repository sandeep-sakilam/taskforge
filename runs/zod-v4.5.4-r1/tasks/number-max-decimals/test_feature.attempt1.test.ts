import { expect, test } from "vitest";
import * as zRoot from "zod";
import * as z from "zod/v4";

const issue2 = {
  code: "too_big",
  origin: "decimals",
  maximum: 2,
  inclusive: true,
  path: [],
  message: "Too many decimal places: expected at most 2",
};

test("R1: accepts numbers with at most 2 decimal places and returns them unchanged", () => {
  const s = z.number().maxDecimals(2);
  for (const v of [12, 12.5, 12.34, -0.05, 0]) {
    expect(s.safeParse(v)).toEqual({ success: true, data: v });
  }
  expect(s.parse(12.34)).toBe(12.34);
  expect(s.safeParse(-0).success).toBe(true);
  expect(s.safeParse(-12.34)).toEqual({ success: true, data: -12.34 });
  expect(s.safeParse(1.1)).toEqual({ success: true, data: 1.1 });
});

test("R1: integers always pass, very large places accept any finite number, original schema unchanged", () => {
  const base = z.number();
  const s = base.maxDecimals(1);
  expect(base.safeParse(1.234).success).toBe(true);
  expect(s.safeParse(1.234).success).toBe(false);
  expect(z.number().maxDecimals(100).safeParse(0.1 + 0.2).success).toBe(true);
  expect(z.number().maxDecimals(100).safeParse(1.5e-300).success).toBe(true);
  expect(z.number().maxDecimals(0).safeParse(123456789).success).toBe(true);
  expect(z.number().maxDecimals(17).safeParse(0.1 + 0.2).success).toBe(true);
  expect(z.number().maxDecimals(16).safeParse(0.1 + 0.2).success).toBe(false);
});

test("R2: rejects 12.345 with an exact too_big/decimals issue", () => {
  const r = z.number().maxDecimals(2).safeParse(12.345);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([issue2]);
  expect(Object.keys(r.error!.issues[0]).sort()).toEqual(
    ["code", "origin", "maximum", "inclusive", "path", "message"].sort()
  );
});

test("R2: 0.1 + 0.2 and -12.345 give identical issues; parse throws ZodError", () => {
  const s = z.number().maxDecimals(2);
  const a = s.safeParse(0.1 + 0.2);
  expect(a.success).toBe(false);
  expect(a.error!.issues).toEqual([issue2]);
  const b = s.safeParse(-12.345);
  expect(b.success).toBe(false);
  expect(b.error!.issues).toEqual([issue2]);
  let caught: unknown;
  try {
    s.parse(12.345);
  } catch (e) {
    caught = e;
  }
  expect(caught).toBeInstanceOf(z.ZodError);
  expect((caught as z.ZodError).issues[0].message).toBe("Too many decimal places: expected at most 2");
});

test("R2: issue input only present with reportInput", () => {
  const s = z.number().maxDecimals(2);
  const r = s.safeParse(12.345, { reportInput: true });
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([{ ...issue2, input: 12.345 }]);
  const r2 = s.safeParse(12.345);
  expect("input" in r2.error!.issues[0]).toBe(false);
});

test("R3: exponent notation with places = 7", () => {
  const s = z.number().maxDecimals(7);
  expect(s.safeParse(1e-7)).toEqual({ success: true, data: 1e-7 });
  expect(s.safeParse(0.0000001)).toEqual({ success: true, data: 0.0000001 });
  expect(s.safeParse(1.23e-5).success).toBe(true);
  expect(s.safeParse(-1e-7).success).toBe(true);
  const r1 = s.safeParse(1.5e-7);
  expect(r1.success).toBe(false);
  expect(r1.error!.issues).toEqual([
    {
      code: "too_big",
      origin: "decimals",
      maximum: 7,
      inclusive: true,
      path: [],
      message: "Too many decimal places: expected at most 7",
    },
  ]);
  expect(s.safeParse(1e-8).success).toBe(false);
  expect(s.safeParse(-1.5e-7).success).toBe(false);
  expect(z.number().maxDecimals(6).safeParse(1.23e-5).success).toBe(false);
  expect(z.number().maxDecimals(8).safeParse(1.5e-7).success).toBe(true);
});

test("R3: places = 0 accepts integers and large exponents, rejects 0.5", () => {
  const s = z.number().maxDecimals(0);
  expect(s.safeParse(5)).toEqual({ success: true, data: 5 });
  expect(s.safeParse(-3)).toEqual({ success: true, data: -3 });
  expect(s.safeParse(1e21)).toEqual({ success: true, data: 1e21 });
  expect(s.safeParse(1.5e21)).toEqual({ success: true, data: 1.5e21 });
  expect(s.safeParse(0).success).toBe(true);
  expect(s.safeParse(-0).success).toBe(true);
  const r = s.safeParse(0.5);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([
    {
      code: "too_big",
      origin: "decimals",
      maximum: 0,
      inclusive: true,
      path: [],
      message: "Too many decimal places: expected at most 0",
    },
  ]);
});

test("R3: counting is by shortest round-trip form (1.005 has 3 places, -0.05 has 2)", () => {
  expect(z.number().maxDecimals(3).safeParse(1.005).success).toBe(true);
  expect(z.number().maxDecimals(2).safeParse(1.005).success).toBe(false);
  expect(z.number().maxDecimals(1).safeParse(-0.05).success).toBe(false);
  expect(z.number().maxDecimals(2).safeParse(-0.05).success).toBe(true);
  expect(z.number().maxDecimals(3).safeParse(-12.345).success).toBe(true);
});

test("R4: standalone factory produces the same issues as the method", () => {
  const a = z.number().check(z.maxDecimals(2)).safeParse(1.234);
  const b = z.number().maxDecimals(2).safeParse(1.234);
  expect(a.success).toBe(false);
  expect(a.error!.issues).toEqual(b.error!.issues);
  expect(a.error!.issues).toEqual([issue2]);
  expect(z.number().check(z.maxDecimals(2)).safeParse(1.23)).toEqual({ success: true, data: 1.23 });
});

test("R4: factory def has check and places; exported from zod root", () => {
  const c = z.maxDecimals(2);
  expect(c._zod.def.check).toBe("max_decimals");
  expect((c._zod.def as any).places).toBe(2);
  const c2 = zRoot.maxDecimals(3);
  expect(c2._zod.def.check).toBe("max_decimals");
  expect((c2._zod.def as any).places).toBe(3);
  const tiny = z.number().check(z.maxDecimals(7));
  expect(tiny.safeParse(1e-7).success).toBe(true);
  expect(tiny.safeParse(1.5e-7).success).toBe(false);
});

test("R5: custom error as string, {error} and {message}", () => {
  const expected = [
    {
      code: "too_big",
      origin: "decimals",
      maximum: 2,
      inclusive: true,
      path: [],
      message: "Use whole cents",
    },
  ];
  const a = z.number().maxDecimals(2, "Use whole cents").safeParse(1.234);
  const b = z.number().maxDecimals(2, { error: "Use whole cents" }).safeParse(1.234);
  const c = z.number().maxDecimals(2, { message: "Use whole cents" }).safeParse(1.234);
  expect(a.error!.issues).toEqual(expected);
  expect(b.error!.issues).toEqual(expected);
  expect(c.error!.issues).toEqual(expected);
  const d = z.number().check(z.maxDecimals(2, "Use whole cents")).safeParse(1.234);
  expect(d.error!.issues).toEqual(expected);
});

test("R5: error map function receives the issue", () => {
  const s = z.number().maxDecimals(2, {
    error: (iss: any) => `max ${iss.maximum} (${iss.origin})`,
  });
  const r = s.safeParse(1.234);
  expect(r.success).toBe(false);
  expect(r.error!.issues.length).toBe(1);
  expect(r.error!.issues[0].message).toBe("max 2 (decimals)");
});

test("R5: abort stops later checks", () => {
  const withAbort = z.number().maxDecimals(1, { abort: true }).max(10).safeParse(12.34);
  expect(withAbort.success).toBe(false);
  expect(withAbort.error!.issues.length).toBe(1);
  expect(withAbort.error!.issues[0]).toEqual({
    code: "too_big",
    origin: "decimals",
    maximum: 1,
    inclusive: true,
    path: [],
    message: "Too many decimal places: expected at most 1",
  });
  const noAbort = z.number().maxDecimals(1).max(10).safeParse(12.34);
  expect(noAbort.error!.issues.length).toBe(2);
});

test("R6: invalid places throw plain Error from the method", () => {
  const cases: [unknown, string][] = [
    [-1, "-1"],
    [1.5, "1.5"],
    [Number.NaN, "NaN"],
    [Number.POSITIVE_INFINITY, "Infinity"],
    [Number.NEGATIVE_INFINITY, "-Infinity"],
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

test("R6: invalid places throw from the standalone factory", () => {
  expect(() => z.maxDecimals(-1)).toThrow("maxDecimals() expects a non-negative integer, received -1");
  expect(() => z.maxDecimals(1.5)).toThrow("maxDecimals() expects a non-negative integer, received 1.5");
  expect(() => z.maxDecimals(Number.NaN)).toThrow("maxDecimals() expects a non-negative integer, received NaN");
  expect(() => z.maxDecimals(Number.POSITIVE_INFINITY)).toThrow(
    "maxDecimals() expects a non-negative integer, received Infinity"
  );
  let caught: unknown;
  try {
    z.maxDecimals(-1);
  } catch (e) {
    caught = e;
  }
  expect((caught as Error).message).toBe("maxDecimals() expects a non-negative integer, received -1");
});

test("R6: non-number places throw; valid places (0, 100) do not", () => {
  expect(() => z.number().maxDecimals("2" as any)).toThrow(
    "maxDecimals() expects a non-negative integer, received 2"
  );
  expect(() => z.maxDecimals(undefined as any)).toThrow(
    "maxDecimals() expects a non-negative integer, received undefined"
  );
  expect(() => z.number().maxDecimals(0)).not.toThrow();
  expect(() => z.number().maxDecimals(100)).not.toThrow();
  expect(() => z.maxDecimals(0)).not.toThrow();
});

test("R7: composes with max in declaration order with nested path", () => {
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
    {
      code: "too_big",
      origin: "decimals",
      maximum: 1,
      inclusive: true,
      path: ["price"],
      message: "Too many decimal places: expected at most 1",
    },
  ]);
});

test("R7: reversed order and custom message in nested object", () => {
  const r = z.object({ price: z.number().maxDecimals(1).max(10) }).safeParse({ price: 12.34 });
  expect(r.error!.issues.map((i: any) => i.origin)).toEqual(["decimals", "number"]);
  const order = z.object({ total: z.number().maxDecimals(2, "Use whole cents") });
  const r2 = order.safeParse({ total: 9.999 });
  expect(r2.error!.issues.length).toBe(1);
  expect(r2.error!.issues[0].path).toEqual(["total"]);
  expect(r2.error!.issues[0].message).toBe("Use whole cents");
});

test("R7: chaining twice keeps both checks", () => {
  const s = z.number().maxDecimals(3).maxDecimals(1);
  expect(s.safeParse(1.2)).toEqual({ success: true, data: 1.2 });
  const a = s.safeParse(1.25);
  expect(a.error!.issues.length).toBe(1);
  expect((a.error!.issues[0] as any).maximum).toBe(1);
  const b = s.safeParse(1.2345);
  expect(b.error!.issues.map((i: any) => [i.origin, i.maximum])).toEqual([
    ["decimals", 3],
    ["decimals", 1],
  ]);
  expect(b.error!.issues.map((i) => i.message)).toEqual([
    "Too many decimal places: expected at most 3",
    "Too many decimal places: expected at most 1",
  ]);
});

test("R8: Infinity yields only the invalid_type issue", () => {
  const s = z.number().maxDecimals(2);
  const r = s.safeParse(Number.POSITIVE_INFINITY);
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
  expect(s.safeParse(12.345).success).toBe(false);
});

test("R8: strings and NaN produce only an invalid_type issue", () => {
  const s = z.number().maxDecimals(2);
  const r = s.safeParse("1.234");
  expect(r.success).toBe(false);
  expect(r.error!.issues.length).toBe(1);
  expect(r.error!.issues[0].code).toBe("invalid_type");
  const n = s.safeParse(Number.NaN);
  expect(n.error!.issues.length).toBe(1);
  expect(n.error!.issues[0].code).toBe("invalid_type");
  expect(s.safeParse(1.234).error!.issues[0].code).toBe("too_big");
});

test("R8: z.any().check(z.maxDecimals(2)) ignores non-finite-number values", () => {
  const s = z.any().check(z.maxDecimals(2));
  expect(s.safeParse("1.234")).toEqual({ success: true, data: "1.234" });
  expect(s.safeParse(10n)).toEqual({ success: true, data: 10n });
  const nan = s.safeParse(Number.NaN);
  expect(nan.success).toBe(true);
  expect(Number.isNaN(nan.data)).toBe(true);
  expect(s.safeParse(Number.POSITIVE_INFINITY)).toEqual({ success: true, data: Number.POSITIVE_INFINITY });
  expect(s.safeParse(1.234).success).toBe(false);
});

test("R1, R3: works on ZodNumber subclasses z.int() and z.float64()", () => {
  const i = z.int().maxDecimals(0);
  expect(i).toBeInstanceOf(z.ZodNumberFormat);
  expect(i.safeParse(5)).toEqual({ success: true, data: 5 });
  const f = z.float64().maxDecimals(2);
  expect(f).toBeInstanceOf(z.ZodNumberFormat);
  expect(f.safeParse(1.23)).toEqual({ success: true, data: 1.23 });
  const r = f.safeParse(1.234);
  expect(r.success).toBe(false);
  expect(r.error!.issues).toEqual([issue2]);
  expect(z.number().maxDecimals(2)).toBeInstanceOf(z.ZodNumber);
});

test("R2: introspection and JSON Schema unchanged; other too_big messages unchanged", () => {
  const s = z.number().min(1).max(100).maxDecimals(2);
  const plain = z.number().min(1).max(100);
  expect(s.minValue).toBe(plain.minValue);
  expect(s.maxValue).toBe(plain.maxValue);
  expect(s.isInt).toBe(false);
  expect(s.isFinite).toBe(true);
  expect(s.format).toBe(null);
  expect(z.toJSONSchema(z.number().maxDecimals(2))).toEqual(z.toJSONSchema(z.number()));
  expect(z.string().max(3).safeParse("abcd").error!.issues[0].message).toBe(
    "Too big: expected string to have <=3 characters"
  );
  expect(s.safeParse(1.234).error!.issues).toEqual([issue2]);
});

test("R2, R5: with a non-English locale the issue fields are unchanged", () => {
  z.config(z.locales.fr());
  try {
    const r = z.number().maxDecimals(2).safeParse(12.345);
    expect(r.success).toBe(false);
    expect(r.error!.issues.length).toBe(1);
    const iss = r.error!.issues[0] as any;
    expect(iss.code).toBe("too_big");
    expect(iss.origin).toBe("decimals");
    expect(iss.maximum).toBe(2);
    expect(iss.inclusive).toBe(true);
    expect(typeof iss.message).toBe("string");
  } finally {
    z.config(z.locales.en());
  }
  expect(z.number().maxDecimals(2).safeParse(12.345).error!.issues[0].message).toBe(
    "Too many decimal places: expected at most 2"
  );
});
