#include "jsontest.h"
#include <json/json.h>
#include <memory>
#include <string>

namespace {

Json::Value parseJson(const std::string& text) {
  Json::CharReaderBuilder rb;
  std::unique_ptr<Json::CharReader> reader(rb.newCharReader());
  Json::Value v;
  std::string errs;
  bool ok = reader->parse(text.data(), text.data() + text.size(), &v, &errs);
  if (!ok) {
    return Json::Value("<<PARSE ERROR in test fixture>>");
  }
  return v;
}

std::string compact(const Json::Value& v) {
  Json::StreamWriterBuilder wb;
  wb["indentation"] = "";
  return Json::writeString(wb, v);
}

} // namespace

struct FeatureTest : JsonTest::TestCase {
  // Applies `patchText` to `targetText` and checks the result equals
  // `expectedText` both with operator== and in compact text form.
  void checkMerge(const std::string& targetText, const std::string& patchText,
                  const std::string& expectedText) {
    Json::Value target = parseJson(targetText);
    Json::Value patch = parseJson(patchText);
    Json::Value expected = parseJson(expectedText);
    target.applyMergePatch(patch);
    JSONTEST_ASSERT(target == expected)
        << "target=" << targetText << " patch=" << patchText
        << " expected=" << compact(expected) << " actual=" << compact(target);
    JSONTEST_ASSERT_STRING_EQUAL(compact(expected), compact(target));
  }
};

