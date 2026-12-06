#include "jsontest.h"
#include <json/json.h>

#include <cstddef>
#include <exception>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace {

using SError = Json::CharReader::StructuredError;
using SErrors = std::vector<SError>;

// ---------------------------------------------------------------------------
// Instrumented reader / factory used to observe how parseStringOrThrow drives
// the CharReader it obtains from the factory.
// ---------------------------------------------------------------------------
struct FakeState {
  int created = 0;
  int destroyed = 0;
  int parseCalls = 0;
  bool rootWasNull = false;
  std::string seenDoc;
  std::ptrdiff_t seenSize = -1;
};

FakeState g_fake;

void resetFake() { g_fake = FakeState(); }

struct MyFactoryError : std::exception {
  const char* what() const noexcept override { return "my factory error"; }
};

struct MyReaderError : std::exception {
  const char* what() const noexcept override { return "my reader error"; }
};

struct FakeConfig {
  bool ok = true;
  Json::Value result;
  std::string errs;
  SErrors structured;
  int throwKind = 0; // 0 none, 1 MyReaderError, 2 Json::RuntimeError
};

class FakeReader : public Json::CharReader {
public:
  explicit FakeReader(FakeConfig const& cfg)
      : Json::CharReader(std::unique_ptr<Impl>(new FakeImpl(cfg))) {
    ++g_fake.created;
  }
  ~FakeReader() override { ++g_fake.destroyed; }

private:
  class FakeImpl : public Impl {
  public:
    explicit FakeImpl(FakeConfig const& cfg) : cfg_(cfg) {}
    bool parse(char const* beginDoc, char const* endDoc, Json::Value* root,
               Json::String* errs) override {
      ++g_fake.parseCalls;
      parsed_ = true;
      g_fake.seenSize = endDoc - beginDoc;
      g_fake.seenDoc.assign(beginDoc, endDoc);
      g_fake.rootWasNull = root != nullptr && root->isNull();
      if (cfg_.throwKind == 1)
        throw MyReaderError();
      if (cfg_.throwKind == 2)
        throw Json::RuntimeError("fake runtime error");
      if (cfg_.ok) {
        if (root)
          *root = cfg_.result;
      }
      if (errs)
        *errs = cfg_.errs;
      return cfg_.ok;
    }
    SErrors getStructuredErrors() const override {
      if (!parsed_) {
        SErrors bogus;
        SError e;
        e.offset_start = 99;
        e.offset_limit = 99;
        e.message = "not parsed yet";
        bogus.push_back(e);
        return bogus;
      }
      return cfg_.structured;
    }

  private:
    FakeConfig cfg_;
    bool parsed_ = false;
  };
};

class FakeFactory : public Json::CharReader::Factory {
public:
  FakeConfig cfg;
  bool throwOnNew = false;
  mutable int calls = 0;
  Json::CharReader* newCharReader() const override {
    ++calls;
    if (throwOnNew)
      throw MyFactoryError();
    return new FakeReader(cfg);
  }
};

SError makeErr(std::ptrdiff_t s, std::ptrdiff_t l, std::string const& m) {
  SError e;
  e.offset_start = s;
  e.offset_limit = l;
  e.message = m;
  return e;
}

// ---------------------------------------------------------------------------
// Outcome of a parseStringOrThrow call.
// ---------------------------------------------------------------------------
struct Outcome {
  bool returned = false;
  bool threwParseError = false;
  bool threwOther = false;
  std::string what;
  SErrors errors;
  Json::Value value;
};

Outcome runParse(Json::CharReader::Factory const& f, std::string const& doc) {
  Outcome o;
  try {
    o.value = Json::parseStringOrThrow(f, doc);
    o.returned = true;
  } catch (Json::JsonParseError const& e) {
    o.threwParseError = true;
    o.what = e.what();
    o.errors = e.structuredErrors();
  } catch (std::exception const& e) {
    o.threwOther = true;
    o.what = e.what();
  } catch (...) {
    o.threwOther = true;
  }
  return o;
}

struct Direct {
  bool ok = false;
  Json::Value root;
  std::string errs;
  SErrors errors;
};

