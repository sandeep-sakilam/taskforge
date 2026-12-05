# sortObjectKeys option for z.toJSONSchema()

Adds an opt-in boolean parameter `sortObjectKeys` to `z.toJSONSchema()` (schema and registry forms), to the `.toJSONSchema()` method on classic schemas, and to the `libraryOptions` of the Standard JSON Schema methods. When it is `true`, every `properties` object and `required` array that Zod builds for a `z.object(...)` (including the merged object that intersection folding produces) is ordered by key. The `$defs` / `definitions` map, including the registry `__shared` defs, is ordered the same way. Keys are compared by UTF-16 code unit, the same order as `Array.prototype.sort()` with no comparator. Object shapes are also walked in sorted key order, so auto-generated definition ids (`__schemaN`, `schemaN`) and cycle break points no longer depend on the order fields were declared in. Output is unchanged when the option is omitted or false.

## Motivation

Teams commit generated JSON Schema files to git and snapshot them in tests. Right now the output follows Zod shape declaration order, so moving a field within a `z.object({...})` reorders `properties`, `required`, `$defs`, and even renumbers auto-generated `__schemaN` ids. The result is a noisy diff that has no semantic meaning. An opt-in, deterministic key order makes the generated schema depend only on what the shape means, not on how its source code is laid out.

## Required behaviour

1. **R1.** Default output stays the same: for `const S = z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() })`, both `JSON.stringify(z.toJSONSchema(S))` and `JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: false }))` equal exactly `{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}`.
2. **R2.** For the same `S`, both `JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true }))` and `JSON.stringify(S.toJSONSchema({ sortObjectKeys: true }))` equal exactly `{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}`. Only the order changes; the set of keys and their values stay the same.
3. **R3.** Keys are compared by UTF-16 code unit, not by locale and not by numeric value: for `z.object({ b: z.string(), B: z.string(), _c: z.string(), a10: z.string(), a2: z.string(), a1: z.string() })` with `{ sortObjectKeys: true }`, `Object.keys(result.properties)` and `result.required` both equal `["B", "_c", "a1", "a10", "a2", "b"]`.
4. **R4.** Sorting applies at every depth, wherever an object schema is emitted. With `{ sortObjectKeys: true }`, `z.object({ y: z.object({ q: z.string(), p: z.string() }), x: z.array(z.object({ n: z.string(), m: z.string() })) })` yields `Object.keys(result.properties)` equal to `["x", "y"]`, `Object.keys(result.properties.y.properties)` equal to `["p", "q"]`, and `Object.keys(result.properties.x.items.properties)` equal to `["m", "n"]`. The same holds for objects inside unions, tuples, records' value schemas, and `$defs` bodies.
5. **R5.** Definition maps are sorted by key. For `const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) })`, `Object.keys(z.toJSONSchema(T).$defs)` equals `["Zeta", "Alpha"]` (unchanged default) and `Object.keys(z.toJSONSchema(T, { sortObjectKeys: true }).$defs)` equals `["Alpha", "Zeta"]`. With `{ sortObjectKeys: true, target: "draft-07" }` (and also with `target: "openapi-3.0"`), `Object.keys(result.definitions)` equals `["Alpha", "Zeta"]`.
6. **R6.** Output does not depend on declaration order, including auto-generated ids. With `const s = z.string(); const n = z.number();`, `A = z.object({ c: n, b: s, d: n, a: s })` and `B = z.object({ a: s, b: s, c: n, d: n })`, `JSON.stringify(z.toJSONSchema(A, { reused: "ref", sortObjectKeys: true }))` and the same call on `B` both equal exactly `{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"$ref":"#/$defs/__schema0"},"b":{"$ref":"#/$defs/__schema0"},"c":{"$ref":"#/$defs/__schema1"},"d":{"$ref":"#/$defs/__schema1"}},"required":["a","b","c","d"],"additionalProperties":false,"$defs":{"__schema0":{"type":"string"},"__schema1":{"type":"number"}}}`. Without the option, A's output instead maps `n` to `__schema0`.
7. **R7.** The merged object from intersection folding is also sorted: `z.toJSONSchema(z.object({ d: z.string(), b: z.string() }).and(z.object({ c: z.string(), a: z.string() })), { sortObjectKeys: true })` has no `allOf`, has `Object.keys(result.properties)` equal to `["a", "b", "c", "d"]`, `result.required` equal to `["a", "b", "c", "d"]`, and `result.additionalProperties` equal to `false`. Without the option, both orders are `["d", "b", "c", "a"]`.
8. **R8.** Registry form: given `const reg = z.registry<{ id: string }>(); reg.add(z.object({ b: z.string(), a: z.number().meta({ id: "Zeta" }), c: z.boolean().meta({ id: "Alpha" }) }), { id: "Root" });`, the call `z.toJSONSchema(reg, { sortObjectKeys: true })` returns `schemas.Root` with `Object.keys(schemas.Root.properties)` equal to `["a", "b", "c"]` and `schemas.Root.required` equal to `["a", "b", "c"]`. It also returns `Object.keys(schemas.__shared.$defs)` equal to `["Alpha", "Zeta"]`, where `schemas.__shared.$defs.Alpha` deep-equals `{ type: "boolean" }` and `schemas.__shared.$defs.Zeta` deep-equals `{ type: "number" }`.

