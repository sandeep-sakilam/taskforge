#include "jsontest.h"
#include <json/json.h>

#include <memory>
#include <string>
#include <vector>

namespace {

Json::Value parseJson(const std::string& text) {
  Json::CharReaderBuilder rb;
  std::unique_ptr<Json::CharReader> reader(rb.newCharReader());
  Json::Value v;
  std::string errs;
  bool ok = reader->parse(text.data(), text.data() + text.size(), &v, &errs);
  (void)ok;
  return v;
}

std::string compact(const Json::Value& v) {
  Json::StreamWriterBuilder wb;
  wb["indentation"] = "";
  return Json::writeString(wb, v);
}

} // namespace

struct FeatureTest : JsonTest::TestCase {};

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_nestedExampleOperatorEqual) {
  Json::Value target = parseJson(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = parseJson(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  Json::Value expected = parseJson(R"({"a":"z","c":{"d":"e"}})");
  JSONTEST_ASSERT(target == expected) << compact(target);
  JSONTEST_ASSERT(target.isObject());
  JSONTEST_ASSERT(target["c"].isObject());
  JSONTEST_ASSERT(!target["c"].isMember("f"));
  JSONTEST_ASSERT_EQUAL(1u, target["c"].size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_nestedExampleCompactOutput) {
  Json::Value target = parseJson(R"({"a":"b","c":{"d":"e","f":"g"}})");
  Json::Value patch = parseJson(R"({"a":"z","c":{"f":null}})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"z","c":{"d":"e"}})", compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_R4_R6_rfcSection3Example) {
  Json::Value target = parseJson(
      R"({"title":"Goodbye!","author":{"givenName":"John","familyName":"Doe"},"tags":["example","sample"],"content":"This will be unchanged"})");
  Json::Value patch = parseJson(
      R"({"title":"Hello!","phoneNumber":"+01-123-456-7890","author":{"familyName":null},"tags":["example"]})");
  target.applyMergePatch(patch);
  JSONTEST_ASSERT_STRING_EQUAL(
      R"({"author":{"givenName":"John"},"content":"This will be unchanged","phoneNumber":"+01-123-456-7890","tags":["example"],"title":"Hello!"})",
      compact(target));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_R2_R3_specExampleProgram) {
  Json::Value a(Json::objectValue);
  a["x"] = 1;
  a.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT_STRING_EQUAL("\"bar\"", compact(a));

  Json::Value b(Json::arrayValue);
  b.append(1);
  Json::Value p(Json::objectValue);
  p["a"] = "c";
  p["gone"] = Json::Value();
  b.applyMergePatch(p);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"c"})", compact(b));

  Json::Value c(5);
  c.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT_STRING_EQUAL("{}", compact(c));
  JSONTEST_ASSERT(c.isObject());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_R2_R3_R4_R5_R6_rfcAppendixATable) {
  struct Case {
    const char* target;
    const char* patch;
    const char* result;
  };
  const Case cases[] = {
      {R"({"a":"b"})", R"({"a":"c"})", R"({"a":"c"})"},
      {R"({"a":"b"})", R"({"b":"c"})", R"({"a":"b","b":"c"})"},
      {R"({"a":"b"})", R"({"a":null})", R"({})"},
      {R"({"a":"b","b":"c"})", R"({"a":null})", R"({"b":"c"})"},
      {R"({"a":["b"]})", R"({"a":"c"})", R"({"a":"c"})"},
      {R"({"a":"c"})", R"({"a":["b"]})", R"({"a":["b"]})"},
      {R"({"a":{"b":"c"}})", R"({"a":{"b":"d","c":null}})",
       R"({"a":{"b":"d"}})"},
      {R"({"a":[{"b":"c"}]})", R"({"a":[1]})", R"({"a":[1]})"},
      {R"(["a","b"])", R"(["c","d"])", R"(["c","d"])"},
      {R"({"a":"b"})", R"(["c"])", R"(["c"])"},
      {R"({"a":"foo"})", "null", "null"},
      {R"({"a":"foo"})", R"("bar")", R"("bar")"},
      {R"({"e":null})", R"({"a":1})", R"({"a":1,"e":null})"},
      {R"([1,2])", R"({"a":"b","c":null})", R"({"a":"b"})"},
      {R"({})", R"({"a":{"bb":{"ccc":null}}})", R"({"a":{"bb":{}}})"},
  };
  for (const Case& c : cases) {
    Json::Value target = parseJson(c.target);
    Json::Value patch = parseJson(c.patch);
    target.applyMergePatch(patch);
    Json::Value expected = parseJson(c.result);
    JSONTEST_ASSERT(target == expected)
        << c.target << " + " << c.patch << " -> " << compact(target);
    JSONTEST_ASSERT_STRING_EQUAL(compact(expected), compact(target));
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_arrayPatchReplacesObject) {
  Json::Value target = parseJson(R"({"a":"c"})");
  target.applyMergePatch(parseJson(R"(["c"])"));
  JSONTEST_ASSERT(target.isArray());
  JSONTEST_ASSERT_EQUAL(1u, target.size());
  JSONTEST_ASSERT(target == parseJson(R"(["c"])"));
  JSONTEST_ASSERT_STRING_EQUAL(R"(["c"])", compact(target));

  // same rule at member level: siblings are kept
  Json::Value t2 = parseJson(R"({"m":{"a":"c"},"k":1})");
  t2.applyMergePatch(parseJson(R"({"m":["c"]})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"k":1,"m":["c"]})", compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_nullPatchMakesTargetNull) {
  Json::Value target = parseJson(R"({"a":"foo"})");
  target.applyMergePatch(Json::Value());
  JSONTEST_ASSERT(target.isNull());
  JSONTEST_ASSERT_EQUAL(Json::nullValue, target.type());
  JSONTEST_ASSERT(target == Json::Value());

  Json::Value arr = parseJson("[1,2,3]");
  arr.applyMergePatch(Json::Value());
  JSONTEST_ASSERT_EQUAL(Json::nullValue, arr.type());

  // a null member, by contrast, removes rather than stores null
  Json::Value t3 = parseJson(R"({"a":"foo","k":1})");
  t3.applyMergePatch(parseJson(R"({"a":null})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"k":1})", compact(t3));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_scalarPatchesReplaceWithExactType) {
  Json::Value t1 = parseJson(R"({"a":"foo"})");
  t1.applyMergePatch(Json::Value("bar"));
  JSONTEST_ASSERT(t1.isString());
  JSONTEST_ASSERT_STRING_EQUAL("bar", t1.asString());

  Json::Value t2 = parseJson("[1,2]");
  t2.applyMergePatch(Json::Value(7));
  JSONTEST_ASSERT_EQUAL(Json::intValue, t2.type());
  JSONTEST_ASSERT_EQUAL(7, t2.asInt());

  Json::Value t3(Json::objectValue);
  t3["k"] = 1;
  t3.applyMergePatch(Json::Value(7u));
  JSONTEST_ASSERT_EQUAL(Json::uintValue, t3.type());
  JSONTEST_ASSERT_EQUAL(7u, t3.asUInt());

  Json::Value t4("text");
  t4.applyMergePatch(Json::Value(false));
  JSONTEST_ASSERT_EQUAL(Json::booleanValue, t4.type());
  JSONTEST_ASSERT_EQUAL(false, t4.asBool());

  Json::Value t5(true);
  t5.applyMergePatch(Json::Value(1.25));
  JSONTEST_ASSERT_EQUAL(Json::realValue, t5.type());
  JSONTEST_ASSERT_EQUAL(1.25, t5.asDouble());

  Json::Value t6 = parseJson(R"({"k":1,"v":{"deep":[1]}})");
  t6.applyMergePatch(parseJson(R"({"v":"bar"})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"k":1,"v":"bar"})", compact(t6));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_R6_emptyArrayAndArrayWithNullsReplace) {
  Json::Value t1 = parseJson(R"({"a":1})");
  t1.applyMergePatch(Json::Value(Json::arrayValue));
  JSONTEST_ASSERT_EQUAL(Json::arrayValue, t1.type());
  JSONTEST_ASSERT_EQUAL(0u, t1.size());

  Json::Value t2 = parseJson("[9,8,7,6]");
  Json::Value p = parseJson(R"([null,{"a":null},[null]])");
  t2.applyMergePatch(p);
  JSONTEST_ASSERT(t2 == p);
  JSONTEST_ASSERT_STRING_EQUAL(R"([null,{"a":null},[null]])", compact(t2));

  Json::Value t3 = parseJson(R"({"a":[1,2],"b":0})");
  t3.applyMergePatch(parseJson(R"({"a":[]})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[],"b":0})", compact(t3));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_arrayTargetBecomesObject) {
  Json::Value t1 = parseJson(R"(["a","b"])");
  t1.applyMergePatch(parseJson(R"({"a":"c"})"));
  JSONTEST_ASSERT(t1.isObject());
  JSONTEST_ASSERT(t1 == parseJson(R"({"a":"c"})"));

  Json::Value t2 = parseJson("[1,2]");
  t2.applyMergePatch(parseJson(R"({"a":"b","c":null})"));
  JSONTEST_ASSERT(t2.isObject());
  JSONTEST_ASSERT(!t2.isMember("c"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"b"})", compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_scalarTargetWithOnlyNullsBecomesEmpty) {
  Json::Value t(5);
  t.applyMergePatch(parseJson(R"({"a":null})"));
  JSONTEST_ASSERT(t.isObject());
  JSONTEST_ASSERT_EQUAL(Json::objectValue, t.type());
  JSONTEST_ASSERT_EQUAL(0u, t.size());
  JSONTEST_ASSERT(!t.isMember("a"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_emptyObjectPatchOnNullGivesObject) {
  Json::Value t;
  t.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT_EQUAL(Json::objectValue, t.type());
  JSONTEST_ASSERT(!t.isNull());
  JSONTEST_ASSERT_EQUAL(0u, t.size());
  JSONTEST_ASSERT_STRING_EQUAL("{}", compact(t));

  Json::Value t2;
  t2.applyMergePatch(parseJson(R"({"a":1,"b":null})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1})", compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_emptyObjectPatchOnEveryNonObjectType) {
  std::vector<Json::Value> targets;
  targets.push_back(Json::Value());
  targets.push_back(Json::Value(-3));
  targets.push_back(Json::Value(3u));
  targets.push_back(Json::Value(2.5));
  targets.push_back(Json::Value("str"));
  targets.push_back(Json::Value(true));
  targets.push_back(parseJson("[1,{\"a\":2}]"));
  targets.push_back(Json::Value(Json::arrayValue));
  for (Json::Value t : targets) {
    t.applyMergePatch(Json::Value(Json::objectValue));
    JSONTEST_ASSERT_EQUAL(Json::objectValue, t.type());
    JSONTEST_ASSERT_EQUAL(0u, t.size());
  }
  Json::Value s("s");
  s.applyMergePatch(parseJson(R"({"a":{"b":null},"c":true})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{},"c":true})", compact(s));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_untouchedMembersKeptIncludingNull) {
  Json::Value t = parseJson(R"({"e":null})");
  t.applyMergePatch(parseJson(R"({"a":1})"));
  JSONTEST_ASSERT(t == parseJson(R"({"a":1,"e":null})"));
  JSONTEST_ASSERT(t.isMember("e"));
  JSONTEST_ASSERT(t["e"].isNull());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1,"e":null})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullForAbsentNameNotCreated) {
  Json::Value t = parseJson(R"({"a":1})");
  t.applyMergePatch(parseJson(R"({"b":null})"));
  JSONTEST_ASSERT(!t.isMember("b"));
  JSONTEST_ASSERT_EQUAL(1u, t.size());
  JSONTEST_ASSERT(t == parseJson(R"({"a":1})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":1})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_emptyPatchLeavesObjectUnchanged) {
  Json::Value t = parseJson(R"({"a":"b"})");
  t.applyMergePatch(Json::Value(Json::objectValue));
  JSONTEST_ASSERT(t == parseJson(R"({"a":"b"})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":"b"})", compact(t));

  Json::Value nested = parseJson(R"({"x":{"y":[1,null],"z":null}})");
  Json::Value copy = nested;
  nested.applyMergePatch(parseJson("{}"));
  JSONTEST_ASSERT(nested == copy);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_nullRemovesExistingMemberEvenIfNull) {
  Json::Value t = parseJson(R"({"a":null,"b":1,"c":{"d":2}})");
  t.applyMergePatch(parseJson(R"({"a":null,"c":null})"));
  JSONTEST_ASSERT(!t.isMember("a"));
  JSONTEST_ASSERT(!t.isMember("c"));
  JSONTEST_ASSERT_EQUAL(1u, t.size());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"b":1})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_nestedNullsDroppedInNewObjects) {
  Json::Value t(Json::objectValue);
  Json::Value patch = parseJson(R"({"a":{"bb":{"ccc":null}}})");
  Json::Value patchCopy = patch;
  t.applyMergePatch(patch);
  JSONTEST_ASSERT(t == parseJson(R"({"a":{"bb":{}}})"));
  JSONTEST_ASSERT(t["a"]["bb"].isObject());
  JSONTEST_ASSERT(!t["a"]["bb"].isMember("ccc"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"bb":{}}})", compact(t));
  // patch is not modified
  JSONTEST_ASSERT(patch == patchCopy);
  JSONTEST_ASSERT(patch["a"]["bb"].isMember("ccc"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_mergeIntoExistingAndNewNested) {
  Json::Value t = parseJson(R"({"a":{"x":1}})");
  t.applyMergePatch(parseJson(R"({"a":{"y":{"z":null,"w":2}}})"));
  JSONTEST_ASSERT(t == parseJson(R"({"a":{"x":1,"y":{"w":2}}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"x":1,"y":{"w":2}}})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_objectPatchOverNonObjectMember) {
  Json::Value t = parseJson(R"({"a":[1,2],"b":"s","c":null,"d":3})");
  t.applyMergePatch(parseJson(
      R"({"a":{"k":null,"m":1},"b":{"n":null},"c":{"o":{"p":null}},"d":{}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"m":1},"b":{},"c":{"o":{}},"d":{}})",
                               compact(t));
  JSONTEST_ASSERT_EQUAL(Json::objectValue, t["d"].type());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_deepNestingFiftyLevels) {
  const int depth = 50;
  Json::Value target(Json::objectValue);
  Json::Value patch(Json::objectValue);
  {
    Json::Value* t = &target;
    Json::Value* p = &patch;
    for (int i = 0; i < depth; ++i) {
      (*t)["keep"] = i;
      (*p)["set"] = i;
      t = &(*t)["n"];
      p = &(*p)["n"];
    }
    (*t)["leafKeep"] = 1;
    (*t)["drop"] = 2;
    (*p)["drop"] = Json::Value();
    (*p)["add"] = parseJson(R"({"x":null,"y":[null]})");
  }
  target.applyMergePatch(patch);
  const Json::Value* t = &target;
  bool ok = true;
  for (int i = 0; i < depth; ++i) {
    if (!t->isObject() || (*t)["keep"] != Json::Value(i) ||
        (*t)["set"] != Json::Value(i) || t->size() != 3u) {
      ok = false;
      break;
    }
    t = &(*t)["n"];
  }
  JSONTEST_ASSERT(ok);
  if (ok) {
    JSONTEST_ASSERT_STRING_EQUAL(R"({"add":{"y":[null]},"leafKeep":1})",
                                 compact(*t));
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_arrayReplacesArrayNotMerged) {
  Json::Value t = parseJson(R"({"a":[{"b":"c"}]})");
  t.applyMergePatch(parseJson(R"({"a":[1]})"));
  JSONTEST_ASSERT(t == parseJson(R"({"a":[1]})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[1]})", compact(t));

  Json::Value t2 = parseJson(R"({"a":[1,2,3,4],"z":0})");
  t2.applyMergePatch(parseJson(R"({"a":[9]})"));
  JSONTEST_ASSERT_EQUAL(1u, t2["a"].size());
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[9],"z":0})", compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_nullsInsideArraysKept) {
  Json::Value t(Json::objectValue);
  t.applyMergePatch(parseJson(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(t == parseJson(R"({"a":[{"b":null}]})"));
  JSONTEST_ASSERT(t["a"][0].isMember("b"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[{"b":null}]})", compact(t));

  Json::Value t2 = parseJson(R"({"a":{"x":1},"k":true})");
  t2.applyMergePatch(parseJson(R"({"a":[null,{"c":{"d":null}},[]]})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":[null,{"c":{"d":null}},[]],"k":true})",
                               compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_objectPatchReplacesArrayMember) {
  Json::Value t = parseJson(R"({"a":[1,2,3]})");
  t.applyMergePatch(parseJson(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT(t["a"].isObject());
  JSONTEST_ASSERT_EQUAL(1u, t["a"].size());
  JSONTEST_ASSERT(t == parseJson(R"({"a":{"0":9}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"0":9}})", compact(t));

  Json::Value t2 = parseJson(R"({"a":[1,2,3],"s":1})");
  t2.applyMergePatch(parseJson(R"({"a":{"0":9,"1":null}})"));
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"0":9},"s":1})", compact(t2));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_doubleReplacesInt) {
  Json::Value t = parseJson(R"({"n":1,"m":2})");
  t.applyMergePatch(parseJson(R"({"n":2.5})"));
  JSONTEST_ASSERT(t["n"].isDouble());
  JSONTEST_ASSERT_EQUAL(Json::realValue, t["n"].type());
  JSONTEST_ASSERT_EQUAL(2.5, t["n"].asDouble());
  JSONTEST_ASSERT(t.isMember("m"));
  JSONTEST_ASSERT_EQUAL(2u, t.size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_exactTypesForMemberReplacement) {
  Json::Value t(Json::objectValue);
  t["i"] = 1.5;
  t["u"] = -4;
  t["s"] = 3;
  t["b"] = "x";
  t["keep"] = 0;
  Json::Value p(Json::objectValue);
  p["i"] = Json::Value(-2);
  p["u"] = Json::Value(5u);
  p["s"] = Json::Value("3");
  p["b"] = Json::Value(true);
  t.applyMergePatch(p);
  JSONTEST_ASSERT_EQUAL(Json::intValue, t["i"].type());
  JSONTEST_ASSERT_EQUAL(-2, t["i"].asInt());
  JSONTEST_ASSERT_EQUAL(Json::uintValue, t["u"].type());
  JSONTEST_ASSERT_EQUAL(5u, t["u"].asUInt());
  JSONTEST_ASSERT_EQUAL(Json::stringValue, t["s"].type());
  JSONTEST_ASSERT_STRING_EQUAL("3", t["s"].asString());
  JSONTEST_ASSERT_EQUAL(Json::booleanValue, t["b"].type());
  JSONTEST_ASSERT_EQUAL(true, t["b"].asBool());
  JSONTEST_ASSERT(t.isMember("keep"));
  JSONTEST_ASSERT_EQUAL(5u, t.size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_embeddedNulNameRemovedExactly) {
  const std::string nulKey("k\0x", 3);
  Json::Value t(Json::objectValue);
  t["k"] = 1;
  t[nulKey] = 2;
  JSONTEST_ASSERT_EQUAL(2u, t.size());
  Json::Value p(Json::objectValue);
  p[nulKey] = Json::Value();
  t.applyMergePatch(p);
  JSONTEST_ASSERT_EQUAL(1u, t.size());
  JSONTEST_ASSERT(t.isMember("k"));
  JSONTEST_ASSERT(!t.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(1, t["k"].asInt());
  JSONTEST_ASSERT(t == parseJson(R"({"k":1})"));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_prefixNameRemovalKeepsNulName) {
  const std::string nulKey("k\0x", 3);
  const std::string nulKey2("y\0z", 3);
  Json::Value t(Json::objectValue);
  t["k"] = 1;
  t[nulKey] = 2;
  t[""] = 3;
  Json::Value p(Json::objectValue);
  p["k"] = Json::Value();
  p[nulKey2] = 4;
  p[""] = "e";
  t.applyMergePatch(p);
  JSONTEST_ASSERT(!t.isMember("k"));
  JSONTEST_ASSERT(t.isMember(nulKey));
  JSONTEST_ASSERT_EQUAL(2, t[nulKey].asInt());
  JSONTEST_ASSERT(t.isMember(nulKey2));
  JSONTEST_ASSERT(!t.isMember("y"));
  JSONTEST_ASSERT_EQUAL(4, t[nulKey2].asInt());
  JSONTEST_ASSERT_STRING_EQUAL("e", t[""].asString());
  JSONTEST_ASSERT_EQUAL(3u, t.size());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_selfAliasing) {
  Json::Value v = parseJson(R"({"a":null,"b":{"c":null,"d":1}})");
  v.applyMergePatch(v);
  JSONTEST_ASSERT(v == parseJson(R"({"b":{"d":1}})")) << compact(v);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"b":{"d":1}})", compact(v));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValueAliasing) {
  Json::Value t = parseJson(R"({"x":{"y":1},"p":{"x":null}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT(t == parseJson(R"({"p":{"x":null}})")) << compact(t);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"p":{"x":null}})", compact(t));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_subValueAliasingRemovesItself) {
  Json::Value t = parseJson(R"({"p":{"p":null,"q":1,"r":{"s":null}}})");
  t.applyMergePatch(t["p"]);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"q":1,"r":{}})", compact(t));

  Json::Value u = parseJson(R"({"a":{"b":{"c":1}}})");
  u.applyMergePatch(u["a"]);
  JSONTEST_ASSERT_STRING_EQUAL(R"({"a":{"b":{"c":1}},"b":{"c":1}})",
                               compact(u));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R8_R2_nonObjectSubValueAliasing) {
  Json::Value t = parseJson(R"({"arr":[1,{"z":null}],"k":2})");
  t.applyMergePatch(t["arr"]);
  JSONTEST_ASSERT(t.isArray());
  JSONTEST_ASSERT_STRING_EQUAL(R"([1,{"z":null}])", compact(t));

  Json::Value u = parseJson(R"({"a":{"b":"leaf"}})");
  u.applyMergePatch(u["a"]["b"]);
  JSONTEST_ASSERT(u.isString());
  JSONTEST_ASSERT_STRING_EQUAL("leaf", u.asString());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_R3_noExceptionForAnyTypeCombination) {
  std::vector<Json::Value> values;
  values.push_back(Json::Value());
  values.push_back(Json::Value(-1));
  values.push_back(Json::Value(1u));
  values.push_back(Json::Value(0.5));
  values.push_back(Json::Value("s"));
  values.push_back(Json::Value(true));
  values.push_back(Json::Value(Json::arrayValue));
  values.push_back(parseJson(R"([null,1,{"a":null}])"));
  values.push_back(Json::Value(Json::objectValue));
  values.push_back(parseJson(R"({"a":null,"b":{"c":null,"d":[1]},"e":1})"));
  bool allObjectResultsClean = true;
  for (const Json::Value& target : values) {
    for (const Json::Value& patch : values) {
      Json::Value t = target;
      bool threw = false;
      try {
        t.applyMergePatch(patch);
      } catch (...) {
        threw = true;
      }
      JSONTEST_ASSERT(!threw);
      if (!patch.isObject()) {
        JSONTEST_ASSERT(t == patch);
        JSONTEST_ASSERT_EQUAL(patch.type(), t.type());
      } else {
        JSONTEST_ASSERT_EQUAL(Json::objectValue, t.type());
        if (patch.isMember("a") && t.isMember("a"))
          allObjectResultsClean = false;
      }
    }
  }
  JSONTEST_ASSERT(allObjectResultsClean);
}