Direct directParse(Json::CharReader::Factory const& f, std::string const& doc) {
  Direct d;
  std::unique_ptr<Json::CharReader> reader(f.newCharReader());
  d.ok = reader->parse(doc.data(), doc.data() + doc.size(), &d.root, &d.errs);
  d.errors = reader->getStructuredErrors();
  return d;
}

} // namespace

struct FeatureTest : JsonTest::TestCase {
  void checkErrors(SErrors const& expected, SErrors const& actual) {
    JSONTEST_ASSERT_EQUAL(expected.size(), actual.size());
    size_t n = expected.size() < actual.size() ? expected.size() : actual.size();
    for (size_t i = 0; i < n; ++i) {
      JSONTEST_ASSERT_EQUAL(expected[i].offset_start, actual[i].offset_start)
          << i;
      JSONTEST_ASSERT_EQUAL(expected[i].offset_limit, actual[i].offset_limit)
          << i;
      JSONTEST_ASSERT_STRING_EQUAL(expected[i].message, actual[i].message);
    }
  }

  void checkSameAsDirect(Json::CharReader::Factory const& f,
                         std::string const& doc) {
    Direct d = directParse(f, doc);
    JSONTEST_ASSERT(d.ok) << doc;
    Outcome o = runParse(f, doc);
    JSONTEST_ASSERT(o.returned) << doc << " what=" << o.what;
    JSONTEST_ASSERT(o.value == d.root) << doc;
  }

  void checkFailSameAsDirect(Json::CharReader::Factory const& f,
                             std::string const& doc) {
    Direct d = directParse(f, doc);
    JSONTEST_ASSERT(!d.ok) << doc;
    Outcome o = runParse(f, doc);
    JSONTEST_ASSERT(o.threwParseError) << doc;
    JSONTEST_ASSERT_STRING_EQUAL(d.errs, o.what);
    checkErrors(d.errors, o.errors);
  }
};

// ----------------------------------------------------------------------- R1

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_defaultBuilderParsesObject) {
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
  JSONTEST_ASSERT(v["a"].isArray());
  JSONTEST_ASSERT_EQUAL(2u, v["a"].size());
  JSONTEST_ASSERT_EQUAL(1, v["a"][0].asInt());
  JSONTEST_ASSERT_EQUAL(2, v["a"][1].asInt());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_resultEqualsCharReaderParse) {
  Json::CharReaderBuilder b;
  checkSameAsDirect(b, "{\"a\": [1, 2]}");
  checkSameAsDirect(b, "[1, \"two\", 3.5, true, null, {\"k\": {}}]");
  checkSameAsDirect(b, "\"just a string\"");
  checkSameAsDirect(b, "  -42  ");
  checkSameAsDirect(b, "[1, 2, ]");
  checkSameAsDirect(b, "{\"x\": 1, \"x\": 2}");
  // Trailing content with failIfExtra false: succeeds with an empty object.
  checkSameAsDirect(b, "{} x");
  Outcome o = runParse(b, "{} x");
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT(o.value.isObject());
  JSONTEST_ASSERT_EQUAL(0u, o.value.size());
  // Other settings coming from the factory.
  Json::CharReaderBuilder s;
  Json::CharReaderBuilder::strictMode(&s.settings_);
  checkSameAsDirect(s, "{\"a\": [true, false, null]}");
  Json::CharReaderBuilder e;
  Json::CharReaderBuilder::ecma404Mode(&e.settings_);
  checkSameAsDirect(e, "  7  ");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_commentsStayAttached) {
  Json::CharReaderBuilder b;
  std::string doc = "// before\n{\"a\": 1 // same line\n}\n";
  Direct d = directParse(b, doc);
  JSONTEST_ASSERT(d.ok);
  Outcome o = runParse(b, doc);
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT(o.value == d.root);
  JSONTEST_ASSERT(o.value.hasComment(Json::commentBefore));
  JSONTEST_ASSERT_STRING_EQUAL(d.root.getComment(Json::commentBefore),
                               o.value.getComment(Json::commentBefore));
  JSONTEST_ASSERT_STRING_EQUAL(d.root.getComment(Json::commentAfter),
                               o.value.getComment(Json::commentAfter));
  JSONTEST_ASSERT_STRING_EQUAL(
      d.root.getComment(Json::commentAfterOnSameLine),
      o.value.getComment(Json::commentAfterOnSameLine));
  JSONTEST_ASSERT_STRING_EQUAL(
      d.root["a"].getComment(Json::commentAfterOnSameLine),
      o.value["a"].getComment(Json::commentAfterOnSameLine));
  JSONTEST_ASSERT_STRING_EQUAL(d.root["a"].getComment(Json::commentBefore),
                               o.value["a"].getComment(Json::commentBefore));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_usesOneReaderFromFactoryAndReleasesIt) {
  resetFake();
  FakeFactory f;
  f.cfg.ok = true;
  f.cfg.result = Json::Value("fake result");
  std::string doc("[1]\0tail bytes", 14);
  Outcome o = runParse(f, doc);
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT(o.value == Json::Value("fake result"));
  JSONTEST_ASSERT_EQUAL(1, f.calls);
  JSONTEST_ASSERT_EQUAL(1, g_fake.created);
  JSONTEST_ASSERT_EQUAL(1, g_fake.destroyed);
  JSONTEST_ASSERT_EQUAL(1, g_fake.parseCalls);
  JSONTEST_ASSERT(g_fake.rootWasNull);
  // The whole byte range, including bytes after the embedded NUL.
  JSONTEST_ASSERT_EQUAL(static_cast<std::ptrdiff_t>(14), g_fake.seenSize);
  JSONTEST_ASSERT(g_fake.seenDoc == doc);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R1_embeddedNulBehavesLikeCharReader) {
  Json::CharReaderBuilder b;
  std::string doc("[1, 2]\0garbage", 14);
  checkSameAsDirect(b, doc);
  Outcome o = runParse(b, doc);
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT(o.value.isArray());
  JSONTEST_ASSERT_EQUAL(2u, o.value.size());
}

