# Value::applyMergePatch implementing RFC 7396 JSON Merge Patch

Add a public member function `void Json::Value::applyMergePatch(const Json::Value& patch)` that changes `*this` in place, following the MergePatch algorithm in RFC 7396 section 2. If the patch is not an object, it replaces the target. If the patch is an object, any target that is not an object first becomes an empty object. Then, for each patch member, a null value removes that member from the target, and any other value is merged recursively into the target's member of the same name (the member is created if it does not exist). Arrays and scalars are replaced as a whole. They are never merged.

## Motivation

Services that take partial updates (HTTP PATCH with Content-Type application/merge-patch+json) need RFC 7396 semantics. Today every jsoncpp user writes this recursion by hand with removeMember, operator[] and assignment. The details are easy to get wrong: nulls inside newly created nested objects must be stripped, arrays must not be merged element by element, and a non-object target must be turned into an object. A single library call with exact RFC semantics removes this repeated, bug-prone code.

## Required behaviour

1. **R1.** Applying the patch parsed from {"a":"z","c":{"f":null}} to the target parsed from {"a":"b","c":{"d":"e","f":"g"}} leaves the target equal (operator==) to the value parsed from {"a":"z","c":{"d":"e"}}. Written with Json::writeString and a StreamWriterBuilder whose "indentation" is "", it is exactly the string {"a":"z","c":{"d":"e"}}.
2. **R2.** When the patch is not an object, the target becomes equal to the patch, whatever the target's type. The target {"a":"c"} with patch ["c"] becomes ["c"] (isArray() is true). The target {"a":"foo"} with patch Json::Value() (null) becomes null (isNull() is true). The target {"a":"foo"} with patch Json::Value("bar") becomes the string "bar". The target [1,2] with patch Json::Value(7) becomes the int 7.
3. **R3.** When the patch is an object and the target is not, the target is first replaced by an empty object and then merged. The target ["a","b"] with patch {"a":"c"} becomes {"a":"c"}. The target [1,2] with patch {"a":"b","c":null} becomes {"a":"b"}. The target Json::Value(5) with patch {"a":null} becomes {} (isObject() is true, size() is 0). The target Json::Value() (null) with patch Json::Value(Json::objectValue) becomes an empty objectValue, not null.
4. **R4.** A null patch member for a name that is missing from the target does not add that member, and members not named in the patch are left unchanged. The target {"e":null} with patch {"a":1} becomes {"a":1,"e":null}. The target {"a":1} with patch {"b":null} stays {"a":1} (isMember("b") is false). The target {"a":"b"} with patch {} stays {"a":"b"}.
5. **R5.** Object values in the patch are applied recursively even when the target has no such member, so null members inside them are removed rather than stored. The target {} with patch {"a":{"bb":{"ccc":null}}} becomes {"a":{"bb":{}}}. The target {"a":{"x":1}} with patch {"a":{"y":{"z":null,"w":2}}} becomes {"a":{"x":1,"y":{"w":2}}}.
6. **R6.** Arrays are replaced as a whole and copied exactly, including null elements and objects with null members inside them. The target {"a":[{"b":"c"}]} with patch {"a":[1]} becomes {"a":[1]}. The target {} with patch {"a":[{"b":null}]} becomes {"a":[{"b":null}]}. The target {"a":[1,2,3]} with patch {"a":{"0":9}} becomes {"a":{"0":9}}.
7. **R7.** Patch values replace target values with their exact ValueType. The target {"n":1} with patch {"n":2.5} gives target["n"].isDouble() == true and asDouble() == 2.5. Member names are matched on all their bytes, including embedded NUL characters: with a target that has members "k" (1) and std::string("k\0x", 3) (2), a patch whose only member is std::string("k\0x", 3) set to null removes only that member and leaves {"k":1}.
8. **R8.** Aliasing gives the same result as patching with a deep copy of the patch. Given Json::Value v parsed from {"a":null,"b":{"c":null,"d":1}}, the call v.applyMergePatch(v) leaves v equal to {"b":{"d":1}}. Given t parsed from {"x":{"y":1},"p":{"x":null}}, the call t.applyMergePatch(t["p"]) leaves t equal to {"p":{"x":null}}.

## Public API

- `void applyMergePatch(const Value& patch);`: Non-static, non-const public member function of Json::Value, declared in the class body in include/json/value.h with a Doxygen comment and implemented in the existing library sources. It applies `patch` to `*this` as specified by RFC 7396 section 2:
- If `patch` is not of type objectValue, `*this` ends up equal (operator==) to `patch`.
- Otherwise, if `*this` is not of type objectValue, it first becomes an empty objectValue. Then, for each member (name, value) of `patch`: if the value is null, the member `name` is removed from `*this` if it exists, and nothing happens if it does not; otherwise the member `name` of `*this` (created as null if absent) gets the patch value applied to it recursively by the same rules.
The function does not return anything. It never reports an error or throws a Json exception for any combination of target and patch types; only allocation failure may propagate. The result is the same as if `patch` were deep-copied before being applied, so `patch` may be `*this` itself or a value nested inside `*this`. Importable from `include/json/value.h (#include <json/value.h> or <json/json.h>)`.

