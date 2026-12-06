#include "jsontest.h"
#include <json/json.h>

#include <memory>
#include <sstream>
#include <string>
#include <vector>

struct FeatureTest : JsonTest::TestCase {};

namespace {

using SError = Json::CharReader::StructuredError;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// Parses with a CharReader created from the factory, exactly as a user would.
bool referenceParse(Json::CharReader::Factory const& factory,
                    const Json::String& doc, Json::Value* root,
                    Json::String* errs, std::vector<SError>* errors) {
  std::unique_ptr<Json::CharReader> reader(factory.newCharReader());
  bool ok = reader->parse(doc.data(), doc.data() + doc.size(), root, errs);
  *errors = reader->getStructuredErrors();
  return ok;
}

bool sameErrors(const std::vector<SError>& a, const std::vector<SError>& b) {
  if (a.size() != b.size())
    return false;
  for (size_t i = 0; i < a.size(); ++i) {
    if (a[i].offset_start != b[i].offset_start ||
        a[i].offset_limit != b[i].offset_limit ||
        a[i].message != b[i].message)
      return false;
  }
  return true;
}

// Returns true when parseStringOrThrow threw a JsonParseError.
bool captureParseError(Json::CharReader::Factory const& factory,
                       const Json::String& doc, Json::String* what,
                       std::vector<SError>* errors) {
  try {
    Json::parseStringOrThrow(factory, doc);
  } catch (const Json::JsonParseError& e) {
    *what = e.what();
    *errors = e.structuredErrors();
    return true;
  }
  return false;
}

// Probe reader machinery: lets the tests observe what parseStringOrThrow
// passes to the reader and whether the reader is released.
struct ProbeBoom {
  int code;
};

struct ProbeState {
  enum Mode { Succeed, Fail, ThrowRuntime, ThrowCustom };
  Mode mode = Succeed;
  bool factoryThrows = false;
  int created = 0;
  int destroyed = 0;
  int parseCalls = 0;
  bool rootWasNull = false;
  std::string received;
  Json::String errsText;
  std::vector<SError> errors;
};

class ProbeReader : public Json::CharReader {
  class ProbeImpl : public Impl {
  public:
    explicit ProbeImpl(ProbeState* s) : state_(s) {}
    bool parse(char const* beginDoc, char const* endDoc, Json::Value* root,
               Json::String* errs) override {
      ++state_->parseCalls;
      state_->received.assign(beginDoc,
                              static_cast<size_t>(endDoc - beginDoc));
      state_->rootWasNull = root->isNull();
      switch (state_->mode) {
      case ProbeState::Succeed:
        (*root)["probe"] = Json::Value(state_->received.data(),
                                       state_->received.data() +
                                           state_->received.size());
        if (errs)
          *errs = "";
        return true;
      case ProbeState::Fail:
        (*root)["partial"] = 1;
        if (errs)
          *errs = state_->errsText;
        return false;
      case ProbeState::ThrowRuntime:
        throw Json::RuntimeError("probe runtime failure");
      case ProbeState::ThrowCustom:
        throw ProbeBoom{7};
      }
      return false;
    }
    std::vector<SError> getStructuredErrors() const override {
      return state_->errors;
    }

  private:
    ProbeState* state_;
  };

public:
  explicit ProbeReader(ProbeState* s)
      : Json::CharReader(std::unique_ptr<Impl>(new ProbeImpl(s))), state_(s) {
    ++state_->created;
  }
  ~ProbeReader() override { ++state_->destroyed; }

private:
  ProbeState* state_;
};

struct ProbeFactory : Json::CharReader::Factory {
  explicit ProbeFactory(ProbeState* s) : state_(s) {}
  Json::CharReader* newCharReader() const override {
    if (state_->factoryThrows)
      throw ProbeBoom{42};
    return new ProbeReader(state_);
  }
  ProbeState* state_;
};

} // namespace