// ----------------------------------------------------------------------- R2

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_missingMemberNameExact) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "{ 1 : 2 }");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT(!o.returned);
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 3\n  Missing '}' or object member name\n", o.what);
  JSONTEST_ASSERT_EQUAL(1u, o.errors.size());
  if (o.errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(2, o.errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(3, o.errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("Missing '}' or object member name",
                                 o.errors[0].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_errorsMatchCharReaderOutput) {
  Json::CharReaderBuilder b;
  checkFailSameAsDirect(b, "{ 1 : 2 }");
  checkFailSameAsDirect(b, "[1, 2");
  checkFailSameAsDirect(b, "{\"a\": tru}");
  Json::CharReaderBuilder e;
  Json::CharReaderBuilder::ecma404Mode(&e.settings_);
  checkFailSameAsDirect(e, "[1, 2, ]");
  checkFailSameAsDirect(e, "[1] // comment");
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_multipleErrorsFullText) {
  Json::CharReaderBuilder b;
  std::string doc = "{ \"property\" : \"v\\alue\" }";
  Outcome o = runParse(b, doc);
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL("* Line 1, Column 16\n  Bad escape sequence in "
                               "string\nSee Line 1, Column 20 for detail.\n",
                               o.what);
  Direct d = directParse(b, doc);
  JSONTEST_ASSERT(!d.ok);
  checkErrors(d.errors, o.errors);
  JSONTEST_ASSERT(!o.errors.empty());
  if (!o.errors.empty()) {
    JSONTEST_ASSERT_STRING_EQUAL("Bad escape sequence in string",
                                 o.errors[0].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R2_readerErrorsPassedThroughInOrder) {
  resetFake();
  FakeFactory f;
  f.cfg.ok = false;
  f.cfg.errs = "custom formatted\ntext\n";
  f.cfg.structured.push_back(makeErr(5, 7, "second-looking first"));
  f.cfg.structured.push_back(makeErr(1, 2, "another"));
  f.cfg.structured.push_back(makeErr(9, 9, "third"));
  Outcome o = runParse(f, "whatever");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL("custom formatted\ntext\n", o.what);
  checkErrors(f.cfg.structured, o.errors);
  JSONTEST_ASSERT_EQUAL(1, f.calls);
  JSONTEST_ASSERT_EQUAL(1, g_fake.parseCalls);
  JSONTEST_ASSERT_EQUAL(1, g_fake.destroyed);
  JSONTEST_ASSERT(g_fake.rootWasNull);
  JSONTEST_ASSERT(g_fake.seenDoc == "whatever");
}

// ----------------------------------------------------------------------- R3

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_lineAndColumnFollowNewlines) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "{\n  \"a\" 1\n}");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 2, Column 7\n  Missing ':' after object member name\n", o.what);
  JSONTEST_ASSERT_EQUAL(1u, o.errors.size());
  if (o.errors.size() == 1) {
    JSONTEST_ASSERT_EQUAL(8, o.errors[0].offset_start);
    JSONTEST_ASSERT_EQUAL(9, o.errors[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("Missing ':' after object member name",
                                 o.errors[0].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R3_multiLineMatchesCharReader) {
  Json::CharReaderBuilder b;
  checkFailSameAsDirect(b, "[\n1,\n\n  2\n  3]");
  checkFailSameAsDirect(b, "{\r\n\"a\": 1,\r\n\"b\" 2}");
}

// ----------------------------------------------------------------------- R4

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_strictModeRejectsScalarRoot) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Outcome o = runParse(b, "123");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL("* Line 1, Column 1\n  A valid JSON document "
                               "must be either an array or an object value.\n",
                               o.what);
  SErrors expected;
  expected.push_back(makeErr(
      0, 3, "A valid JSON document must be either an array or an object value."));
  checkErrors(expected, o.errors);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_strictModeRejectsExtraContent) {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  Outcome o = runParse(b, "{} x");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 4\n  Extra non-whitespace after JSON value.\n", o.what);
  SErrors expected;
  expected.push_back(makeErr(3, 4, "Extra non-whitespace after JSON value."));
  checkErrors(expected, o.errors);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_defaultBuilderAcceptsScalarRoot) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "123");
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT_EQUAL(123, o.value.asInt());

  // Same documents, different factories, different outcomes.
  Json::CharReaderBuilder strict;
  Json::CharReaderBuilder::strictMode(&strict.settings_);
  JSONTEST_ASSERT(runParse(strict, "123").threwParseError);
  JSONTEST_ASSERT(runParse(b, "{} x").returned);
  JSONTEST_ASSERT(runParse(strict, "{} x").threwParseError);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R4_individualSettingsApply) {
  Json::CharReaderBuilder b;
  b["allowTrailingCommas"] = false;
  checkFailSameAsDirect(b, "[1, 2, ]");
  Json::CharReaderBuilder c;
  c["allowSingleQuotes"] = true;
  checkSameAsDirect(c, "{'a': 'b'}");
  Outcome o = runParse(c, "{'a': 'b'}");
  JSONTEST_ASSERT(o.returned);
  JSONTEST_ASSERT_STRING_EQUAL("b", o.value["a"].asString());
  Json::CharReaderBuilder d;
  d["rejectDupKeys"] = true;
  checkFailSameAsDirect(d, "{\"x\": 1, \"x\": 2}");
  // Unknown keys are not validated by parseStringOrThrow.
  Json::CharReaderBuilder u;
  u["noSuchSetting"] = 12;
  checkSameAsDirect(u, "[1]");
}

// ----------------------------------------------------------------------- R5

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_emptyDocumentThrows) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT(!o.returned);
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 1\n  Syntax error: value, object or array expected.\n",
      o.what);
  SErrors expected;
  expected.push_back(
      makeErr(0, 0, "Syntax error: value, object or array expected."));
  checkErrors(expected, o.errors);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_whitespaceOnlyDocumentThrows) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "  ");
  JSONTEST_ASSERT(o.threwParseError);
  JSONTEST_ASSERT_STRING_EQUAL(
      "* Line 1, Column 3\n  Syntax error: value, object or array expected.\n",
      o.what);
  SErrors expected;
  expected.push_back(
      makeErr(2, 2, "Syntax error: value, object or array expected."));
  checkErrors(expected, o.errors);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R5_emptyDocumentThrowsInAllModes) {
  Json::CharReaderBuilder s;
  Json::CharReaderBuilder::strictMode(&s.settings_);
  checkFailSameAsDirect(s, "");
  Json::CharReaderBuilder e;
  Json::CharReaderBuilder::ecma404Mode(&e.settings_);
  checkFailSameAsDirect(e, "");
  Json::CharReaderBuilder b;
  bool returned = false;
  bool caught = false;
  try {
    Json::Value v = Json::parseStringOrThrow(b, std::string());
    returned = true;
    (void)v;
  } catch (Json::JsonParseError const&) {
    caught = true;
  }
  JSONTEST_ASSERT(!returned);
  JSONTEST_ASSERT(caught);
}

