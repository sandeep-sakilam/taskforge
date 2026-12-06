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
  if (!ok) {
    // Make a parse failure in a test helper visible as a mismatch.
    return Json::Value("<<parse error: " + text + ">>");
  }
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

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcBasicExampleOperatorEqual) {
  Json::Value target = mpParse(R"({"a":"b","c":{"d":"e","f":"g"}})");
  const Json::Value patch = mpParse(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == mpParse(R"({"a":"z","c":{"d":"e"}})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(!target["c"].isMember("f"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcBasicExampleCompactOutput) {
  Json::Value target = mpParse(R"({"a":"b","c":{"d":"e","f":"g"}})");
  target.applyMergePatch(mpParse(R"({"a":"z","c":{"f":null}})"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":"z","c":{"d":"e"}})"),
                               mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcSection3ExampleOutput) {
  Json::Value target = mpParse(
      R"({"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"})");
  Json::Value patch = mpParse(
      R"({"title":"Hello!","phoneNumber":"+01-123-456-7890","author":{"familyName":null},"tags":["example"]})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(
      std::string(
          R"({"author":{"givenName":"John"},"content":"This will be unchanged","phoneNumber":"+01-123-456-7890","tags":["example"],"title":"Hello!"})"),
      mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_patchArgumentNotModified) {
  Json::Value target = mpParse(R"({"a":"b","c":{"d":"e","f":"g"}})");
  const Json::Value patch =
      mpParse(R"({"a":"z","c":{"f":null},"n":{"m":null}})");
  const Json::Value patchCopy = patch;
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(patch == patchCopy);
  JSONTEST_ASSERT(target == mpParse(R"({"a":"z","c":{"d":"e"},"n":{}})"));
}

// ---------------------------------------------------------------- R2

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_arrayPatchReplacesObject) {
  Json::Value target = mpParse(R"({"a":"c"})");
  target.applyMergePatch(mpParse(R"(["c"])"));
  JSONTEST_ASSERT(target.isArray());
  JSONTEST_ASSERT(target == mpParse(R"(["c"])"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"(["c"])"), mpCompact(target));

  // A subsequent object patch merges (not assigns) into the new value.
  target.applyMergePatch(mpParse(R"({"y":1,"z":null})"));
  JSONTEST_ASSERT(target == mpParse(R"({"y":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_nullPatchMakesTargetNull) {
  Json::Value target = mpParse(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value());
  JSONTEST_ASSERT(target.isNull());
  JSONTEST_ASSERT(target.type() == Json::nullValue);
  JSONTEST_ASSERT(target == Json::Value());

  // Null member of an object patch removes; a null patch replaces.
  Json::Value t2 = mpParse(R"({"a":{"b":1},"c":2})");
  t2.applyMergePatch(mpParse(R"({"a":null})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"c":2})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_stringPatchReplacesObject) {
  Json::Value target = mpParse(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT(target.isString());
  JSONTEST_ASSERT_STRING_EQUAL(std::string("bar"), target.asString());
  JSONTEST_ASSERT(target == Json::Value("bar"));

  // Documented example: object {"x":1} patched with "bar".
  Json::Value a(Json::objectValue);
  a["x"] = 1;
  a.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string("\"bar\""), mpCompact(a));

  // String member replaced inside an object, siblings kept.
  Json::Value b = mpParse(R"({"s":{"deep":1},"k":1})");
  b.applyMergePatch(mpParse(R"({"s":"flat","gone":null})"));
  JSONTEST_ASSERT(b == mpParse(R"({"s":"flat","k":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_intPatchReplacesArray) {
  Json::Value target = mpParse("[1,2]");
  target.applyMergePatch(Json::Value(7));
  JSONTEST_ASSERT(target.type() == Json::intValue);
  JSONTEST_ASSERT_EQUAL(7, target.asInt());
  JSONTEST_ASSERT(target == Json::Value(7));

  Json::Value t2 = mpParse(R"({"a":[1,2],"b":true})");
  t2.applyMergePatch(mpParse(R"({"a":7,"c":null})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":7,"b":true})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_scalarPatchesOnScalarTargets) {
  Json::Value t1("hello");
  t1.applyMergePatch(Json::Value(true));
  JSONTEST_ASSERT(t1.isBool());
  JSONTEST_ASSERT(t1 == Json::Value(true));

  Json::Value t2(true);
  t2.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT(t2.isArray());
  JSONTEST_ASSERT_EQUAL(0u, t2.size());
  JSONTEST_ASSERT(t2 == Json::Value(Json::arrayValue));

  Json::Value t3;
  t3.applyMergePatch(Json::Value(1.5));
  JSONTEST_ASSERT(t3.isDouble());
  JSONTEST_ASSERT(t3 == Json::Value(1.5));

  Json::Value t4(Json::objectValue);
  t4["k"] = "v";
  t4.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT(t4.isArray());
  JSONTEST_ASSERT_EQUAL(0u, t4.size());

  Json::Value t5(1.5);
  t5.applyMergePatch(mpParse(R"({"q":null,"r":"s"})"));
  JSONTEST_ASSERT(t5 == mpParse(R"({"r":"s"})"));
}

// ---------------------------------------------------------------- R3

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetBecomesObject) {
  Json::Value target = mpParse(R"(["a","b"])");
  target.applyMergePatch(mpParse(R"({"a":"c"})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(target == mpParse(R"({"a":"c"})"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":"c"})"), mpCompact(target));

  Json::Value t2 = mpParse(R"(["a","b"])");
  t2.applyMergePatch(mpParse(R"({"a":"c","n":{"m":null}})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":"c","n":{}})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetNullMemberDropped) {
  Json::Value target = mpParse("[1,2]");
  target.applyMergePatch(mpParse(R"({"a":"b","c":null})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(target == mpParse(R"({"a":"b"})"));
  JSONTEST_ASSERT(!target.isMember("c"));

  // Documented example.
  Json::Value b(Json::arrayValue);
  b.append(1);
  Json::Value p(Json::objectValue);
  p["a"] = "c";
  p["gone"] = Json::Value();
  b.applyMergePatch(p);
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":"c"})"), mpCompact(b));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_intTargetWithNullMemberBecomesEmpty) {
  Json::Value target(5);
  target.applyMergePatch(mpParse(R"({"a":null})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT_EQUAL(0u, target.size());
  JSONTEST_ASSERT(target == Json::Value(Json::objectValue));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_emptyObjectPatchOnNonObjects) {
  Json::Value t0;
  t0.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(t0.type() == Json::objectValue);
  JSONTEST_ASSERT(!t0.isNull());
  JSONTEST_ASSERT_EQUAL(0u, t0.size());

  Json::Value c(5);
  c.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(c.type() == Json::objectValue);
  JSONTEST_ASSERT_STRING_EQUAL(std::string("{}"), mpCompact(c));

  Json::Value s("str");
  s.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(s.type() == Json::objectValue);
  JSONTEST_ASSERT_EQUAL(0u, s.size());

  Json::Value b(false);
  b.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(b.type() == Json::objectValue);
  JSONTEST_ASSERT_EQUAL(0u, b.size());

  Json::Value a = mpParse("[1,2,3]");
  a.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(a.type() == Json::objectValue);
  JSONTEST_ASSERT_EQUAL(0u, a.size());

  // An object target is left unchanged by an empty object patch.
  Json::Value o = mpParse(R"({"k":1,"n":null})");
  o.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(o == mpParse(R"({"k":1,"n":null})"));
}

// ---------------------------------------------------------------- R4

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_untouchedMembersKeptIncludingNull) {
  Json::Value target = mpParse(R"({"e":null})");
  target.applyMergePatch(mpParse(R"({"a":1})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":1,"e":null})"));
  JSONTEST_ASSERT(target.isMember("e"));
  JSONTEST_ASSERT(target["e"].isNull());
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":1,"e":null})"),
                               mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullForMissingNameNotAdded) {
  Json::Value target = mpParse(R"({"a":1})");
  target.applyMergePatch(mpParse(R"({"b":null})"));
  JSONTEST_ASSERT(!target.isMember("b"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target == mpParse(R"({"a":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_emptyObjectPatchLeavesObject) {
  Json::Value target = mpParse(R"({"a":"b"})");
  target.applyMergePatch(mpParse("{}"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":"b"})"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":"b"})"), mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullRemovesExistingMemberOfAnyValue) {
  Json::Value target =
      mpParse(R"({"a":null,"b":1,"c":[1],"d":{"x":1},"keep":true})");
  target.applyMergePatch(mpParse(R"({"a":null,"b":null,"c":null,"d":null})"));
  JSONTEST_ASSERT(!target.isMember("a"));
  JSONTEST_ASSERT(!target.isMember("b"));
  JSONTEST_ASSERT(!target.isMember("c"));
  JSONTEST_ASSERT(!target.isMember("d"));
  JSONTEST_ASSERT(target == mpParse(R"({"keep":true})"));
}

// ---------------------------------------------------------------- R5

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_nestedNullsStrippedInNewObject) {
  Json::Value target(Json::objectValue);
  target.applyMergePatch(mpParse(R"({"a":{"bb":{"ccc":null}}})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"bb":{}}})"));
  JSONTEST_ASSERT(target["a"]["bb"].isObject());
  JSONTEST_ASSERT(!target["a"]["bb"].isMember("ccc"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":{"bb":{}}})"),
                               mpCompact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_nestedMergeIntoExistingObject) {
  Json::Value target = mpParse(R"({"a":{"x":1}})");
  target.applyMergePatch(mpParse(R"({"a":{"y":{"z":null,"w":2}}})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"x":1,"y":{"w":2}}})"));
  JSONTEST_ASSERT(!target["a"]["y"].isMember("z"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_objectPatchOverNonObjectMember) {
  Json::Value target = mpParse(R"({"a":"str","b":[1,2],"c":null,"d":3})");
  target.applyMergePatch(mpParse(
      R"({"a":{"p":null,"q":1},"b":{"r":null},"c":{"s":{"t":null}},"d":{}})"));
  JSONTEST_ASSERT(target ==
                  mpParse(R"({"a":{"q":1},"b":{},"c":{"s":{}},"d":{}})"));
  JSONTEST_ASSERT(target["b"].isObject());
  JSONTEST_ASSERT(target["d"].isObject());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_deepNesting50Levels) {
  // Target: 50 nested levels named "n" with "keep" and "drop" leaves.
  // Patch: same nesting, sets "drop" to null and adds "add".
  Json::Value target(Json::objectValue);
  Json::Value patch(Json::objectValue);
  Json::Value expected(Json::objectValue);
  Json::Value* t = &target;
  Json::Value* p = &patch;
  Json::Value* e = &expected;
  for (int i = 0; i < 50; ++i) {
    (*t)["keep"] = i;
    (*e)["keep"] = i;
    (*t)["drop"] = "x";
    (*p)["drop"] = Json::Value();
    (*p)["add"] = i * 2;
    (*e)["add"] = i * 2;
    t = &(*t)["n"];
    p = &(*p)["n"];
    e = &(*e)["n"];
    *t = Json::Value(Json::objectValue);
    *p = Json::Value(Json::objectValue);
    *e = Json::Value(Json::objectValue);
  }
  (*p)["leaf"] = Json::Value();
  (*p)["new"] = "y";
  (*e)["new"] = "y";
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == expected);
}

// ---------------------------------------------------------------- R6

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayReplacedWhole) {
  Json::Value target = mpParse(R"({"a":[{"b":"c"}]})");
  target.applyMergePatch(mpParse(R"({"a":[1]})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":[1]})"));
  JSONTEST_ASSERT_EQUAL(1u, target["a"].size());
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":[1]})"), mpCompact(target));

  Json::Value t2 = mpParse(R"({"a":[{"b":"c"},2,3],"z":0})");
  t2.applyMergePatch(mpParse(R"({"a":[{"d":1}]})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":[{"d":1}],"z":0})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayNullMembersKept) {
  Json::Value target(Json::objectValue);
  target.applyMergePatch(mpParse(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target == mpParse(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target["a"][0].isMember("b"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"a":[{"b":null}]})"),
                               mpCompact(target));

  Json::Value t2(Json::objectValue);
  t2["z"] = 0;
  t2.applyMergePatch(mpParse(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":[{"b":null}],"z":0})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_objectReplacesArrayMember) {
  Json::Value target = mpParse(R"({"a":[1,2,3]})");
  target.applyMergePatch(mpParse(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT(target["a"].isObject());
  JSONTEST_ASSERT(target == mpParse(R"({"a":{"0":9}})"));

  Json::Value t2 = mpParse(R"({"a":[1,2,3],"k":true})");
  t2.applyMergePatch(mpParse(R"({"a":{"0":9,"1":null}})"));
  JSONTEST_ASSERT(t2 == mpParse(R"({"a":{"0":9},"k":true})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayNullElementsAndLongerTarget) {
  Json::Value target = mpParse(R"({"a":[1,2,3,4],"b":{"c":1}})");
  target.applyMergePatch(mpParse(R"({"a":[null,{"x":null},[null]]})"));
  JSONTEST_ASSERT(target ==
                  mpParse(R"({"a":[null,{"x":null},[null]],"b":{"c":1}})"));
  JSONTEST_ASSERT_EQUAL(3u, target["a"].size());
  JSONTEST_ASSERT_STRING_EQUAL(
      std::string(R"({"a":[null,{"x":null},[null]],"b":{"c":1}})"),
      mpCompact(target));

  // Top-level empty array patch.
  Json::Value t2 = mpParse(R"({"a":1})");
  t2.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT(t2.isArray());
  JSONTEST_ASSERT_EQUAL(0u, t2.size());
}

// ---------------------------------------------------------------- R7

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_doubleReplacesInt) {
  Json::Value target = mpParse(R"({"n":1,"m":"x"})");
  target.applyMergePatch(mpParse(R"({"n":2.5})"));
  JSONTEST_ASSERT(target["n"].isDouble());
  JSONTEST_ASSERT(target["n"].type() == Json::realValue);
  JSONTEST_ASSERT_EQUAL(2.5, target["n"].asDouble());
  JSONTEST_ASSERT(target.isMember("m"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_exactTypesKept) {
  Json::Value target(Json::objectValue);
  target["u"] = 1;
  target["i"] = 2.0;
  target["s"] = 3;
  target["b"] = "true";
  target["other"] = "kept";
  Json::Value patch(Json::objectValue);
  patch["u"] = Json::Value(5u);
  patch["i"] = Json::Value(-4);
  patch["s"] = Json::Value("3");
  patch["b"] = Json::Value(true);
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target["u"].type() == Json::uintValue);
  JSONTEST_ASSERT_EQUAL(5u, target["u"].asUInt());
  JSONTEST_ASSERT(target["i"].type() == Json::intValue);
  JSONTEST_ASSERT_EQUAL(-4, target["i"].asInt());
  JSONTEST_ASSERT(target["s"].type() == Json::stringValue);
  JSONTEST_ASSERT_STRING_EQUAL(std::string("3"), target["s"].asString());
  JSONTEST_ASSERT(target["b"].type() == Json::booleanValue);
  JSONTEST_ASSERT(target["b"].asBool());
  JSONTEST_ASSERT_STRING_EQUAL(std::string("kept"),
                               target["other"].asString());
  JSONTEST_ASSERT_EQUAL(5u, target.size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameRemoval) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[nulKey] = 2;
  JSONTEST_ASSERT_EQUAL(2u, target.size());
  Json::Value patch(Json::objectValue);
  patch[nulKey] = Json::Value();
  JSONTEST_ASSERT_EQUAL(1u, patch.size());
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target.isMember("k"));
  JSONTEST_ASSERT(!target.isMember(nulKey));
  JSONTEST_ASSERT(target == mpParse(R"({"k":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulAndEmptyNamesSet) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[""] = "empty";
  Json::Value patch(Json::objectValue);
  patch[nulKey] = 7;
  patch[""] = Json::Value();
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(2u, target.size());
  JSONTEST_ASSERT(!target.isMember(""));
  JSONTEST_ASSERT(target.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(7, target[nulKey].asInt());
  JSONTEST_ASSERT_EQUAL(1, target["k"].asInt());

  Json::Value t2(Json::objectValue);
  t2["q"] = 1;
  Json::Value p2(Json::objectValue);
  p2[""] = 3;
  t2.applyMergePatch(p2);
  JSONTEST_ASSERT(t2.isMember(""));
  JSONTEST_ASSERT(t2.isMember("q"));
  JSONTEST_ASSERT_EQUAL(3, t2[""].asInt());
}

// ---------------------------------------------------------------- R8

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_selfPatch) {
  Json::Value v = mpParse(R"({"a":null,"b":{"c":null,"d":1}})");
  v.applyMergePatch(v);
  JSONTEST_ASSERT(v == mpParse(R"({"b":{"d":1}})"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"b":{"d":1}})"), mpCompact(v));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValuePatch) {
  Json::Value t = mpParse(R"({"x":{"y":1},"p":{"x":null}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT(t == mpParse(R"({"p":{"x":null}})"));
  JSONTEST_ASSERT_STRING_EQUAL(std::string(R"({"p":{"x":null}})"),
                               mpCompact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValueObjectPatchWithNulls) {
  Json::Value t =
      mpParse(R"({"a":{"b":{"c":null,"e":5},"a":1},"b":7,"c":2})");
  t.applyMergePatch(t["a"]["b"]);
  // Deep copy of the patch is {"c":null,"e":5}.
  JSONTEST_ASSERT(
      t == mpParse(R"({"a":{"b":{"c":null,"e":5},"a":1},"b":7,"e":5})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_aliasMatchesDeepCopy) {
  const char* doc =
      R"({"a":{"a":{"z":null,"k":1},"z":2},"z":null,"k":[null]})";
  Json::Value viaAlias = mpParse(doc);
  Json::Value viaCopy = mpParse(doc);
  const Json::Value copy = viaCopy["a"];
  viaCopy.applyMergePatch(copy);
  viaAlias.applyMergePatch(viaAlias["a"]);
  JSONTEST_ASSERT(viaAlias == viaCopy);
  // Deep copy of the patch: {"a":{"z":null,"k":1},"z":2}
  JSONTEST_ASSERT(viaAlias == mpParse(R"({"a":{"k":1},"z":2,"k":[null]})"));
}