// ---------------------------------------------------------------------------
// R1: successful parse
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_parsesObjectExample) {
  Json::CharReaderBuilder b;
  bool threw = false;
  Json::Value v;
  try {
    v = Json::parseStringOrThrow(b, "{\"a\": [1, 2]}");
  } catch (...) {
    threw = true;
  }
  JSONTEST_ASSERT(!threw);
  JSONTEST_ASSERT(v.isObject());
  JSONTEST_ASSERT_EQUAL(1u, v.size());
  JSONTEST_ASSERT_EQUAL(2u, v["a"].size());
  JSONTEST_ASSERT_EQUAL(2, v["a"][1].asInt());
  JSONTEST_ASSERT_EQUAL(1, v["a"][0].asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_resultEqualsCharReaderParse) {
  Json::CharReaderBuilder b;
  const char* docs[] = {
      "[1, 2.5, -3, true, false, null, \"s\"]",
      "{\"x\": {\"y\": [\"\\u00e9\\n\", 1e3]}, \"z\": {}}",
      "  {\"k\" : 18446744073709551615 , \"n\": -9223372036854775808 }  ",
      "\"just a string\"",
      "[[], [[]], {\"a\": [ {}, {\"b\": null} ]}]",
      "3.25",
      "[1, 2, ]",
  };
  for (const char* d : docs) {
    Json::String doc(d);
    Json::Value expected;
    Json::String errs;
    std::vector<SError> errors;
    JSONTEST_ASSERT(referenceParse(b, doc, &expected, &errs, &errors)) << doc;
    Json::Value actual = Json::parseStringOrThrow(b, doc);
    JSONTEST_ASSERT(actual == expected) << doc;
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_embeddedNulInCommentsParsesWholeRange) {
  Json::CharReaderBuilder b;
  // The NUL sits inside a comment, so the reader must see the bytes after it
  // to find the end of the comment and the value.
  const Json::String doc1("/* a \0 b */ [1]", 15);
  Json::Value expected1;
  Json::String errs;
  std::vector<SError> errors;
  JSONTEST_ASSERT(referenceParse(b, doc1, &expected1, &errs, &errors));
  bool threw = false;
  Json::Value v1;
  try {
    v1 = Json::parseStringOrThrow(b, doc1);
  } catch (...) {
    threw = true;
  }
  JSONTEST_ASSERT(!threw);
  JSONTEST_ASSERT(v1.isArray());
  JSONTEST_ASSERT_EQUAL(1u, v1.size());
  JSONTEST_ASSERT_EQUAL(1, v1[0].asInt());
  JSONTEST_ASSERT(v1 == expected1);
  JSONTEST_ASSERT(v1.getComment(Json::commentBefore) ==
                  expected1.getComment(Json::commentBefore));

  const Json::String doc2("// c\0x\n[2]", 10);
  Json::Value expected2;
  JSONTEST_ASSERT(referenceParse(b, doc2, &expected2, &errs, &errors));
  threw = false;
  Json::Value v2;
  try {
    v2 = Json::parseStringOrThrow(b, doc2);
  } catch (...) {
    threw = true;
  }
  JSONTEST_ASSERT(!threw);
  JSONTEST_ASSERT(v2.isArray());
  JSONTEST_ASSERT_EQUAL(2, v2[0].asInt());
  JSONTEST_ASSERT(v2 == expected2);
  JSONTEST_ASSERT(v2.getComment(Json::commentBefore) ==
                  expected2.getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_wholeRangePassedAndReaderReleased) {
  ProbeState state;
  state.mode = ProbeState::Succeed;
  ProbeFactory factory(&state);
  const std::string doc("ab\0cd \0", 7);
  Json::Value v = Json::parseStringOrThrow(factory, doc);
  JSONTEST_ASSERT_EQUAL(1, state.created);
  JSONTEST_ASSERT_EQUAL(1, state.destroyed);
  JSONTEST_ASSERT_EQUAL(1, state.parseCalls);
  JSONTEST_ASSERT(state.rootWasNull);
  JSONTEST_ASSERT_EQUAL(7u, state.received.size());
  JSONTEST_ASSERT(state.received == doc);
  JSONTEST_ASSERT(v.isObject());
  JSONTEST_ASSERT(v["probe"].asString() == doc);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_commentsAttachedLikeCharReader) {
  Json::CharReaderBuilder b;
  const Json::String doc = "// leading\n{\n  \"a\" : 1 // after a\n}\n";
  Json::Value expected;
  Json::String errs;
  std::vector<SError> errors;
  JSONTEST_ASSERT(referenceParse(b, doc, &expected, &errs, &errors));
  Json::Value v = Json::parseStringOrThrow(b, doc);
  JSONTEST_ASSERT(v == expected);
  JSONTEST_ASSERT(v.hasComment(Json::commentBefore));
  JSONTEST_ASSERT_STRING_EQUAL(expected.getComment(Json::commentBefore),
                               v.getComment(Json::commentBefore));
  JSONTEST_ASSERT_STRING_EQUAL(expected.toStyledString(), v.toStyledString());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_trailingContentDefaultSucceeds) {
  Json::CharReaderBuilder b;
  Json::Value v = Json::parseStringOrThrow(b, "{} x");
  JSONTEST_ASSERT(v.isObject());
  JSONTEST_ASSERT_EQUAL(0u, v.size());
}

// ---------------------------------------------------------------------------
// R2: failure throws JsonParseError with text and structured errors
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_missingMemberNameWhatAndErrors) {
  Json::CharReaderBuilder b;
  bool caught = false;
  try {
    Json::parseStringOrThrow(b, "{ 1 : 2 }");
  } catch (const Json::JsonParseError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL(
        "* Line 1, Column 3\n  Missing '}' or object member name\n",
        std::string(e.what()));
    const std::vector<SError>& errs = e.structuredErrors();
    JSONTEST_ASSERT_EQUAL(1u, errs.size());
    if (errs.size() == 1) {
      JSONTEST_ASSERT_EQUAL(2, errs[0].offset_start);
      JSONTEST_ASSERT_EQUAL(3, errs[0].offset_limit);
      JSONTEST_ASSERT_STRING_EQUAL("Missing '}' or object member name",
                                   errs[0].message);
    }
  }
  JSONTEST_ASSERT(caught);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_failureMatchesCharReaderOutput) {
  Json::CharReaderBuilder b;
  const char* docs[] = {
      "{ \"property\" :: \"value\" }",
      "[1, 2",
      "{\"a\": 1,, }",
      "{ \"pr\xe4\xbd\x90\xe8\x97\xa4erty\" :: \"value\" }",
      "[1 2]",
      "{\"a\" : tru}",
  };
  for (const char* d : docs) {
    Json::String doc(d);
    Json::Value root;
    Json::String expectedWhat;
    std::vector<SError> expectedErrors;
    JSONTEST_ASSERT(
        !referenceParse(b, doc, &root, &expectedWhat, &expectedErrors))
        << doc;
    Json::String what;
    std::vector<SError> errors;
    JSONTEST_ASSERT(captureParseError(b, doc, &what, &errors)) << doc;
    JSONTEST_ASSERT_STRING_EQUAL(expectedWhat, what);
    JSONTEST_ASSERT(sameErrors(expectedErrors, errors)) << doc;
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_embeddedNulInStringMatchesReader) {
  Json::CharReaderBuilder b;
  const Json::String docs[] = {Json::String("[\"a\0b\"]", 7),
                               Json::String("{\"k\0ey\": 5}", 11)};
  for (const Json::String& doc : docs) {
    Json::Value root;
    Json::String expectedWhat;
    std::vector<SError> expectedErrors;
    JSONTEST_ASSERT(
        !referenceParse(b, doc, &root, &expectedWhat, &expectedErrors));
    Json::String what;
    std::vector<SError> errors;
    JSONTEST_ASSERT(captureParseError(b, doc, &what, &errors));
    JSONTEST_ASSERT_STRING_EQUAL(expectedWhat, what);
    JSONTEST_ASSERT(sameErrors(expectedErrors, errors));
    JSONTEST_ASSERT(errors.size() == 1 &&
                    errors[0].message == "Control character in string");
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_detailErrorIncludesSeeLine) {
  Json::CharReaderBuilder b;
  const Json::String doc = "{ \"property\" : \"v\\alue\" }";
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, doc, &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL("* Line 1, Column 16\n  Bad escape sequence in "
                               "string\nSee Line 1, Column 20 for detail.\n",
                               what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(15, errors[0].offset_start);
    JSONTEST_ASSERT_STRING_EQUAL("Bad escape sequence in string",
                                 errors[0].message);
  }
  Json::Value root;
  Json::String expectedWhat;
  std::vector<SError> expectedErrors;
  referenceParse(b, doc, &root, &expectedWhat, &expectedErrors);
  JSONTEST_ASSERT(sameErrors(expectedErrors, errors));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_R4_multipleErrorsKeptInOrder) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "{ 1 : 2 } x", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 3\n  Missing '}' or object member name\n"
      "* Line 1, Column 11\n  Extra non-whitespace after JSON value.\n",
      what);
  JSONTEST_ASSERT_EQUAL(2u, errors.size());
  if (errors.size() == 2) {
    JSONTEST_ASSERT_EQUAL(2, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(3, errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("Missing '}' or object member name",
                                 errors[0].message);
    JSONTEST_ASSERT_EQUAL(10, errors[1].offset_start);
    JSONTEST_ASSERT_EQUAL(11, errors[1].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("Extra non-whitespace after JSON value.",
                                 errors[1].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_probeFailurePassesTextAndErrors) {
  ProbeState state;
  state.mode = ProbeState::Fail;
  state.errsText = "custom formatted\ntext\n";
  state.errors = {{7, 11, "second-in-offset but first"}, {0, 0, "zero"},
                  {3, 5, "third"}};
  ProbeFactory factory(&state);
  bool caught = false;
  try {
    Json::parseStringOrThrow(factory, "whatever");
  } catch (const Json::JsonParseError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL("custom formatted\ntext\n",
                                 std::string(e.what()));
    JSONTEST_ASSERT(sameErrors(state.errors, e.structuredErrors()));
  }
  JSONTEST_ASSERT(caught);
  JSONTEST_ASSERT_EQUAL(1, state.created);
  JSONTEST_ASSERT_EQUAL(1, state.destroyed);
  JSONTEST_ASSERT_EQUAL(1, state.parseCalls);
  JSONTEST_ASSERT(state.rootWasNull);
  JSONTEST_ASSERT(state.received == "whatever");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_probeFailureWithEmptyTextStillThrows) {
  ProbeState state;
  state.mode = ProbeState::Fail;
  state.errsText = "";
  ProbeFactory factory(&state);
  bool caught = false;
  try {
    Json::parseStringOrThrow(factory, "[]");
  } catch (const Json::JsonParseError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL("", std::string(e.what()));
    JSONTEST_ASSERT(e.structuredErrors().empty());
  }
  JSONTEST_ASSERT(caught);
  JSONTEST_ASSERT_EQUAL(1, state.destroyed);
}

// ---------------------------------------------------------------------------
// R3: line / column numbering
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_lineAndColumnFollowNewlines) {
  Json::CharReaderBuilder b;
  bool caught = false;
  try {
    Json::parseStringOrThrow(b, "{\n  \"a\" 1\n}");
  } catch (const Json::JsonParseError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL(
        "* Line 2, Column 7\n  Missing ':' after object member name\n",
        std::string(e.what()));
    const std::vector<SError>& errs = e.structuredErrors();
    JSONTEST_ASSERT_EQUAL(1u, errs.size());
    if (errs.size() == 1) {
      JSONTEST_ASSERT_EQUAL(8, errs[0].offset_start);
      JSONTEST_ASSERT_EQUAL(9, errs[0].offset_limit);
      JSONTEST_ASSERT_STRING_EQUAL("Missing ':' after object member name",
                                   errs[0].message);
    }
  }
  JSONTEST_ASSERT(caught);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_crlfLineCounting) {
  Json::CharReaderBuilder b;
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(
      captureParseError(b, "{\r\n  \"a\" 1\r\n}", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 2, Column 7\n  Missing ':' after object member name\n", what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(9, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(10, errors[0].offset_limit);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_thirdLineColumn) {
  Json::CharReaderBuilder b;
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "[1,\n2,\n  x]", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 3, Column 3\n  Syntax error: value, object or array expected.\n",
      what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(9, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(10, errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL(
        "Syntax error: value, object or array expected.", errors[0].message);
  }
}

// ---------------------------------------------------------------------------
// R4: settings come from the factory
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_strictModeRejectsScalarRoot) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "123", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL("* Line 1, Column 1\n  A valid JSON document "
                               "must be either an array or an object value.\n",
                               what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(0, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(3, errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL(
        "A valid JSON document must be either an array or an object value.",
        errors[0].message);
  }

  Json::CharReaderBuilder def;
  Json::Value v = Json::parseStringOrThrow(def, "123");
  JSONTEST_ASSERT_EQUAL(123, v.asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_strictModeRejectsExtra) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "{} x", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 4\n  Extra non-whitespace after JSON value.\n", what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(3, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(4, errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("Extra non-whitespace after JSON value.",
                                 errors[0].message);
  }

  Json::CharReaderBuilder e;
  Json::CharReaderBuilder::ecma404Mode(&e.settings_);
  JSONTEST_ASSERT(captureParseError(e, "{} x", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 4\n  Extra non-whitespace after JSON value.\n", what);
  // ecma404Mode does not require an object/array root.
  Json::Value v = Json::parseStringOrThrow(e, "123");
  JSONTEST_ASSERT_EQUAL(123, v.asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_individualSettingsHonoured) {
  Json::CharReaderBuilder b;
  b.settings_["allowNumericKeys"] = true;
  Json::Value v = Json::parseStringOrThrow(b, "{ 1 : 2 }");
  JSONTEST_ASSERT(v.isObject());
  JSONTEST_ASSERT_EQUAL(1u, v.size());
  JSONTEST_ASSERT_EQUAL(2, v["1"].asInt());

  Json::CharReaderBuilder q;
  q.settings_["allowSingleQuotes"] = true;
  Json::Value v2 = Json::parseStringOrThrow(q, "{'a': 'b'}");
  JSONTEST_ASSERT_STRING_EQUAL("b", v2["a"].asString());

  Json::CharReaderBuilder s;
  Json::CharReaderBuilder::strictMode(&s.settings_);
  const Json::String dup = "{\"a\": 1, \"a\": 2}";
  Json::Value root;
  Json::String expectedWhat;
  std::vector<SError> expectedErrors;
  JSONTEST_ASSERT(!referenceParse(s, dup, &root, &expectedWhat,
                                  &expectedErrors));
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(s, dup, &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(expectedWhat, what);
  JSONTEST_ASSERT(sameErrors(expectedErrors, errors));
  JSONTEST_ASSERT(errors.size() == 1 &&
                  errors[0].message == "Duplicate key: 'a'");

  // Default builder accepts duplicates (last wins).
  Json::CharReaderBuilder def;
  Json::Value v3 = Json::parseStringOrThrow(def, dup);
  JSONTEST_ASSERT_EQUAL(2, v3["a"].asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_settingsReadOnEveryCall) {
  Json::CharReaderBuilder b;
  Json::Value v = Json::parseStringOrThrow(b, "123");
  JSONTEST_ASSERT_EQUAL(123, v.asInt());
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "123", &what, &errors));
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  b.settings_["strictRoot"] = false;
  Json::Value v2 = Json::parseStringOrThrow(b, "123");
  JSONTEST_ASSERT_EQUAL(123, v2.asInt());
  // Unknown keys are not validated by parseStringOrThrow.
  b.settings_["notARealKey"] = 17;
  Json::Value v3 = Json::parseStringOrThrow(b, "[5]");
  JSONTEST_ASSERT_EQUAL(5, v3[0].asInt());
}

// ---------------------------------------------------------------------------
// R5: empty document
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_emptyDocumentThrows) {
  Json::CharReaderBuilder b;
  bool caught = false;
  try {
    Json::parseStringOrThrow(b, "");
  } catch (const Json::JsonParseError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL(
        "* Line 1, Column 1\n  Syntax error: value, object or array expected.\n",
        std::string(e.what()));
    const std::vector<SError>& errs = e.structuredErrors();
    JSONTEST_ASSERT_EQUAL(1u, errs.size());
    if (errs.size() == 1) {
      JSONTEST_ASSERT_EQUAL(0, errs[0].offset_start);
      JSONTEST_ASSERT_EQUAL(0, errs[0].offset_limit);
      JSONTEST_ASSERT_STRING_EQUAL(
          "Syntax error: value, object or array expected.", errs[0].message);
    }
  }
  JSONTEST_ASSERT(caught);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_whitespaceOnlyThrows) {
  Json::CharReaderBuilder b;
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "  ", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 3\n  Syntax error: value, object or array expected.\n",
      what);
  JSONTEST_ASSERT_EQUAL(1u, errors.size());
  if (errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(2, errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL(
        "Syntax error: value, object or array expected.", errors[0].message);
  }

  JSONTEST_ASSERT(captureParseError(b, "\n\n", &what, &errors));
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 3, Column 1\n  Syntax error: value, object or array expected.\n",
      what);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_strictEmptyAndLeadingNulMatchReader) {
  const char* modes[] = {"default", "strict"};
  for (const char* mode : modes) {
    Json::CharReaderBuilder b;
    if (Json::String(mode) == "strict")
      Json::CharReaderBuilder::strictMode(&b.settings_);
    const Json::String docs[] = {Json::String(""), Json::String("\0{}", 3),
                                 Json::String(" \0[1]", 5)};
    for (const Json::String& doc : docs) {
      Json::Value root;
      Json::String expectedWhat;
      std::vector<SError> expectedErrors;
      JSONTEST_ASSERT(
          !referenceParse(b, doc, &root, &expectedWhat, &expectedErrors))
          << mode;
      Json::String what;
      std::vector<SError> errors;
      JSONTEST_ASSERT(captureParseError(b, doc, &what, &errors)) << mode;
      JSONTEST_ASSERT_STRING_EQUAL(expectedWhat, what);
      JSONTEST_ASSERT(sameErrors(expectedErrors, errors)) << mode;
    }
  }
}

// ---------------------------------------------------------------------------
// R6: exception hierarchy and pass-through of other exceptions
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_catchableAsBaseClasses) {
  Json::CharReaderBuilder b;
  const std::string expected =
      "* Line 1, Column 3\n  Missing '}' or object member name\n";
  bool c1 = false, c2 = false, c3 = false;
  try {
    Json::parseStringOrThrow(b, "{ 1 : 2 }");
  } catch (const Json::RuntimeError& e) {
    c1 = true;
    JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
    JSONTEST_ASSERT(dynamic_cast<const Json::JsonParseError*>(&e) != nullptr);
  }
  try {
    Json::parseStringOrThrow(b, "{ 1 : 2 }");
  } catch (const Json::Exception& e) {
    c2 = true;
    JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
    JSONTEST_ASSERT(dynamic_cast<const Json::JsonParseError*>(&e) != nullptr);
  }
  try {
    Json::parseStringOrThrow(b, "{ 1 : 2 }");
  } catch (const std::exception& e) {
    c3 = true;
    JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
    const Json::JsonParseError* p =
        dynamic_cast<const Json::JsonParseError*>(&e);
    JSONTEST_ASSERT(p != nullptr);
    if (p)
      JSONTEST_ASSERT_EQUAL(1u, p->structuredErrors().size());
  }
  JSONTEST_ASSERT(c1);
  JSONTEST_ASSERT(c2);
  JSONTEST_ASSERT(c3);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_stackLimitPassesThrough) {
  Json::CharReaderBuilder b;
  b.settings_["stackLimit"] = 1;
  bool caught = false;
  bool wrapped = false;
  try {
    Json::parseStringOrThrow(b, "[[[1]]]");
  } catch (const Json::JsonParseError&) {
    wrapped = true;
  } catch (const Json::RuntimeError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL("Exceeded stackLimit in readValue().",
                                 std::string(e.what()));
    JSONTEST_ASSERT(dynamic_cast<const Json::JsonParseError*>(&e) == nullptr);
  }
  JSONTEST_ASSERT(caught);
  JSONTEST_ASSERT(!wrapped);
  // A shallow document still parses with the same builder.
  b.settings_["stackLimit"] = 3;
  Json::Value v = Json::parseStringOrThrow(b, "[[1]]");
  JSONTEST_ASSERT_EQUAL(1, v[0][0].asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_factoryExceptionPassesThrough) {
  ProbeState state;
  state.factoryThrows = true;
  ProbeFactory factory(&state);
  int code = 0;
  bool other = false;
  try {
    Json::parseStringOrThrow(factory, "[]");
  } catch (const ProbeBoom& boom) {
    code = boom.code;
  } catch (...) {
    other = true;
  }
  JSONTEST_ASSERT_EQUAL(42, code);
  JSONTEST_ASSERT(!other);
  JSONTEST_ASSERT_EQUAL(0, state.created);
  JSONTEST_ASSERT_EQUAL(0, state.parseCalls);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_readerExceptionPassesThroughReleased) {
  {
    ProbeState state;
    state.mode = ProbeState::ThrowRuntime;
    ProbeFactory factory(&state);
    bool caught = false;
    bool wrapped = false;
    try {
      Json::parseStringOrThrow(factory, "[]");
    } catch (const Json::JsonParseError&) {
      wrapped = true;
    } catch (const Json::RuntimeError& e) {
      caught = true;
      JSONTEST_ASSERT_STRING_EQUAL("probe runtime failure",
                                   std::string(e.what()));
    }
    JSONTEST_ASSERT(caught);
    JSONTEST_ASSERT(!wrapped);
    JSONTEST_ASSERT_EQUAL(1, state.created);
    JSONTEST_ASSERT_EQUAL(1, state.destroyed);
  }
  {
    ProbeState state;
    state.mode = ProbeState::ThrowCustom;
    ProbeFactory factory(&state);
    int code = 0;
    bool other = false;
    try {
      Json::parseStringOrThrow(factory, "[]");
    } catch (const ProbeBoom& boom) {
      code = boom.code;
    } catch (...) {
      other = true;
    }
    JSONTEST_ASSERT_EQUAL(7, code);
    JSONTEST_ASSERT(!other);
    JSONTEST_ASSERT_EQUAL(1, state.created);
    JSONTEST_ASSERT_EQUAL(1, state.destroyed);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_streamOperatorStaysPlainRuntimeError) {
  Json::CharReaderBuilder b;
  Json::String what;
  std::vector<SError> errors;
  JSONTEST_ASSERT(captureParseError(b, "{ 1 : 2 }", &what, &errors));

  std::istringstream iss("{ 1 : 2 }");
  Json::Value root;
  bool caught = false;
  bool isParseError = false;
  try {
    iss >> root;
  } catch (const Json::RuntimeError& e) {
    caught = true;
    isParseError = dynamic_cast<const Json::JsonParseError*>(&e) != nullptr;
    JSONTEST_ASSERT_STRING_EQUAL(what, std::string(e.what()));
  }
  JSONTEST_ASSERT(caught);
  JSONTEST_ASSERT(!isParseError);
}

// ---------------------------------------------------------------------------
// R7: direct construction
// ---------------------------------------------------------------------------

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_directConstruction) {
  Json::JsonParseError e("boom", {{1, 2, "m"}});
  JSONTEST_ASSERT_STRING_EQUAL("boom", std::string(e.what()));
  JSONTEST_ASSERT_EQUAL(1u, e.structuredErrors().size());
  if (e.structuredErrors().size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, e.structuredErrors()[0].offset_start);
    JSONTEST_ASSERT_EQUAL(2, e.structuredErrors()[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("m", e.structuredErrors()[0].message);
  }
  const Json::RuntimeError& asRuntime = e;
  JSONTEST_ASSERT_STRING_EQUAL("boom", std::string(asRuntime.what()));
  const std::exception& asStd = e;
  JSONTEST_ASSERT_STRING_EQUAL("boom", std::string(asStd.what()));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_emptyMessageAndErrors) {
  Json::JsonParseError e2("", {});
  JSONTEST_ASSERT_STRING_EQUAL("", std::string(e2.what()));
  JSONTEST_ASSERT(e2.structuredErrors().empty());

  Json::JsonParseError e3("only text", {});
  JSONTEST_ASSERT_STRING_EQUAL("only text", std::string(e3.what()));
  JSONTEST_ASSERT(e3.structuredErrors().empty());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_emptyMessageKeepsErrors) {
  Json::JsonParseError e("", {{4, 9, "first"}, {0, 1, "second"}});
  JSONTEST_ASSERT_STRING_EQUAL("", std::string(e.what()));
  const std::vector<SError>& errs = e.structuredErrors();
  JSONTEST_ASSERT_EQUAL(2u, errs.size());
  if (errs.size() == 2) {
    JSONTEST_ASSERT_EQUAL(4, errs[0].offset_start);
    JSONTEST_ASSERT_EQUAL(9, errs[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("first", errs[0].message);
    JSONTEST_ASSERT_EQUAL(0, errs[1].offset_start);
    JSONTEST_ASSERT_EQUAL(1, errs[1].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("second", errs[1].message);
  }

  std::vector<SError> lv;
  lv.push_back(SError{100, 50, ""});
  Json::JsonParseError e4("", lv);
  JSONTEST_ASSERT_EQUAL(1u, e4.structuredErrors().size());
  if (e4.structuredErrors().size() == 1) {
    JSONTEST_ASSERT_EQUAL(100, e4.structuredErrors()[0].offset_start);
    JSONTEST_ASSERT_EQUAL(50, e4.structuredErrors()[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("", e4.structuredErrors()[0].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_copyAndThrowPreserveData) {
  std::vector<SError> errs = {{3, 4, "a"}, {5, 6, "b"}, {1, 2, "c"}};
  Json::JsonParseError original("multi\nline\n", errs);
  Json::JsonParseError copy(original);
  JSONTEST_ASSERT_STRING_EQUAL("multi\nline\n", std::string(copy.what()));
  JSONTEST_ASSERT(sameErrors(errs, copy.structuredErrors()));
  JSONTEST_ASSERT(sameErrors(errs, original.structuredErrors()));

  bool caught = false;
  try {
    throw Json::JsonParseError("thrown", errs);
  } catch (const Json::RuntimeError& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL("thrown", std::string(e.what()));
    const Json::JsonParseError* p =
        dynamic_cast<const Json::JsonParseError*>(&e);
    JSONTEST_ASSERT(p != nullptr);
    if (p)
      JSONTEST_ASSERT(sameErrors(errs, p->structuredErrors()));
  }
  JSONTEST_ASSERT(caught);
}
