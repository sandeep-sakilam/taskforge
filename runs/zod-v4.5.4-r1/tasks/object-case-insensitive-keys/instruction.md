# caseInsensitiveKeys option for z.object()

Add an opt-in `caseInsensitiveKeys?: boolean | undefined` option to the object params accepted by `z.object()`, `z.strictObject()` and `z.looseObject()`. It is stored on the def as `def.caseInsensitiveKeys`. When it is `true`, each declared string key also matches an input key whose `String.prototype.toLowerCase()` form is the same. The parsed output always uses the shape's spelling. An exact-case input key wins over a case-folded one. Input keys that no declared key uses still go through the normal strip / strict / loose / catchall handling.

## Motivation

HTTP headers, environment variables and legacy config files often spell the same key with different casing (`Content-Type`, `CONTENTTYPE`, `contenttype`). Today a user has to add a `z.preprocess` step that rebuilds the input object before validation. That is verbose, drops type inference ergonomics, and is easy to get wrong when combined with strict/loose objects. A built-in, opt-in flag keeps the shape as the single source of truth for output key spelling. It composes with existing unknown-key handling and leaves the default (case-sensitive) fast path untouched.

## Required behaviour

1. **R1.** With `const s = z.object({ contentType: z.string() }, { caseInsensitiveKeys: true })`, each of `s.parse({ CONTENTTYPE: "x" })`, `s.parse({ contenttype: "x" })`, `s.parse({ ContentType: "x" })` and `s.parse({ contentType: "x" })` returns exactly `{ contentType: "x" }`. Matching is plain `toLowerCase()` equality with no other normalisation: `s.safeParse({ "content-type": "x" })` fails with one issue `{ code: "invalid_type", expected: "string", path: ["contentType"], message: "Invalid input: expected string, received undefined" }`.
2. **R2.** An exact-case input key always wins over case-folded variants. Example: with `z.object({ a: z.string() }, { caseInsensitiveKeys: true })`, parsing `{ A: "upper", a: "exact" }` returns `{ a: "exact" }`. If no exact-case key is present but several case variants are, the first matching key in the input's `for...in` enumeration order is used. Example: with `z.object({ foo: z.string() }, { caseInsensitiveKeys: true })`, parsing `{ FOO: "1", Foo: "2" }` returns `{ foo: "1" }`.
3. **R3.** A declared key consumes at most one input key. Every input key that no declared key consumed is an unknown key and follows the schema's normal unknown-key mode. This includes case variants that lost under R2. For example, with `{ caseInsensitiveKeys: true }` and shape `{ a: z.string() }`, the input `{ A: "upper", a: "exact", Extra: 1 }` gives these results: z.object returns `{ a: "exact" }`. z.looseObject returns `{ a: "exact", A: "upper", Extra: 1 }`. z.strictObject fails with exactly one issue `{ code: "unrecognized_keys", keys: ["A", "Extra"], path: [], message: 'Unrecognized keys: "A", "Extra"' }`. With `.catchall(z.number())`, "A" and "Extra" are validated by the catchall: "Extra" is copied as `Extra: 1`, and "A" yields an issue with path `["A"]` and message "Invalid input: expected number, received string".
4. **R4.** Issues raised for a declared key use the shape's spelling in `path`, whatever spelling the input used. Example: with `z.object({ contentType: z.string() }, { caseInsensitiveKeys: true })`, `safeParse({ CONTENTTYPE: 5 })` fails with exactly one issue `{ code: "invalid_type", expected: "string", path: ["contentType"], message: "Invalid input: expected string, received number" }`. `safeParse({})` fails with exactly one issue whose path is `["contentType"]` and whose message is "Invalid input: expected string, received undefined".
5. **R5.** An input key that exactly equals a declared key is only ever assigned to that declared key. Each remaining declared key (taken in shape order) takes the first input key, in `for...in` order, that case-folds to it and is neither an exact match for another declared key nor already taken. Example: with `z.object({ a: z.string().optional(), A: z.string().optional() }, { caseInsensitiveKeys: true })`, parsing `{ a: "x" }` returns `{ a: "x" }`, parsing `{ a: "x", A: "y" }` returns `{ a: "x", A: "y" }`, and parsing `{ a: "x", aa: "z" }` returns `{ a: "x" }`.
6. **R6.** Without the option, or with `caseInsensitiveKeys: false` / `undefined`, behaviour is exactly as at the base commit. Example: `z.object({ contentType: z.string() }).safeParse({ CONTENTTYPE: "x" })` fails with one issue whose path is `["contentType"]` and whose message is "Invalid input: expected string, received undefined". Example: `z.object({ contentType: z.string() }, { caseInsensitiveKeys: false }).parse({ contentType: "x", CONTENTTYPE: "y" })` returns `{ contentType: "x" }`. Only the boolean `true` turns the feature on.
7. **R7.** Schemas derived with `.extend()`, `.safeExtend()`, `.pick()`, `.omit()`, `.partial()`, `.exactPartial()`, `.required()`, `.strict()`, `.strip()`, `.loose()`, `.passthrough()` and `.catchall()` keep the flag, and so does `.merge()` called on a flagged receiver. In every case `def.caseInsensitiveKeys` stays `true`. Example: `z.object({ a: z.string() }, { caseInsensitiveKeys: true }).extend({ bB: z.number() }).strict().parse({ A: "x", BB: 1 })` returns `{ a: "x", bB: 1 }`.
8. **R8.** Results are the same in every parsing mode: `parse`, `safeParse`, `parseAsync`, `safeParseAsync`, parsing with `{ jitless: true }` in the parse context, and parsing when `z.config({ jitless: true })` is set. Example: `await z.object({ n: z.number() }, { caseInsensitiveKeys: true }).parseAsync({ N: 1 })` resolves to `{ n: 1 }`, and the same schema's `parse({ N: 1 }, { jitless: true })` returns `{ n: 1 }`.

