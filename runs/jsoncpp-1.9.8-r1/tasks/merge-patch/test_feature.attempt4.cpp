#include "jsontest.h"
#include <json/json.h>
#include <memory>
#include <string>

namespace {

Json::Value mpParse(const std::string& text) {
  Json::CharReaderBuilder rb;
  std::unique_ptr<Json::CharReader> reader(rb.newCharReader());
  Json::Value v;
  std::string errs;
  bool ok = reader->parse(text.data(), text.data() + text.size(), &v, &errs);
  if (!ok)
    return Json::Value("<<PARSE ERROR>>");
  return v;
}

std::string mpCompact(const Json::Value& v) {
  Json::StreamWriterBuilder wb;
  wb["indentation"] = "";
  return Json::writeString(wb, v);
}

} // namespace

struct FeatureTest : JsonTest::TestCase {};

// ---------------------------------------------------------------- R1

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_basicExampleEquality) {
  Json::Value target = mpParse(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = mpParse(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == mpParse(R"({"a":"z","c":{"d":"e"}})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(!target["c"].isMember("f"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_basicExampleCompactOutput) {
  Json::Value target = mpParse(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = mpParse(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"z","c":{"d":"e"}})",
                               mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcSection3Example) {
  Json::Value target = mpParse(
      R"({"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"})");
  Json::Value patch = mpParse(
      R"({"title":"Hello!","phoneNumber":"+01-123-456-7890","author":{"familyName":null},"tags":["example"]})");
  const Json::Value patchCopy = patch;
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(
      R"({"author":{"givenName":"John"},"content":"This will be unchanged","phoneNumber":"+01-123-456-7890","tags":["example"],"title":"Hello!"})",
      mpCompact(target));
  // patch is not modified
  JSONTEST_ASSERT(patch == patchCopy);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_R2_R3_readmeSecondExample) {
  Json::Value a(Json::objectValue);
  a["x"] = 1;
  a.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT_STRING_EQUAL("\"bar\"", mpCompact(a));

  Json::Value b(Json::arrayValue);
  b.append(1);
  Json::Value p(Json::objectValue);
  p["a"] = "c";
  p["gone"] = Json::Value();
  b.applyMergePatch(p);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"c"})", mpCompact(b));

  Json::Value c(5);
  c.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT_STRING_EQUAL("{}", mpCompact(c));
}

// ---------------------------------------------------------------- R2

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_arrayPatchReplacesObject) {
  Json::Value target = mpParse(R"({"a":"c"})");
  Json::Value patch = mpParse(R"(["c"])");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target.isArray());
  JSONTEST_ASSERT(target == mpParse(R"(["c"])"));
  JSONTEST_ASSERT_STRING_EQUAL(R"(["c"])", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_nullPatchMakesTargetNull) {
  Json::Value target = mpParse(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value());
  JSONTEST_ASSERT(target.isNull());
  JSONTEST_ASSERT_EQUAL(Json::nullValue, target.type());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_scalarPatchesReplaceTarget) {
  Json::Value t1 = mpParse(R"({"a":"foo"})");
  t1.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT(t1.isString());
  JSONTEST_ASSERT_STRING_EQUAL("bar", t1.asString());

  Json::Value t2 = mpParse("[1,2]");
  t2.applyMergePatch(Json::Value(7));
  JSONTEST_ASSERT_EQUAL(Json::intValue, t2.type());
  JSONTEST_ASSERT_EQUAL(7, t2.asInt());

  Json::Value t3;
  t3.applyMergePatch(Json::Value(true));
  JSONTEST_ASSERT_EQUAL(Json::booleanValue, t3.type());
  JSONTEST_ASSERT(t3.asBool());

  Json::Value t4("str");
  t4.applyMergePatch(Json::Value(1.5));
  JSONTEST_ASSERT_EQUAL(Json::realValue, t4.type());
  JSONTEST_ASSERT_EQUAL(1.5, t4.asDouble());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_emptyArrayPatch) {
  Json::Value target = mpParse(R"({"a":{"b":1}})");
  target.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, target.type());
  JSONTEST_ASSERT_EQUAL(0u, target.size());

  Json::Value t2(3);
  t2.applyMergePatch(mpParse("[]"));
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, t2.type());
  JSONTEST_ASSERT_STRING_EQUAL("[]", mpCompact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_arrayPatchReplacesArrayAndNullTarget) {
  Json::Value t1 = mpParse("[1,2,3]");
  t1.applyMergePatch(mpParse(R"([null,{"a":null}])"));
  JSONTEST_ASSERT(t1 == mpParse(R"([null,{"a":null}])"));
  JSONTEST_ASSERT_STRING_EQUAL(R"([null,{"a":null}])", mpCompact(t1));

  Json::Value t2;
  t2.applyMergePatch(mpParse(R"(["x"])"));
  JSONTEST_ASSERT(t2 == mpParse(R"(["x"])"));
}