// ---------------------------------------------------------------- R1

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_basicExampleEqualsExpected) {
  Json::Value target = parseJson(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = parseJson(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == parseJson(R"({"a":"z","c":{"d":"e"}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"z","c":{"d":"e"}})", compact(target));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(target["c"].isObject());
  JSONTEST_ASSERT(!target["c"].isMember("f"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcSection3Example) {
  Json::Value target = parseJson(
      R"({"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"})");
  Json::Value patch = parseJson(
      R"({"title":"Hello!","phoneNumber":"+01-123-456-7890","author":{"familyName":null},"tags":["example"]})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(
      R"({"author":{"givenName":"John"},"content":"This will be unchanged","phoneNumber":"+01-123-456-7890","tags":["example"],"title":"Hello!"})",
      compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_patchIsNotModified) {
  Json::Value target = parseJson(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = parseJson(R"({"a":"z","c":{"f":null},"n":{"x":null}})");
  const Json::Value patchCopy = patch;
  target.applyMergePatch(patch);
  JSONTEST_ASSERT(patch == patchCopy);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"z","c":{"f":null},"n":{"x":null}})",
                               compact(patch));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"z","c":{"d":"e"},"n":{}})",
                               compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_rfcAppendixATable) {
  checkMerge(R"({"a":"b"})", R"({"a":"c"})", R"({"a":"c"})");
  checkMerge(R"({"a":"b"})", R"({"b":"c"})", R"({"a":"b","b":"c"})");
  checkMerge(R"({"a":"b"})", R"({"a":null})", R"({})");
  checkMerge(R"({"a":"b","b":"c"})", R"({"a":null})", R"({"b":"c"})");
  checkMerge(R"({"a":["b"]})", R"({"a":"c"})", R"({"a":"c"})");
  checkMerge(R"({"a":"c"})", R"({"a":["b"]})", R"({"a":["b"]})");
  checkMerge(R"({"a":{"b":"c"}})", R"({"a":{"b":"d","c":null}})",
             R"({"a":{"b":"d"}})");
}

// ---------------------------------------------------------------- R2

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_arrayPatchReplacesObject) {
  Json::Value target = parseJson(R"({"a":"c"})");
  target.applyMergePatch(parseJson(R"(["c"])"));
  JSONTEST_ASSERT(target.isArray());
  JSONTEST_ASSERT(target == parseJson(R"(["c"])"));
  JSONTEST_ASSERT_STRING_EQUAL(R"(["c"])", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_nullPatchMakesTargetNull) {
  Json::Value target = parseJson(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value());
  JSONTEST_ASSERT(target.isNull());
  JSONTEST_ASSERT_EQUAL(Json::nullValue, target.type());

  Json::Value arr = parseJson(R"([1,{"x":2}])");
  arr.applyMergePatch(Json::Value());
  JSONTEST_ASSERT_EQUAL(Json::nullValue, arr.type());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_scalarPatchReplacesTarget) {
  Json::Value target = parseJson(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT(target.isString());
  JSONTEST_ASSERT_STRING_EQUAL("bar", target.asString());
  JSONTEST_ASSERT(target == Json::Value("bar"));
  JSONTEST_ASSERT_STRING_EQUAL("\"bar\"", compact(target));

  Json::Value arr = parseJson("[1,2]");
  arr.applyMergePatch(Json::Value(7));
  JSONTEST_ASSERT_EQUAL(Json::intValue, arr.type());
  JSONTEST_ASSERT_EQUAL(7, arr.asInt());
  JSONTEST_ASSERT(arr == Json::Value(7));

  Json::Value obj(Json::objectValue);
  obj["x"] = 1;
  obj.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT_STRING_EQUAL("\"bar\"", compact(obj));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_nonObjectPatchOnEveryTargetType) {
  Json::Value patches[] = {Json::Value(),
                           Json::Value(true),
                           Json::Value(false),
                           Json::Value(-3),
                           Json::Value(Json::UInt(4000000000u)),
                           Json::Value(1.25),
                           Json::Value(""),
                           Json::Value("s"),
                           Json::Value(Json::arrayValue),
                           parseJson(R"([null,{"a":null},[1]])")};
  for (const Json::Value& patch : patches) {
    Json::Value targets[] = {Json::Value(),
                             Json::Value(false),
                             Json::Value(12),
                             Json::Value(Json::UInt(5)),
                             Json::Value(0.5),
                             Json::Value("str"),
                             parseJson("[1,2,3]"),
                             Json::Value(Json::objectValue),
                             parseJson(R"({"a":{"b":1},"c":[2]})")};
    for (Json::Value& target : targets) {
      target.applyMergePatch(patch);
      JSONTEST_ASSERT(target == patch)
          << "patch=" << compact(patch) << " actual=" << compact(target);
      JSONTEST_ASSERT_EQUAL(patch.type(), target.type());
    }
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_emptyArrayPatch) {
  Json::Value target = parseJson(R"({"a":[1,2]})");
  target.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT(target.isArray());
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, target.type());
  JSONTEST_ASSERT_EQUAL(0u, target.size());
  JSONTEST_ASSERT_STRING_EQUAL("[]", compact(target));
}

// ---------------------------------------------------------------- R3

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetBecomesObject) {
  checkMerge(R"(["a","b"])", R"({"a":"c"})", R"({"a":"c"})");
  checkMerge("[1,2]", R"({"a":"b","c":null})", R"({"a":"b"})");
  Json::Value target = parseJson("[1,2]");
  target.applyMergePatch(parseJson(R"({"a":"b","c":null})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target.type());
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(!target.isMember("c"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_scalarTargetWithNullMemberPatch) {
  Json::Value target(5);
  target.applyMergePatch(parseJson(R"({"a":null})"));
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target.type());
  JSONTEST_ASSERT_EQUAL(0u, target.size());
  JSONTEST_ASSERT(!target.isMember("a"));
  JSONTEST_ASSERT_STRING_EQUAL("{}", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_nullTargetEmptyObjectPatch) {
  Json::Value target;
  target.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(!target.isNull());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target.type());
  JSONTEST_ASSERT_EQUAL(0u, target.size());
  JSONTEST_ASSERT_STRING_EQUAL("{}", compact(target));

  Json::Value c(5);
  c.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT_STRING_EQUAL("{}", compact(c));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_emptyObjectPatchOnEveryNonObject) {
  Json::Value targets[] = {Json::Value(),
                           Json::Value(true),
                           Json::Value(-1),
                           Json::Value(Json::UInt(9)),
                           Json::Value(3.5),
                           Json::Value("text"),
                           Json::Value(""),
                           Json::Value(Json::arrayValue),
                           parseJson(R"([1,{"a":2}])")};
  for (Json::Value& target : targets) {
    target.applyMergePatch(Json::Value(Json::objectValue));
    JSONTEST_ASSERT_EQUAL(Json::objectValue, target.type());
    JSONTEST_ASSERT_EQUAL(0u, target.size());
    JSONTEST_ASSERT(target == Json::Value(Json::objectValue));
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_nestedNonObjectMemberBecomesObject) {
  checkMerge(
      R"({"a":"str","b":[1,2],"c":7,"d":null,"e":true})",
      R"({"a":{"x":1},"b":{"y":null},"c":{},"d":{"z":[null]},"e":{"q":{"r":null}}})",
      R"({"a":{"x":1},"b":{},"c":{},"d":{"z":[null]},"e":{"q":{}}})");
}

// ---------------------------------------------------------------- R4

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_untouchedMembersKeptIncludingNull) {
  Json::Value target = parseJson(R"({"e":null})");
  target.applyMergePatch(parseJson(R"({"a":1})"));
  JSONTEST_ASSERT(target == parseJson(R"({"a":1,"e":null})"));
  JSONTEST_ASSERT(target.isMember("e"));
  JSONTEST_ASSERT(target["e"].isNull());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1,"e":null})", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullForMissingMemberIsNoop) {
  Json::Value target = parseJson(R"({"a":1})");
  target.applyMergePatch(parseJson(R"({"b":null})"));
  JSONTEST_ASSERT(!target.isMember("b"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target == parseJson(R"({"a":1})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1})", compact(target));
  // Combined with a real change, so the test is not satisfied by a no-op.
  checkMerge(R"({"a":1})", R"({"b":null,"c":2})", R"({"a":1,"c":2})");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_emptyObjectPatchLeavesObjectUnchanged) {
  Json::Value target = parseJson(R"({"a":"b"})");
  target.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(target == parseJson(R"({"a":"b"})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"b"})", compact(target));

  checkMerge(R"({"x":{"y":[1,null],"z":null},"w":2.5})", "{}",
             R"({"x":{"y":[1,null],"z":null},"w":2.5})");
  // A non-object target with an empty object patch must change.
  checkMerge("[1]", "{}", "{}");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullRemovesExistingMemberOfAnyValue) {
  Json::Value target =
      parseJson(R"({"n":null,"o":{"x":1},"a":[1],"s":"v","i":3,"keep":0})");
  target.applyMergePatch(
      parseJson(R"({"n":null,"o":null,"a":null,"s":null,"i":null})"));
  JSONTEST_ASSERT(!target.isMember("n"));
  JSONTEST_ASSERT(!target.isMember("o"));
  JSONTEST_ASSERT(!target.isMember("a"));
  JSONTEST_ASSERT(!target.isMember("s"));
  JSONTEST_ASSERT(!target.isMember("i"));
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"keep":0})", compact(target));
}

// ---------------------------------------------------------------- R5

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_nestedNullsDroppedInNewObjects) {
  Json::Value target(Json::objectValue);
  target.applyMergePatch(parseJson(R"({"a":{"bb":{"ccc":null}}})"));
  JSONTEST_ASSERT(target == parseJson(R"({"a":{"bb":{}}})"));
  JSONTEST_ASSERT(target["a"]["bb"].isObject());
  JSONTEST_ASSERT(!target["a"]["bb"].isMember("ccc"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"bb":{}}})", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_mergeIntoExistingObjectWithNewChild) {
  checkMerge(R"({"a":{"x":1}})", R"({"a":{"y":{"z":null,"w":2}}})",
             R"({"a":{"x":1,"y":{"w":2}}})");
  Json::Value target = parseJson(R"({"a":{"x":1}})");
  target.applyMergePatch(parseJson(R"({"a":{"y":{"z":null,"w":2}}})"));
  JSONTEST_ASSERT(target["a"].isMember("y"));
  JSONTEST_ASSERT(!target["a"]["y"].isMember("z"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_deepRecursiveMerge) {
  checkMerge(R"({"a":{"b":{"c":{"d":1,"e":2},"f":3},"g":4},"h":5})",
             R"({"a":{"b":{"c":{"d":null,"x":{"y":null,"z":0}},"f":null}}})",
             R"({"a":{"b":{"c":{"e":2,"x":{"z":0}}},"g":4},"h":5})");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_fiftyLevelsNesting) {
  const int depth = 50;
  Json::Value target(Json::objectValue);
  Json::Value patch(Json::objectValue);
  Json::Value expected(Json::objectValue);
  Json::Value* t = &target;
  Json::Value* p = &patch;
  Json::Value* e = &expected;
  for (int i = 0; i < depth; ++i) {
    (*t)["keep"] = i;
    (*t)["gone"] = i;
    (*p)["gone"] = Json::Value();
    (*p)["add"] = i * 2;
    (*e)["keep"] = i;
    (*e)["add"] = i * 2;
    t = &(*t)["n"];
    p = &(*p)["n"];
    e = &(*e)["n"];
    *t = Json::Value(Json::objectValue);
    *p = Json::Value(Json::objectValue);
    *e = Json::Value(Json::objectValue);
  }
  (*p)["leaf"] = "x";
  (*p)["nothing"] = Json::Value();
  (*e)["leaf"] = "x";

  target.applyMergePatch(patch);
  JSONTEST_ASSERT(target == expected);
  JSONTEST_ASSERT_STRING_EQUAL(compact(expected), compact(target));
}

// ---------------------------------------------------------------- R6

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayReplacedNotMerged) {
  checkMerge(R"({"a":[{"b":"c"}]})", R"({"a":[1]})", R"({"a":[1]})");
  checkMerge(R"({"a":[1,2,3]})", R"({"a":[9]})", R"({"a":[9]})");
  checkMerge(R"({"a":[{"x":1,"y":2}]})", R"({"a":[{"x":5}]})",
             R"({"a":[{"x":5}]})");
  checkMerge(R"({"a":[1,2]})", R"({"a":[]})", R"({"a":[]})");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayContentsCopiedExactly) {
  Json::Value target(Json::objectValue);
  target.applyMergePatch(parseJson(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target == parseJson(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(target["a"][0].isMember("b"));
  JSONTEST_ASSERT(target["a"][0]["b"].isNull());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[{"b":null}]})", compact(target));

  checkMerge(R"({"a":[1,2,3]})", R"({"a":[null,{"x":null,"y":[null]},null]})",
             R"({"a":[null,{"x":null,"y":[null]},null]})");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_objectPatchOverArrayMember) {
  Json::Value target = parseJson(R"({"a":[1,2,3]})");
  target.applyMergePatch(parseJson(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT(target["a"].isObject());
  JSONTEST_ASSERT(target == parseJson(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"0":9}})", compact(target));
  JSONTEST_ASSERT_EQUAL(1u, target["a"].size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_topLevelArrayPatchKeepsNulls) {
  Json::Value target = parseJson(R"({"a":1})");
  target.applyMergePatch(parseJson(R"([null,{"k":null}])"));
  JSONTEST_ASSERT_STRING_EQUAL(R"([null,{"k":null}])", compact(target));
}

// ---------------------------------------------------------------- R7

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_doubleReplacesInt) {
  Json::Value target = parseJson(R"({"n":1})");
  target.applyMergePatch(parseJson(R"({"n":2.5})"));
  JSONTEST_ASSERT(target["n"].isDouble());
  JSONTEST_ASSERT_EQUAL(Json::realValue, target["n"].type());
  JSONTEST_ASSERT_EQUAL(2.5, target["n"].asDouble());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_exactValueTypesPreserved) {
  Json::Value target =
      parseJson(R"({"u":1,"i":2,"d":3.5,"b":0,"s":5,"o":"x","a":"y"})");
  Json::Value patch(Json::objectValue);
  patch["u"] = Json::Value(Json::UInt(3));
  patch["i"] = Json::Value(Json::Int(-4));
  patch["d"] = Json::Value(7);
  patch["b"] = Json::Value(false);
  patch["s"] = Json::Value("5");
  patch["o"] = Json::Value(Json::objectValue);
  patch["a"] = Json::Value(Json::arrayValue);
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(Json::uintValue, target["u"].type());
  JSONTEST_ASSERT_EQUAL(3u, target["u"].asUInt());
  JSONTEST_ASSERT_EQUAL(Json::intValue, target["i"].type());
  JSONTEST_ASSERT_EQUAL(-4, target["i"].asInt());
  JSONTEST_ASSERT_EQUAL(Json::intValue, target["d"].type());
  JSONTEST_ASSERT_EQUAL(7, target["d"].asInt());
  JSONTEST_ASSERT_EQUAL(Json::booleanValue, target["b"].type());
  JSONTEST_ASSERT_EQUAL(false, target["b"].asBool());
  JSONTEST_ASSERT_EQUAL(Json::stringValue, target["s"].type());
  JSONTEST_ASSERT_STRING_EQUAL("5", target["s"].asString());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, target["o"].type());
  JSONTEST_ASSERT_EQUAL(0u, target["o"].size());
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, target["a"].type());
  JSONTEST_ASSERT_EQUAL(0u, target["a"].size());
  JSONTEST_ASSERT(target == patch);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameRemovedOnly) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[nulKey] = 2;
  JSONTEST_ASSERT_EQUAL(2u, target.size());
  Json::Value patch(Json::objectValue);
  patch[nulKey] = Json::Value();
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target.isMember("k"));
  JSONTEST_ASSERT(!target.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(1, target["k"].asInt());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"k":1})", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameKeptWhenPrefixRemoved) {
  const std::string nulKey("k\0x", 3);
  Json::Value target(Json::objectValue);
  target["k"] = 1;
  target[nulKey] = 2;
  Json::Value patch(Json::objectValue);
  patch["k"] = Json::Value();
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(!target.isMember("k"));
  JSONTEST_ASSERT(target.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(2, target[nulKey].asInt());

  // Non-null value for the NUL-containing name touches only that member.
  Json::Value t2(Json::objectValue);
  t2["k"] = 1;
  t2[nulKey] = 2;
  Json::Value p2(Json::objectValue);
  p2[nulKey] = "v";
  t2.applyMergePatch(p2);
  JSONTEST_ASSERT_EQUAL(2u, t2.size());
  JSONTEST_ASSERT_EQUAL(1, t2["k"].asInt());
  JSONTEST_ASSERT_STRING_EQUAL("v", t2[nulKey].asString());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_emptyMemberName) {
  checkMerge(R"({"":1,"a":2})", R"({"":{"x":null,"y":3}})",
             R"({"":{"y":3},"a":2})");
  checkMerge(R"({"":1,"a":2})", R"({"":null})", R"({"a":2})");
  Json::Value target = parseJson(R"({"a":2})");
  target.applyMergePatch(parseJson(R"({"":null,"b":1})"));
  JSONTEST_ASSERT(!target.isMember(""));
  JSONTEST_ASSERT_EQUAL(2u, target.size());
}