## Public API

- `z.object(shape?, params?: string | { caseInsensitiveKeys?: boolean | undefined; error?: ...; message?: ... })`: New optional field of the object params type (`core.$ZodObjectParams`). When `true`, declared string keys are matched case-insensitively against input keys (comparison via `String.prototype.toLowerCase()` on both sides). Output keys always use the shape's spelling. Omitted, `undefined` or `false` keeps today's exact-case behaviour. Importable from `zod/v4`.
- `z.strictObject(shape, params?: string | { caseInsensitiveKeys?: boolean | undefined; ... })`: Same option for strict objects. Input keys that no declared key uses are reported in a single `unrecognized_keys` issue, as today. Importable from `zod/v4`.
- `z.looseObject(shape, params?: string | { caseInsensitiveKeys?: boolean | undefined; ... })`: Same option for loose objects. Input keys that no declared key uses are copied to the output under their original input spelling, as today. Importable from `zod/v4`.
- `caseInsensitiveKeys?: boolean | undefined`: New optional field on the object def. Readable as `schema.def.caseInsensitiveKeys` / `schema._zod.def.caseInsensitiveKeys`. It is `true` when the option was passed as `true` and `undefined` when it was not passed. Derived schemas built by object methods keep this field. Importable from `zod/v4/core`.

## Examples

Basic case-insensitive matching. The output uses the shape's spelling.

```ts
import * as z from "zod/v4";

const Headers = z.object({ contentType: z.string() }, { caseInsensitiveKeys: true });
console.log(JSON.stringify(Headers.parse({ CONTENTTYPE: "application/json" })));
console.log(JSON.stringify(Headers.parse({ contenttype: "text/plain" })));
console.log(Headers.def.caseInsensitiveKeys);
```

Expected output:

```text
{"contentType":"application/json"}
{"contentType":"text/plain"}
true
```

An exact-case key wins. Otherwise the first variant in input order wins.

```ts
import * as z from "zod/v4";

const A = z.object({ a: z.string() }, { caseInsensitiveKeys: true });
console.log(JSON.stringify(A.parse({ A: "upper", a: "exact" })));

const Foo = z.object({ foo: z.string() }, { caseInsensitiveKeys: true });
console.log(JSON.stringify(Foo.parse({ FOO: "1", Foo: "2" })));
```

Expected output:

```text
{"a":"exact"}
{"foo":"1"}
```

Keys that no declared key uses follow strip / loose / strict handling.

```ts
import * as z from "zod/v4";

const input = { A: "upper", a: "exact", Extra: 1 };
console.log(JSON.stringify(z.object({ a: z.string() }, { caseInsensitiveKeys: true }).parse(input)));
console.log(JSON.stringify(z.looseObject({ a: z.string() }, { caseInsensitiveKeys: true }).parse(input)));
const r = z.strictObject({ a: z.string() }, { caseInsensitiveKeys: true }).safeParse(input);
console.log(r.success);
console.log(JSON.stringify(r.error!.issues.map((i) => [i.code, i.path, i.message])));
```

Expected output:

```text
{"a":"exact"}
{"a":"exact","A":"upper","Extra":1}
false
[["unrecognized_keys",[],"Unrecognized keys: \"A\", \"Extra\""]]
```

Issue paths use the shape's spelling.

```ts
import * as z from "zod/v4";

const s = z.object({ contentType: z.string() }, { caseInsensitiveKeys: true });
const r1 = s.safeParse({ CONTENTTYPE: 5 });
console.log(JSON.stringify(r1.error!.issues.map((i) => [i.code, i.path, i.message])));
const r2 = s.safeParse({ "content-type": "x" });
console.log(JSON.stringify(r2.error!.issues.map((i) => [i.code, i.path, i.message])));
```