// ---------------------------------------------------------------- R3

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetBecomesObject) {
  Json::Value target = mpParse(R"(["a","b"])");
  target.applyMergePatch(mpParse(R"({"a":"c"})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(target == mpParse(R"({"a":"c"})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"c"})", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetNullMemberDropped) {
  Json::Value target = mpParse("[1,2]");
  target.applyMergePatch(mpParse(R"({"a":"b","c":null})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":"b"})"));
  JSONTEST_ASSERT(!target.isMember("c"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"b"})", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_scalarTargetNullOnlyPatch) {
  Json::Value target(5);
  target.applyMergePatch(mpParse(R"({"a":null})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target.type());
  JSONTEST_ASSERT_EQUAL(0u, target.size());
  JSONTEST_ASSERT(!target.isMember("a"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_emptyObjectPatchOnNonObjects) {
  const Json::Value emptyObj(Json::objectValue);

  Json::Value tNull;
  tNull.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tNull.type());
  JSONTEST_ASSERT(!tNull.isNull());
  JSONTEST_ASSERT_EQUAL(0u, tNull.size());

  Json::Value tInt(42);
  tInt.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tInt.type());
  JSONTEST_ASSERT_EQUAL(0u, tInt.size());

  Json::Value tStr("hello");
  tStr.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tStr.type());
  JSONTEST_ASSERT_EQUAL(0u, tStr.size());

  Json::Value tBool(false);
  tBool.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tBool.type());
  JSONTEST_ASSERT_EQUAL(0u, tBool.size());

  Json::Value tArr = mpParse("[1,2,3]");
  tArr.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tArr.type());
  JSONTEST_ASSERT_EQUAL(0u, tArr.size());
  JSONTEST_ASSERT_STRING_EQUAL("{}", mpCompact(tArr));

  Json::Value tEmptyArr(Json::arrayValue);
  tEmptyArr.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tEmptyArr.type());

  Json::Value tReal(2.5);
  tReal.applyMergePatch(emptyObj);
  JSONTEST_ASSERT_EQUAL(Json::objectValue, tReal.type());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_R5_nonObjectMemberBecomesObject) {
  Json::Value target = mpParse(R"({"a":"str","b":[1,2],"c":7})");
  target.applyMergePatch(
      mpParse(R"({"a":{"x":null,"y":1},"b":{"z":2},"c":{}})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"y":1},"b":{"z":2},"c":{}})"));
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target["c"].type());
}