## Examples

Apply the RFC 7396 section 3 example and print the result in compact form.

```cpp
#include <json/json.h>
#include <iostream>
#include <memory>
#include <string>

static Json::Value parse(const std::string& text) {
  Json::CharReaderBuilder rb;
  std::unique_ptr<Json::CharReader> reader(rb.newCharReader());
  Json::Value v;
  std::string errs;
  reader->parse(text.data(), text.data() + text.size(), &v, &errs);
  return v;
}

int main() {
  Json::Value target = parse(
      R"({"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"})");
  Json::Value patch = parse(
      R"({"title":"Hello!","phoneNumber":"+01-123-456-7890","author":{"familyName":null},"tags":["example"]})");
  target.applyMergePatch(patch);
  Json::StreamWriterBuilder wb;
  wb["indentation"] = "";
  std::cout << Json::writeString(wb, target) << std::endl;
  return 0;
}
```

Expected output:

```text
{"author":{"givenName":"John"},"content":"This will be unchanged","phoneNumber":"+01-123-456-7890","tags":["example"],"title":"Hello!"}
```

Non-object patches replace the target. An object patch turns a non-object target into an object.

```cpp
#include <json/json.h>
#include <iostream>

int main() {
  Json::StreamWriterBuilder wb;
  wb["indentation"] = "";

  Json::Value a(Json::objectValue);
  a["x"] = 1;
  a.applyMergePatch(Json::Value("bar"));
  std::cout << Json::writeString(wb, a) << std::endl;

  Json::Value b(Json::arrayValue);
  b.append(1);
  Json::Value p(Json::objectValue);
  p["a"] = "c";
  p["gone"] = Json::Value();
  b.applyMergePatch(p);
  std::cout << Json::writeString(wb, b) << std::endl;

  Json::Value c(5);
  c.applyMergePatch(Json::Value(Json::objectValue));
  std::cout << Json::writeString(wb, c) << std::endl;
  return 0;
}
```

Expected output:

```text
"bar"
{"a":"c"}
{}
```

## Edge cases

- Empty object patch {}: an object target is unchanged. A non-object target (null, number, string, bool, array) becomes an empty objectValue.
- Null patch (Json::Value()): the target becomes null, even when it was an object. This follows RFC 7396, where a non-object patch replaces the target.
- Empty array patch []: the target becomes an empty arrayValue.
- Null-valued patch member whose name is not in the target: no-op, and the member is not created.
- Null-valued patch member whose target member exists, with any value including null: the member is removed, so isMember(name) becomes false.
- Patch member value that is an object while the target member is missing or not an object: the target member becomes an object built by applying that object patch to an empty object, so nested nulls are dropped.
- Patch arrays are never merged with target arrays element by element. They replace the target value, and null elements or null object members inside them are kept.
- Patch with the same object nested deeply (e.g. 50 levels): each level merges recursively. No depth limit is imposed beyond ordinary recursion.
- The patch is `*this` or a sub-value of `*this`: the result is the same as applying a deep copy of the patch taken before the call (see R8).
- Invalid input does not exist for this operation: every pair of ValueTypes is valid, and no Json::LogicError or Json::RuntimeError is thrown.
- Member names with embedded NUL bytes or empty names ("") are treated like any other name, matched on their full byte content.

## Out of scope

- RFC 6902 JSON Patch (operation arrays such as add/remove/replace) is not part of this task.
- Generating a merge patch from two documents (a diff) is not part of this task.
- Free-function, const or copy-returning variants (e.g. a `Value mergePatched(...) const`), and any other new overloads.
- Preserving or merging comments and source offsets (getOffsetStart/getOffsetLimit). After the call, the comments and offsets of `*this` and its members are unspecified and must not be tested.
- No change to the reader, the writers, builder settings, or any existing Value method.
- No new source or header files and no changelog entry.

## Compatibility

- The method is purely additive. No existing signature, default or behaviour changes, including operator=, removeMember, operator[], copy, copyPayload, swap and the comparison operators.
- Adding a non-virtual member function must not change sizeof(Json::Value) or its data layout.
- The library must still compile with -std=c++11 and keep its current behaviour when string_view support (JSONCPP_HAS_STRING_VIEW) is present or absent.
- `patch` is taken by const reference and is never modified, except when it is `*this` itself or a sub-value of `*this`, in which case it is changed only as the result of the target being modified.
- All existing tests in src/test_lib_json and the JSON test suite must pass unchanged.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