Expected output:

```text
[["invalid_type",["contentType"],"Invalid input: expected string, received number"]]
[["invalid_type",["contentType"],"Invalid input: expected string, received undefined"]]
```

Default behaviour is unchanged. Derived schemas keep the flag.

```ts
import * as z from "zod/v4";

console.log(z.object({ contentType: z.string() }).safeParse({ CONTENTTYPE: "x" }).success);

const derived = z.object({ a: z.string() }, { caseInsensitiveKeys: true }).extend({ bB: z.number() }).strict();
console.log(JSON.stringify(derived.parse({ A: "x", BB: 1 })));
console.log(derived.def.caseInsensitiveKeys);
```

Expected output:

```text
false
{"a":"x","bB":1}
true
```

Async parsing and jitless parsing give the same result.

```ts
import * as z from "zod/v4";

const s = z.object({ n: z.number() }, { caseInsensitiveKeys: true });
console.log(JSON.stringify(await s.parseAsync({ N: 1 })));
console.log(JSON.stringify(s.parse({ N: 1 }, { jitless: true })));
```

Expected output:

```text
{"n":1}
{"n":1}
```

## Edge cases

- Empty input object `{}`: required declared keys report the usual missing-key issue at the shape-spelled path. Optional keys are omitted. A `.default(v)` field yields `v`.
- Present-but-undefined values: `{ CONTENTTYPE: undefined }` against `contentType: z.string().optional()` counts as present. The output is `{ contentType: undefined }`, i.e. the key exists with value undefined, the same as an exact-case key present with an undefined value today.
- Non-object input (e.g. `"x"`, `null`, an array): unchanged. One issue with code "invalid_type", expected "object", path [].
- Symbol keys in the shape are matched by exact identity only. Case folding applies to string keys only.
- Input keys are found for case-insensitive matching by `for...in` enumeration (enumerable string keys). Exact-case presence is still decided exactly as today.
- A declared `__proto__` key, and an input `__proto__` key that nothing declares, are treated exactly as today. They are never assigned onto the output prototype.
- Case folding uses `String.prototype.toLowerCase()` (locale-independent) on both sides. Multi-character folds such as "ß" vs "SS" do not match. Punctuation, hyphens, underscores and whitespace are never normalised: "content-type" does not match "contentType", and "content_type" does not match "contentType".
- The flag is not inherited by nested object schemas. Each `z.object()` needs its own `caseInsensitiveKeys: true` for its keys to fold.
- Shapes with declared keys that differ only by case (e.g. `a` and `A`) are allowed and never throw. Assignment follows R5.
- `z.object(shape, "custom message")` (string params) behaves exactly as today and leaves the flag unset.
- In strict mode the `unrecognized_keys` issue lists keys in their original input spelling, in input enumeration order.

## Out of scope

- No change to inferred TypeScript input/output types: they keep the shape's key spelling.
- No change to JSON Schema generation (`z.toJSONSchema` / `.toJSONSchema()`): properties keep shape spelling and no case-insensitivity annotation is emitted.
- Discriminated unions, `.keyof()`, `z.record()`, `z.map()` and intersections still look up keys exactly as today. Discriminator lookup is not made case-insensitive.
- No key normalisation beyond `toLowerCase()` equality: no kebab/snake/camel conversion and no trimming.
- No new issue codes, no new locale messages, and no changes to existing messages.
- No new chainable method (e.g. `.caseInsensitive()`). The feature is only the factory parameter and the def field that derived schemas keep.
- Documentation wording is not prescribed. It may be added to packages/docs/content but is not required for acceptance.

## Compatibility

- Objects created without `caseInsensitiveKeys: true` parse exactly as at the base commit: same outputs, same issues, same key order, and the same JIT fast path.
- `z.object()`, `z.strictObject()` and `z.looseObject()` keep their existing signatures and return types. The new field is purely additive on `$ZodObjectParams` / `$ZodObjectDef`, and `zod/mini` object factories accept it through the same shared params type.
- Strip / strict / loose / catchall semantics for unknown keys are unchanged. The `unrecognized_keys` issue keeps its shape and its English message format: `Unrecognized key: "k"` for one key, `Unrecognized keys: "k1", "k2"` for several.
- Existing behaviour of `.pick()`, `.omit()`, `.extend()`, `.merge()`, `.partial()` and `.required()` is unchanged, including the errors they throw for schemas with refinements and for unrecognized mask keys.
- Any ahead-of-time compilation of a flagged schema must give the same results as the runtime parser, or fall back to it.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