## Public API

- `z.toJSONSchema(schema: z.core.$ZodType, params?: { sortObjectKeys?: boolean; /* ...existing params */ }): z.core.ZodStandardJSONSchemaPayload<typeof schema>`: When `true`, `properties` and `required` of every object schema, and the keys of `$defs`/`definitions`, are emitted in UTF-16 code-unit order, and object shapes are walked in that order. Omitted, `undefined`, or `false` means the current behaviour (declaration order). Importable from `zod/v4`.
- `z.toJSONSchema(registry: z.core.$ZodRegistry<{ id?: string | undefined }>, params?: { sortObjectKeys?: boolean; uri?: (id: string) => string; /* ...existing params */ }): { schemas: Record<string, z.core.ZodStandardJSONSchemaPayload<z.core.$ZodType>> }`: Registry form: each emitted schema follows the same sorting rules, and the keys of `schemas.__shared.$defs` (or `schemas.__shared.definitions` for non-2020-12 targets) are sorted too. The order of the top-level `schemas` keys does not change (registry insertion order). Importable from `zod/v4`.
- `schema.toJSONSchema(params?: z.core.ToJSONSchemaParams): z.core.ZodStandardJSONSchemaPayload<this>  // params now accepts sortObjectKeys?: boolean`: The instance method accepts `sortObjectKeys` and returns the same result as `z.toJSONSchema(schema, params)` for the same params. Importable from `zod/v4`.
- `sortObjectKeys?: boolean`: New optional field on the `JSONSchemaGeneratorParams` interface. The `ToJSONSchemaParams` and `RegistryToJSONSchemaParams` types derive from it, so they gain the field automatically (they are also reachable as `z.core.ToJSONSchemaParams` etc.). Its JSDoc should say that it defaults to `false`. Importable from `zod/v4/core`.

## Examples

Sorting properties and required of an object (compare with default output)

```ts
import * as z from "zod/v4";

const S = z.object({ b: z.string(), a: z.number().optional(), c: z.boolean() });
console.log(JSON.stringify(z.toJSONSchema(S)));
console.log(JSON.stringify(z.toJSONSchema(S, { sortObjectKeys: true })));
```

Expected output:

```text
{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"b":{"type":"string"},"a":{"type":"number"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}
{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"type":"number"},"b":{"type":"string"},"c":{"type":"boolean"}},"required":["b","c"],"additionalProperties":false}
```

Code-unit ordering via the instance method

```ts
import * as z from "zod/v4";

const S = z.object({ b: z.string(), B: z.string(), _c: z.string(), a10: z.string(), a2: z.string(), a1: z.string() });
const out = S.toJSONSchema({ sortObjectKeys: true });
console.log(JSON.stringify(Object.keys(out.properties!)));
console.log(JSON.stringify(out.required));
```

Expected output:

```text
["B","_c","a1","a10","a2","b"]
["B","_c","a1","a10","a2","b"]
```

Sorted $defs, and draft-07 definitions

```ts
import * as z from "zod/v4";

const T = z.object({ a: z.string().meta({ id: "Zeta" }), b: z.number().meta({ id: "Alpha" }) });
console.log(JSON.stringify(Object.keys(z.toJSONSchema(T).$defs!)));
console.log(JSON.stringify(Object.keys(z.toJSONSchema(T, { sortObjectKeys: true }).$defs!)));
console.log(JSON.stringify(Object.keys(z.toJSONSchema(T, { sortObjectKeys: true, target: "draft-07" }).definitions!)));
```

Expected output:

```text
["Zeta","Alpha"]
["Alpha","Zeta"]
["Alpha","Zeta"]
```

Output, including auto-generated ids, is identical no matter how fields are declared

```ts
import * as z from "zod/v4";

const s = z.string();
const n = z.number();
const A = z.object({ c: n, b: s, d: n, a: s });
const B = z.object({ a: s, b: s, c: n, d: n });
const opts = { reused: "ref", sortObjectKeys: true } as const;
console.log(JSON.stringify(z.toJSONSchema(A, opts)));
console.log(JSON.stringify(z.toJSONSchema(A, opts)) === JSON.stringify(z.toJSONSchema(B, opts)));
```

Expected output:

