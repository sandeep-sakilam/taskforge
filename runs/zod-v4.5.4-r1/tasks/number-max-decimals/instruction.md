# z.number().maxDecimals(n) check for decimal-place precision

Adds a number check that limits how many decimal places a number may have. It is available as the chainable method `ZodNumber.maxDecimals(places, params?)` and as the standalone check factory `z.maxDecimals(places, params?)` for use with `.check()`. Decimal places are counted from the number's shortest round-trip decimal form (the same as `String(value)`), and exponent notation is handled: `1e-7` has 7 places, `1.5e-7` has 8 and `1e21` has 0. A number with too many places produces a `too_big` issue with `origin: "decimals"`, `maximum: places`, `inclusive: true` and the English default message `Too many decimal places: expected at most <places>`.

## Motivation

For money and measurements, the usual rule is "at most N decimal places". `multipleOf(0.01)` is an indirect way to say this, depends on float-remainder tolerance and gives a message about multiples instead of precision. A dedicated check counts digits in the number's canonical decimal form, so `0.1 + 0.2` (`0.30000000000000004`, 17 places) is always rejected for N = 2, and `12.34` is always accepted. The check works like the existing `multipleOf` check (a standalone `$ZodCheck`, a core factory, a classic re-export and a `ZodNumber` method) and reuses the existing `too_big` issue code, so the issue union does not grow.

## Required behaviour