// ---------------------------------------------------------------- R8

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_selfPatch) {
  Json::Value v = parseJson(R"({"a":null,"b":{"c":null,"d":1}})");
  v.applyMergePatch(v);
  JSONTEST_ASSERT(v == parseJson(R"({"b":{"d":1}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"b":{"d":1}})", compact(v));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_patchIsSubValueOfTarget) {
  Json::Value t = parseJson(R"({"x":{"y":1},"p":{"x":null}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT(t == parseJson(R"({"p":{"x":null}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"p":{"x":null}})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValuePatchReplacingItsOwnHolder) {
  // The patch lives at t["p"] and its member "p" replaces t["p"].
  Json::Value t = parseJson(R"({"p":{"p":1,"q":2}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT(t == parseJson(R"({"p":1,"q":2})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"p":1,"q":2})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValuePatchMergedIntoItself) {
  // Deep copy of the patch is {"a":{"b":1}}; merging it into t gives
  // t["a"] = {"a":{"b":1},"b":1}. Members added to t["a"] during the
  // call must not be seen as patch members.
  Json::Value t = parseJson(R"({"a":{"a":{"b":1}}})");
  t.applyMergePatch(t["a"]);
  JSONTEST_ASSERT(t == parseJson(R"({"a":{"a":{"b":1},"b":1}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"a":{"b":1},"b":1}})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_selfPatchNonObjectAndObjectCases) {
  Json::Value obj = parseJson(R"({"a":[null],"b":{"c":{"d":null,"e":2}}})");
  obj.applyMergePatch(obj);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[null],"b":{"c":{"e":2}}})",
                               compact(obj));

  // Patch is an array nested inside the target: target becomes that array.
  Json::Value t = parseJson(R"({"list":[1,{"x":null}]})");
  t.applyMergePatch(t["list"]);
  JSONTEST_ASSERT_STRING_EQUAL(R"([1,{"x":null}])", compact(t));

  Json::Value arr = parseJson(R"([1,null,{"a":null}])");
  arr.applyMergePatch(arr);
  JSONTEST_ASSERT_STRING_EQUAL(R"([1,null,{"a":null}])", compact(arr));
}