// ---------------------------------------------------------------- R4

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_existingNullMemberKept) {
  Json::Value target = mpParse(R"({"e":null})");
  target.applyMergePatch(mpParse(R"({"a":1})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":1,"e":null})"));
  JSONTEST_ASSERT(target.isMember("e"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1,"e":null})", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullForMissingMemberIsNoop) {
  Json::Value target = mpParse(R"({"a":1})");
  target.applyMergePatch(mpParse(R"({"b":null})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":1})"));
  JSONTEST_ASSERT(!target.isMember("b"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_emptyObjectPatchKeepsObject) {
  Json::Value target = mpParse(R"({"a":"b"})");
  target.applyMergePatch(mpParse("{}"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":"b"})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"b"})", mpCompact(target));

  Json::Value nested = mpParse(R"({"a":{"b":[1,{"c":null}]},"d":null})");
  const Json::Value before = nested;
  nested.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(nested == before);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullRemovesExistingMemberOfAnyValue) {
  Json::Value target =
      mpParse(R"({"n":null,"o":{"x":1},"a":[1],"s":"v","k":true})");
  target.applyMergePatch(
      mpParse(R"({"n":null,"o":null,"a":null,"s":null,"q":null})"));
  JSONTEST_ASSERT(!target.isMember("n"));
  JSONTEST_ASSERT(!target.isMember("o"));
  JSONTEST_ASSERT(!target.isMember("a"));
  JSONTEST_ASSERT(!target.isMember("s"));
  JSONTEST_ASSERT(!target.isMember("q"));
  JSONTEST_ASSERT(target == mpParse(R"({"k":true})"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
}

// ---------------------------------------------------------------- R5

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_nestedNullsStrippedInNewObject) {
  Json::Value target(Json::objectValue);
  Json::Value patch = mpParse(R"({"a":{"bb":{"ccc":null}}})");
  const Json::Value patchCopy = patch;
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"bb":{}}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"bb":{}}})", mpCompact(target));
  JSONTEST_ASSERT(!target["a"]["bb"].isMember("ccc"));
  JSONTEST_ASSERT(patch == patchCopy);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_mergeIntoExistingNestedObject) {
  Json::Value target = mpParse(R"({"a":{"x":1}})");
  target.applyMergePatch(mpParse(R"({"a":{"y":{"z":null,"w":2}}})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"x":1,"y":{"w":2}}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"x":1,"y":{"w":2}}})",
                               mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_deepNestingFiftyLevels) {
  const int depth = 50;
  Json::Value target = mpParse(R"({"keep":1,"del":2,"chg":"old"})");
  Json::Value patch = mpParse(R"({"del":null,"chg":"new","add":{"q":null}})");
  Json::Value expected = mpParse(R"({"keep":1,"chg":"new","add":{}})");
  for (int i = 0; i < depth; ++i) {
    Json::Value t(Json::objectValue);
    t["n"] = target;
    t["side"] = i;
    target = t;
    Json::Value p(Json::objectValue);
    p["n"] = patch;
    patch = p;
    Json::Value e(Json::objectValue);
    e["n"] = expected;
    e["side"] = i;
    expected = e;
  }
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == expected);

  // Patch nested deeply into an empty target: nulls stripped at the bottom.
  Json::Value empty(Json::objectValue);
  empty.applyMergePatch(patch);
  Json::Value exp2 = mpParse(R"({"chg":"new","add":{}})");
  for (int i = 0; i < depth; ++i) {
    Json::Value e(Json::objectValue);
    e["n"] = exp2;
    exp2 = e;
  }
  JSONTEST_ASSERT(empty == exp2);
}

// ---------------------------------------------------------------- R6

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayReplacesArrayOfObjects) {
  Json::Value target = mpParse(R"({"a":[{"b":"c"}]})");
  target.applyMergePatch(mpParse(R"({"a":[1]})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":[1]})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[1]})", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayCopiedWithNullsInside) {
  Json::Value target(Json::objectValue);
  target.applyMergePatch(mpParse(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target["a"][0].isMember("b"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[{"b":null}]})", mpCompact(target));

  Json::Value t2 = mpParse(R"({"a":[1,2]})");
  t2.applyMergePatch(mpParse(R"({"a":[null,3,null]})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":[null,3,null]})"));
  JSONTEST_ASSERT_EQUAL(3u, t2["a"].size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_objectPatchReplacesArrayMember) {
  Json::Value target = mpParse(R"({"a":[1,2,3]})");
  target.applyMergePatch(mpParse(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT(target["a"].isObject());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"0":9}})", mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayNotMergedElementwise) {
  Json::Value target = mpParse(R"({"a":[{"x":1,"y":2},5,6]})");
  target.applyMergePatch(mpParse(R"({"a":[{"x":null}]})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":[{"x":null}]})"));
  JSONTEST_ASSERT_EQUAL(1u, target["a"].size());

  Json::Value t2 = mpParse(R"({"a":{"b":1}})");
  t2.applyMergePatch(mpParse(R"({"a":[]})"));
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, t2["a"].type());
  JSONTEST_ASSERT_EQUAL(0u, t2["a"].size());
}