// ----------------------------------------------------------------------- R6

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_catchableAsBaseClasses) {
  Json::CharReaderBuilder b;
  const std::string expected =
      "* Line 1, Column 3\n  Missing '}' or object member name\n";
  {
    bool caught = false;
    try {
      Json::parseStringOrThrow(b, "{ 1 : 2 }");
    } catch (Json::RuntimeError const& e) {
      caught = true;
      JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
      JSONTEST_ASSERT(dynamic_cast<Json::JsonParseError const*>(&e) != nullptr);
    }
    JSONTEST_ASSERT(caught);
  }
  {
    bool caught = false;
    try {
      Json::parseStringOrThrow(b, "{ 1 : 2 }");
    } catch (Json::Exception const& e) {
      caught = true;
      JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
    }
    JSONTEST_ASSERT(caught);
  }
  {
    bool caught = false;
    try {
      Json::parseStringOrThrow(b, "{ 1 : 2 }");
    } catch (std::exception const& e) {
      caught = true;
      JSONTEST_ASSERT_STRING_EQUAL(expected, std::string(e.what()));
      Json::JsonParseError const* p =
          dynamic_cast<Json::JsonParseError const*>(&e);
      JSONTEST_ASSERT(p != nullptr);
      if (p) {
        JSONTEST_ASSERT_EQUAL(1u, p->structuredErrors().size());
      }
    }
    JSONTEST_ASSERT(caught);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_stackLimitExceptionNotWrapped) {
  Json::CharReaderBuilder b;
  b.settings_["stackLimit"] = 1;
  bool caughtParseError = false;
  bool caughtRuntime = false;
  std::string what;
  try {
    Json::parseStringOrThrow(b, "[[[1]]]");
  } catch (Json::JsonParseError const&) {
    caughtParseError = true;
  } catch (Json::RuntimeError const& e) {
    caughtRuntime = true;
    what = e.what();
  }
  JSONTEST_ASSERT(!caughtParseError);
  JSONTEST_ASSERT(caughtRuntime);
  JSONTEST_ASSERT_STRING_EQUAL("Exceeded stackLimit in readValue().", what);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_factoryExceptionPassesThrough) {
  resetFake();
  FakeFactory f;
  f.throwOnNew = true;
  bool caughtMine = false;
  bool caughtOther = false;
  try {
    Json::parseStringOrThrow(f, "[1]");
  } catch (MyFactoryError const& e) {
    caughtMine = true;
    JSONTEST_ASSERT_STRING_EQUAL("my factory error", std::string(e.what()));
  } catch (...) {
    caughtOther = true;
  }
  JSONTEST_ASSERT(caughtMine);
  JSONTEST_ASSERT(!caughtOther);
  JSONTEST_ASSERT_EQUAL(1, f.calls);
  JSONTEST_ASSERT_EQUAL(0, g_fake.created);
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_readerExceptionsPassThroughAndRelease) {
  {
    resetFake();
    FakeFactory f;
    f.cfg.throwKind = 1;
    bool caughtMine = false;
    bool caughtOther = false;
    try {
      Json::parseStringOrThrow(f, "[1]");
    } catch (MyReaderError const&) {
      caughtMine = true;
    } catch (...) {
      caughtOther = true;
    }
    JSONTEST_ASSERT(caughtMine);
    JSONTEST_ASSERT(!caughtOther);
    JSONTEST_ASSERT_EQUAL(1, g_fake.created);
    JSONTEST_ASSERT_EQUAL(1, g_fake.destroyed);
  }
  {
    resetFake();
    FakeFactory f;
    f.cfg.throwKind = 2;
    bool caughtParseError = false;
    bool caughtRuntime = false;
    std::string what;
    try {
      Json::parseStringOrThrow(f, "[1]");
    } catch (Json::JsonParseError const&) {
      caughtParseError = true;
    } catch (Json::RuntimeError const& e) {
      caughtRuntime = true;
      what = e.what();
    }
    JSONTEST_ASSERT(!caughtParseError);
    JSONTEST_ASSERT(caughtRuntime);
    JSONTEST_ASSERT_STRING_EQUAL("fake runtime error", what);
    JSONTEST_ASSERT_EQUAL(1, g_fake.created);
    JSONTEST_ASSERT_EQUAL(1, g_fake.destroyed);
  }
  {
    // Released on the JsonParseError path too.
    resetFake();
    FakeFactory f;
    f.cfg.ok = false;
    f.cfg.errs = "x";
    Outcome o = runParse(f, "[1]");
    JSONTEST_ASSERT(o.threwParseError);
    JSONTEST_ASSERT_EQUAL(1, g_fake.created);
    JSONTEST_ASSERT_EQUAL(1, g_fake.destroyed);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R6_operatorStreamStillThrowsPlainRuntime) {
  Json::CharReaderBuilder b;
  Outcome o = runParse(b, "{ 1 : 2 }");
  JSONTEST_ASSERT(o.threwParseError);

  std::istringstream iss("{ 1 : 2 }");
  Json::Value v;
  bool caughtParseError = false;
  bool caughtRuntime = false;
  try {
    iss >> v;
  } catch (Json::JsonParseError const&) {
    caughtParseError = true;
  } catch (Json::RuntimeError const&) {
    caughtRuntime = true;
  }
  JSONTEST_ASSERT(!caughtParseError);
  JSONTEST_ASSERT(caughtRuntime);
}

// ----------------------------------------------------------------------- R7

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_directConstruction) {
  Json::JsonParseError e("boom", {{1, 2, "m"}});
  JSONTEST_ASSERT_STRING_EQUAL("boom", std::string(e.what()));
  JSONTEST_ASSERT_EQUAL(1u, e.structuredErrors().size());
  if (e.structuredErrors().size() == 1) {
    JSONTEST_ASSERT_EQUAL(1, e.structuredErrors()[0].offset_start);
    JSONTEST_ASSERT_EQUAL(2, e.structuredErrors()[0].offset_limit);
    JSONTEST_ASSERT_STRING_EQUAL("m", e.structuredErrors()[0].message);
  }
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_emptyMessageAndErrors) {
  Json::JsonParseError e2("", {});
  JSONTEST_ASSERT_STRING_EQUAL("", std::string(e2.what()));
  JSONTEST_ASSERT(e2.structuredErrors().empty());
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_keepsOrderAndIsCopyable) {
  SErrors errs;
  errs.push_back(makeErr(10, 12, "first"));
  errs.push_back(makeErr(0, 1, "second"));
  errs.push_back(makeErr(5, 5, "third"));
  Json::JsonParseError e(Json::String("multi\nline\n"), errs);
  JSONTEST_ASSERT_STRING_EQUAL("multi\nline\n", std::string(e.what()));
  checkErrors(errs, e.structuredErrors());

  Json::JsonParseError copy(e);
  JSONTEST_ASSERT_STRING_EQUAL("multi\nline\n", std::string(copy.what()));
  checkErrors(errs, copy.structuredErrors());

  Json::RuntimeError const& asRuntime = e;
  JSONTEST_ASSERT_STRING_EQUAL("multi\nline\n", std::string(asRuntime.what()));
  std::exception const& asStd = e;
  JSONTEST_ASSERT_STRING_EQUAL("multi\nline\n", std::string(asStd.what()));
}

JSONTEST_FIXTURE_LOCAL(FeatureTest, R7_throwAndCatch) {
  bool caught = false;
  try {
    throw Json::JsonParseError("thrown", {{3, 4, "x"}, {7, 8, "y"}});
  } catch (Json::JsonParseError const& e) {
    caught = true;
    JSONTEST_ASSERT_STRING_EQUAL("thrown", std::string(e.what()));
    SErrors expected;
    expected.push_back(makeErr(3, 4, "x"));
    expected.push_back(makeErr(7, 8, "y"));
    checkErrors(expected, e.structuredErrors());
  }
  JSONTEST_ASSERT(caught);
}