1. **R1.** For `const s = z.number().maxDecimals(2)`, each of `s.safeParse(12)`, `s.safeParse(12.5)`, `s.safeParse(12.34)`, `s.safeParse(-0.05)` and `s.safeParse(0)` returns `{ success: true, data: <the same number> }`, so `s.parse(12.34)` returns `12.34`.
2. **R2.** `z.number().maxDecimals(2).safeParse(12.345)` returns `success: false`, and `error.issues` deep-equals `[{ code: "too_big", origin: "decimals", maximum: 2, inclusive: true, path: [], message: "Too many decimal places: expected at most 2" }]` with no other keys. `safeParse(0.1 + 0.2)` (17 places) and `safeParse(-12.345)` give an identical issues array, and `z.number().maxDecimals(2).parse(12.345)` throws a ZodError whose `issues[0].message` is `"Too many decimal places: expected at most 2"`.
3. **R3.** Decimal places are counted from the shortest round-trip decimal form of the absolute value (`String(Math.abs(value))`). For exponent form `<mantissa>e<exp>`, the count is max(0, digits after the mantissa's "." minus exp). So `z.number().maxDecimals(7)` accepts `1e-7` and `0.0000001` and rejects `1.5e-7` (8 places) and `1e-8` (8 places), and `z.number().maxDecimals(0)` accepts `5`, `-3` and `1e21` but rejects `0.5` with message `"Too many decimal places: expected at most 0"` and `maximum: 0`.
4. **R4.** The standalone factory behaves the same as the method: `z.number().check(z.maxDecimals(2)).safeParse(1.234)` produces the same issues array as `z.number().maxDecimals(2).safeParse(1.234)`, and `z.maxDecimals(2)._zod.def` has `check === "max_decimals"` and `places === 2`.
5. **R5.** Custom errors and abort follow the existing check conventions. `z.number().maxDecimals(2, "Use whole cents").safeParse(1.234)`, `z.number().maxDecimals(2, { error: "Use whole cents" }).safeParse(1.234)` and `z.number().maxDecimals(2, { message: "Use whole cents" }).safeParse(1.234)` each give a single issue whose message is `"Use whole cents"`, with code/origin/maximum/inclusive the same as in R2. `z.number().maxDecimals(1, { abort: true }).max(10).safeParse(12.34)` gives exactly one issue (the decimals issue), but without `abort` it gives two issues.
6. **R6.** If `places` is not a non-negative integer (i.e. `Number.isInteger(places) && places >= 0` is false), both `z.number().maxDecimals(places)` and `z.maxDecimals(places)` immediately throw a plain `Error` with message `maxDecimals() expects a non-negative integer, received ${String(places)}`. For example, `-1` gives `"maxDecimals() expects a non-negative integer, received -1"`, `1.5` gives `"... received 1.5"`, `NaN` gives `"... received NaN"` and `Infinity` gives `"... received Infinity"`.
7. **R7.** The check composes with other checks in declaration order and reports the nested path. `z.object({ price: z.number().max(10).maxDecimals(1) }).safeParse({ price: 12.34 })` gives exactly two issues in this order: `{ code: "too_big", origin: "number", maximum: 10, inclusive: true, path: ["price"], message: "Too big: expected number to be <=10" }` and then `{ code: "too_big", origin: "decimals", maximum: 1, inclusive: true, path: ["price"], message: "Too many decimal places: expected at most 1" }`.
8. **R8.** Values that are not finite numbers never produce a decimals issue. `z.number().maxDecimals(2).safeParse(Infinity)` gives exactly one issue: `{ expected: "number", code: "invalid_type", received: "Infinity", path: [], message: "Invalid input: expected number, received Infinity" }` (same as `z.number()` today). `z.number().maxDecimals(2).safeParse("1.234")` gives exactly one `invalid_type` issue. `z.any().check(z.maxDecimals(2))` accepts `"1.234"`, `10n`, `NaN` and `Infinity` unchanged.

## Public API

- `maxDecimals(places: number, params?: string | core.$ZodCheckMaxDecimalsParams): this`: Chainable method on every ZodNumber, including subclasses such as z.int() and z.float64(). Equivalent to `this.check(z.maxDecimals(places, params))`. Returns a new schema of the same class, and the original schema is left unchanged. Throws an Error immediately if `places` is not a non-negative integer (see R6). Importable from `zod/v4`.
- `function maxDecimals(places: number, params?: string | core.$ZodCheckMaxDecimalsParams): core.$ZodCheckMaxDecimals`: Standalone check factory, available as `z.maxDecimals` from "zod/v4" and "zod". The returned check's def is `{ check: "max_decimals", places, ...normalizedParams }`. A string `params` becomes the custom error message. An object `params` accepts `error` (string or error-map function), `message` (deprecated, string) and `abort` (boolean). Importable from `zod/v4`.
- `interface $ZodCheckMaxDecimals extends $ZodCheck<number> { _zod: $ZodCheckMaxDecimalsInternals }  // def: { check: "max_decimals"; places: number } & $ZodCheckDef; issc: $ZodIssueTooBig<number>`: Core check constructor and type, built with core.$constructor("$ZodCheckMaxDecimals", ...). It does not write anything to the schema's bag. Importable from `zod/v4/core`.
- `type $ZodCheckMaxDecimalsParams = CheckParams<$ZodCheckMaxDecimals, "places" | "when">`: Parameter type for the method and factory, built the same way as $ZodCheckMultipleOfParams: `{ error?: string | $ZodErrorMap; message?: string; abort?: boolean }`. Importable from `zod/v4/core`.

## Examples

Accepting and rejecting monetary amounts

```ts
import * as z from "zod/v4";

const price = z.number().maxDecimals(2);
console.log(price.safeParse(12.5).success);
console.log(price.safeParse(12.34).success);
console.log(price.safeParse(12.345).success);
console.log(price.safeParse(0.1 + 0.2).success);
```

Expected output:

```text
true
true
false
false
```

Shape of the issue and default English message

```ts
import * as z from "zod/v4";

const r = z.number().maxDecimals(2).safeParse(12.345);
const issue = r.error!.issues[0] as any;
console.log(issue.code, issue.origin, issue.maximum, issue.inclusive, JSON.stringify(issue.path));
console.log(issue.message);
```

Expected output:

```text
too_big decimals 2 true []
Too many decimal places: expected at most 2
```

Exponent notation and the standalone check factory

```ts
import * as z from "zod/v4";

const tiny = z.number().check(z.maxDecimals(7));
console.log(tiny.safeParse(1e-7).success);
console.log(tiny.safeParse(1.5e-7).success);
console.log(z.number().maxDecimals(0).safeParse(1e21).success);
console.log(z.number().maxDecimals(0).safeParse(0.5).error!.issues[0].message);
```

Expected output:

```text
true
false
true
Too many decimal places: expected at most 0
```

Custom message, nested path and invalid argument

```ts
import * as z from "zod/v4";

const order = z.object({ total: z.number().maxDecimals(2, "Use whole cents") });
const r = order.safeParse({ total: 9.999 });
console.log(JSON.stringify(r.error!.issues[0].path), r.error!.issues[0].message);

try {
  z.number().maxDecimals(-1);
} catch (e) {
  console.log((e as Error).message);
}
```

Expected output:

```text
["total"] Use whole cents
maxDecimals() expects a non-negative integer, received -1
```

## Edge cases

- Integers always pass for any valid `places`, including `places = 0`. `0` and `-0` have 0 decimal places.
- Negative numbers are counted by their absolute value: `-0.05` has 2 places and `-12.345` has 3.
- Floating-point artefacts count as real digits: `0.1 + 0.2` is `0.30000000000000004` and has 17 places, so it fails for any `places < 17`. `1.005` has 3 places (its shortest round-trip form is "1.005").
- Exponent notation: `1e-7` has 7 places, `1.5e-7` has 8, `1.23e-5` has 7, and `1e21` / `1.5e21` ("1.5e+21") have 0.
- Very large `places` values (e.g. 100) are valid, and every finite number passes them.
- `places` that is negative, fractional, NaN, ±Infinity or not a number throws at schema-construction time with the R6 message. Nothing is deferred to parse time.
- Chaining twice (`.maxDecimals(3).maxDecimals(1)`) keeps both checks. `1.25` then gives one issue (maximum 1), and `1.2345` gives two issues (maximum 3, then maximum 1).
- The issue's `input` is only present when the parse is called with `{ reportInput: true }`. Then it equals the original value (e.g. `12.345`).
- When the base type fails (`invalid_type` for strings, NaN or ±Infinity passed to z.number()), the check does not run and adds no issue.
- The method also exists on ZodNumber subclasses: `z.int().maxDecimals(0)` and `z.float64().maxDecimals(2)` work and return schemas of the same class.
- With a non-English locale configured, the issue's code, origin, maximum and inclusive fields are the same as in R2. Only the English locale must produce the dedicated "Too many decimal places" message.

## Out of scope

- No change to JSON Schema output: `z.toJSONSchema(z.number().maxDecimals(2))` must equal `z.toJSONSchema(z.number())`. No `multipleOf` or other keyword is emitted, and `fromJSONSchema` is not changed.
- No dedicated translations for non-English locales. They keep their generic `too_big` handling.
- No new issue code. The `$ZodIssue` union and the `$ZodIssueTooBig` interface are not changed (`origin` already accepts arbitrary strings).
- No `minDecimals`, `decimals`/`exactDecimals`, rounding or coercion. Parsed values are never changed.
- No bigint, string or Date support. The check only measures finite JavaScript numbers.
- Exporting the check from `zod/mini` and adding a dedicated AOT path in `z.compile` are not required. Compiling a schema that contains this check may fall back to the runtime parser, but must not change parse results.
- No change to `ZodNumber` introspection: `minValue`, `maxValue`, `isInt`, `isFinite` and `format` stay the same after `.maxDecimals(n)`, and nothing is written to the schema bag.
- Docs (an MDX entry next to `.multipleOf()`) are welcome but are not checked by acceptance tests.

## Compatibility

- Default behaviour of `z.number()` and all existing number checks (`gt`, `gte`, `min`, `lt`, `lte`, `max`, `int`, `positive`, `nonnegative`, `negative`, `nonpositive`, `multipleOf`, `step`) is unchanged. The new check only runs when explicitly added.
- Existing English `too_big` messages are unchanged for every origin other than "decimals": e.g. `z.number().max(10)` still yields "Too big: expected number to be <=10", and `z.string().max(3)` still yields "Too big: expected string to have <=3 characters".
- `multipleOf` keeps its current semantics, `not_multiple_of` issue and "Invalid number: must be a multiple of <divisor>" message.
- Issue finalization is unchanged: `inst`, `continue` and `input` are stripped unless `reportInput` is set, and message precedence (check-level error, schema-level error, parse-context error, z.config customError, locale) is the same as for other checks.
- Existing exports of `zod/v4`, `zod` and `zod/v4/core` keep their names and signatures. Only new names are added.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