// ---------------------------------------------------------------- R7

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_doubleReplacesInt) {
  Json::Value target = mpParse(R"({"n":1})");
  target.applyMergePatch(mpParse(R"({"n":2.5})"));
  JSONTEST_ASSERT(target["n"].isDouble());
  JSONTEST_ASSERT_EQUAL(Json::realValue, target["n"].type());
  JSONTEST_ASSERT_EQUAL(2.5, target["n"].asDouble());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_exactValueTypesPreserved) {
  Json::Value target = mpParse(R"({"u":1,"i":2.5,"b":"x","s":true})");
  Json::Value patch(Json::objectValue);
  patch["u"] = Json::Value(Json::UInt(5));
  patch["i"] = Json::Value(Json::Int(-3));
  patch["b"] = Json::Value(false);
  patch["s"] = Json::Value("text");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(Json::uintValue, target["u"].type());
  JSONTEST_ASSERT_EQUAL(5u, target["u"].asUInt());
  JSONTEST_ASSERT_EQUAL(Json::intValue, target["i"].type());
  JSONTEST_ASSERT_EQUAL(-3, target["i"].asInt());
  JSONTEST_ASSERT_EQUAL(Json::booleanValue, target["b"].type());
  JSONTEST_ASSERT(!target["b"].asBool());
  JSONTEST_ASSERT_EQUAL(Json::stringValue, target["s"].type());
  JSONTEST_ASSERT_STRING_EQUAL("text", target["s"].asString());
  JSONTEST_ASSERT(target == patch);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameRemoval) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[nulKey] = 2;
  JSONTEST_ASSERT_EQUAL(2u, target.size());
  Json::Value patch(Json::objectValue);
  patch[nulKey] = Json::Value();
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(!target.isMember(nulKey));
  JSONTEST_ASSERT(target.isMember("k"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target == mpParse(R"({"k":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameSetAndPrefixRemoval) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[nulKey] = 2;
  // Removing "k" must not touch "k\0x"; setting "k\0x" must not touch "k".
  Json::Value patch(Json::objectValue);
  patch["k"] = Json::Value();
  patch[nulKey] = Json::Value("v");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(!target.isMember("k"));
  JSONTEST_ASSERT(target.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT_STRING_EQUAL("v", target[nulKey].asString());

  // Adding a new NUL-containing name with an object value.
  Json::Value t2(Json::objectValue);
  t2["k"] = 1;
  Json::Value p2(Json::objectValue);
  Json::Value inner(Json::objectValue);
  inner[nulKey] = Json::Value();
  inner["z"] = 3;
  p2[nulKey] = inner;
  t2.applyMergePatch(p2);
  JSONTEST_ASSERT_EQUAL(2u, t2.size());
  JSONTEST_ASSERT_EQUAL(1, t2["k"].asInt());
  JSONTEST_ASSERT(t2[nulKey].isObject());
  JSONTEST_ASSERT_EQUAL(1u, t2[nulKey].size());
  JSONTEST_ASSERT(!t2[nulKey].isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(3, t2[nulKey]["z"].asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_emptyMemberName) {
  Json::Value target = mpParse(R"({"":1,"a":2})");
  target.applyMergePatch(mpParse(R"({"":null})"));
  JSONTEST_ASSERT(!target.isMember(""));
  JSONTEST_ASSERT(target == mpParse(R"({"a":2})"));

  Json::Value t2(Json::objectValue);
  t2.applyMergePatch(mpParse(R"({"":{"x":null,"y":1}})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"":{"y":1}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"":{"y":1}})", mpCompact(t2));
}

// ---------------------------------------------------------------- R8

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_selfPatch) {
  Json::Value v = mpParse(R"({"a":null,"b":{"c":null,"d":1}})");
  v.applyMergePatch(v);
  JSONTEST_ASSERT(v == mpParse(R"({"b":{"d":1}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"b":{"d":1}})", mpCompact(v));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_patchIsSubValueOfTarget) {
  Json::Value t = mpParse(R"({"x":{"y":1},"p":{"x":null}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT(t == mpParse(R"({"p":{"x":null}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"p":{"x":null}})", mpCompact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_nonObjectSubValuePatch) {
  Json::Value t = mpParse(R"({"a":[1,{"b":null}],"c":2})");
  t.applyMergePatch(t["a"]);
  JSONTEST_ASSERT(t == mpParse(R"([1,{"b":null}])"));

  Json::Value t2 = mpParse(R"({"a":"s"})");
  const Json::Value& sub = t2["a"];
  t2.applyMergePatch(sub);
  JSONTEST_ASSERT(t2 == Json::Value("s"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_nestedSubValueSameAsDeepCopy) {
  const char* text = R"({"a":{"a":{"b":1},"c":null},"d":{"e":null}})";
  Json::Value t = mpParse(text);
  Json::Value reference = mpParse(text);
  const Json::Value copyOfPatch = reference["a"];
  reference.applyMergePatch(copyOfPatch);
  t.applyMergePatch(t["a"]);
  JSONTEST_ASSERT(t == reference);
  JSONTEST_ASSERT(
      t == mpParse(R"({"a":{"a":{"b":1},"b":1,"c":null},"d":{"e":null}})"));

  // Patch {"a":null} lives inside the member it removes.
  Json::Value s = mpParse(R"({"a":{"b":{"a":null}},"k":1})");
  s.applyMergePatch(s["a"]["b"]);
  JSONTEST_ASSERT(s == mpParse(R"({"k":1})"));
}