```text
{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"object","properties":{"a":{"$ref":"#/$defs/__schema0"},"b":{"$ref":"#/$defs/__schema0"},"c":{"$ref":"#/$defs/__schema1"},"d":{"$ref":"#/$defs/__schema1"}},"required":["a","b","c","d"],"additionalProperties":false,"$defs":{"__schema0":{"type":"string"},"__schema1":{"type":"number"}}}
true
```

User-supplied default values are not reordered

```ts
import * as z from "zod/v4";

const S = z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" });
const out = z.toJSONSchema(S, { sortObjectKeys: true });
console.log(JSON.stringify(Object.keys(out.properties!)));
console.log(JSON.stringify(out.default));
```

Expected output:

```text
["a","b"]
{"b":"x","a":"y"}
```

## Edge cases

- Missing or empty params: `z.toJSONSchema(S)`, `z.toJSONSchema(S, {})`, and `{ sortObjectKeys: undefined }` give output byte-identical to today's (declaration order).
- Only the exact value `true` turns sorting on. `false`, `undefined`, and any non-boolean value (which TypeScript rejects anyway) leave the default behaviour in place, and no error is thrown.
- Empty object: `z.object({})` with `{ sortObjectKeys: true }` emits `properties: {}` and no `required` key, the same as today.
- If no key is required (for example every field is `.optional()`), no `required` array is emitted, the same as today. With `io: "input"`, `required` is computed from input optionality as today and then sorted.
- Integer-like keys: a JavaScript object always enumerates integer-like keys ("9", "10") first, in ascending numeric order, so `Object.keys(properties)` for such keys follows the JS engine and cannot change. `required` and `$defs` keys are plain arrays or ordered by code unit, so `z.object({ "10": z.string(), "9": z.string() })` yields `required` equal to `["10", "9"]`.
- A `__proto__` shape key is still emitted as an own property and is sorted like any other key (code unit `_` = 0x5F, which comes after uppercase letters and before lowercase letters).
- User-supplied data is never reordered. Values of `default`, `examples`, `const`, `enum`, and any keyword supplied through `.meta()` (even a keyword named `properties` or `required`) keep their given order. Anything written by the `override` callback is also left as written. For example, `z.object({ b: z.string(), a: z.string() }).default({ b: "x", a: "y" })` with `{ sortObjectKeys: true }` gives `Object.keys(result.default)` equal to `["b", "a"]` while `Object.keys(result.properties)` equals `["a", "b"]`.
- `z.record(z.enum([...]), ...)` keeps its `required` array in enum value order. `patternProperties` keys, `anyOf`/`oneOf`/`allOf`/`prefixItems` array order, and enum value order do not change.
- Duplicate-id detection, `cycles: "throw"` errors, and unrepresentable-type errors throw the same error messages as today. With sorting on, object shapes are walked in sorted key order, so `override` and `unrepresentable` callbacks may be called in that order, and the reported cycle path is the one reached through that order.
- Standard JSON Schema: `S["~standard"].jsonSchema.output({ target: "draft-2020-12", libraryOptions: { sortObjectKeys: true } })` returns sorted output. Without that libraryOption it returns the current output.

## Out of scope

- Sorting any other keywords or the key order inside a schema object (e.g. where `type`, `properties`, `required`, `additionalProperties`, `$schema`, `$defs` sit relative to each other stays as today).
- Sorting arrays other than an object's `required` (union branches, tuple items, `enum` values, `allOf` members).
- Changing the order of the top-level `schemas` map that the registry form returns.
- Adding the option to the deprecated `JSONSchemaGenerator` class constructor or its `emit` params.
- Custom comparators, locale-aware or natural/numeric sorting, and sort-direction options.
- Any change to `z.fromJSONSchema`, parsing, or validation behaviour.
- Changing the naming scheme of auto-generated definition ids (`__schemaN` / `schemaN`). Only the traversal order that numbers them depends on the option.

## Compatibility

- When `sortObjectKeys` is omitted or `false`, the output of `z.toJSONSchema`, `.toJSONSchema()` and the Standard JSON Schema methods must stay byte-identical (`JSON.stringify`) to v4.5.4 for every schema, target, `io`, `reused`, `cycles` and `external`/registry setting.
- Existing params (`target`, `io`, `reused`, `cycles`, `unrepresentable`, `override`, `metadata`, `uri`) behave as today and combine freely with `sortObjectKeys`.
- The returned payload keeps its non-enumerable `~standard` property.
- `.meta({ id })` extraction, stripping the `id` from the root body and from `$defs` bodies, JSON Pointer escaping of def ids, and `#` self-references for id-less recursive roots all stay the same.
- Existing exported types keep their names. Adding the optional field to `JSONSchemaGeneratorParams`/`ToJSONSchemaParams`/`RegistryToJSONSchemaParams` must not break existing callers that type-check today.
- The new parameter is documented in the JSON Schema page under `packages/docs/content/`, alongside the other `z.toJSONSchema()` params.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
