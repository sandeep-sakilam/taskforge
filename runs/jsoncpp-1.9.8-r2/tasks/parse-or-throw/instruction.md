# Json::JsonParseError exception and parseStringOrThrow helper

Add a new exception class `Json::JsonParseError`, derived from `Json::RuntimeError`. It carries both the formatted error text, returned by `what()`, and the structured errors (`std::vector<Json::CharReader::StructuredError>`). Also add a free function `Json::parseStringOrThrow(factory, document)`. It parses a whole string with a CharReader made by the factory and either returns the parsed `Json::Value` or throws `Json::JsonParseError`. Both are declared in `include/json/reader.h` and exist only when `JSON_USE_EXCEPTION` is non-zero, which is the default.

## Motivation

Today an application that prefers exceptions has to do several things itself: create a CharReader with `newCharReader()`, own and delete it, pass begin and end pointers, check the bool result, then read the error string and `getStructuredErrors()` separately. The only built-in parse that throws is `operator>>(IStream&, Value&)`. It always uses a default `CharReaderBuilder`, needs a stream, and throws a plain `Json::RuntimeError` that has only the formatted text, so the exact error offsets are lost. `parseStringOrThrow` does all of this in one call, works with any reader configuration (for example strictMode or ecma404Mode), and throws a `RuntimeError` subclass. Existing `catch (Json::RuntimeError&)` and `catch (std::exception&)` handlers still catch it, and new code can also read the structured errors with their exact byte offsets.

## Required behaviour

1. **R1.** With a default `Json::CharReaderBuilder b`, `Json::parseStringOrThrow(b, "{\"a\": [1, 2]}")` returns without throwing a Value where `isObject()` is true, `size()` is 1u, `["a"].size()` is 2u and `["a"][1].asInt()` is 2. In general, on success the result equals (operator==) the Value that `CharReader::parse` of a reader from the same factory would store into a fresh null `Json::Value` for the same document.
2. **R2.** With a default `Json::CharReaderBuilder`, `Json::parseStringOrThrow(b, "{ 1 : 2 }")` throws `Json::JsonParseError`. Its `what()` is exactly "* Line 1, Column 3\n  Missing '}' or object member name\n". Its `structuredErrors()` has size 1, with offset_start 2, offset_limit 3 and message "Missing '}' or object member name".
3. **R3.** Line and column numbers count from 1 and follow newlines: with a default `Json::CharReaderBuilder`, `Json::parseStringOrThrow(b, "{\n  \"a\" 1\n}")` throws `Json::JsonParseError`. Its `what()` is exactly "* Line 2, Column 7\n  Missing ':' after object member name\n". Its `structuredErrors()` has exactly one entry, with offset_start 8, offset_limit 9 and message "Missing ':' after object member name".
4. **R4.** The reader settings come from the factory: after `Json::CharReaderBuilder::strictMode(&b.settings_)`, `Json::parseStringOrThrow(b, "123")` throws `Json::JsonParseError`. Its `what()` is exactly "* Line 1, Column 1\n  A valid JSON document must be either an array or an object value.\n" and its single structured error is {0, 3, "A valid JSON document must be either an array or an object value."}. With strictMode, `parseStringOrThrow(b, "{} x")` throws with `what()` exactly "* Line 1, Column 4\n  Extra non-whitespace after JSON value.\n" and the single structured error {3, 4, "Extra non-whitespace after JSON value."}. With a default builder, `parseStringOrThrow(b, "123")` returns a Value where `asInt()` is 123.
5. **R5.** An empty document is a parse error: with a default `Json::CharReaderBuilder`, `Json::parseStringOrThrow(b, "")` throws `Json::JsonParseError`. Its `what()` is exactly "* Line 1, Column 1\n  Syntax error: value, object or array expected.\n" and its single structured error is {0, 0, "Syntax error: value, object or array expected."}.
6. **R6.** A thrown `Json::JsonParseError` can also be caught as `Json::RuntimeError&`, `Json::Exception&` and `std::exception&`, and gives the same `what()` text through each. Exceptions that the reader or the factory throw themselves pass through unchanged and are never wrapped. For example, parsing "[[[1]]]" with a default builder whose settings_["stackLimit"] is 1 throws a `Json::RuntimeError` whose `what()` is "Exceeded stackLimit in readValue().", and that exception is not a `Json::JsonParseError`.
7. **R7.** Built directly, `Json::JsonParseError e("boom", {{1, 2, "m"}})` gives `std::string(e.what())` equal to "boom" and `e.structuredErrors()` of size 1, with offset_start 1, offset_limit 2 and message "m". `Json::JsonParseError e2("", {})` gives an empty `what()` and an empty `structuredErrors()`.

## Public API

- `class JSON_API JsonParseError : public RuntimeError { public: JsonParseError(String const& msg, std::vector<CharReader::StructuredError> errors); std::vector<CharReader::StructuredError> const& structuredErrors() const; };`: Exception thrown when a JSON document fails to parse. It derives from Json::RuntimeError, so also from Json::Exception and std::exception. what() returns exactly the msg given to the constructor. It is copyable, as any exception thrown by value must be. Documented with a Doxygen comment. Importable from `include/json/reader.h (#include <json/reader.h> or <json/json.h>), namespace Json; declared only when JSON_USE_EXCEPTION is non-zero`.
- `JsonParseError(String const& msg, std::vector<CharReader::StructuredError> errors);`: Stores msg as the what() text and stores errors unchanged, in the same order. msg may be empty and errors may be empty. Importable from `include/json/reader.h`.
- `std::vector<CharReader::StructuredError> const& structuredErrors() const;`: Returns the structured errors given at construction, unchanged and in order. Each has offset_start, offset_limit and message. Importable from `include/json/reader.h`.
- `Value JSON_API parseStringOrThrow(CharReader::Factory const& factory, const String& document);`: Makes one CharReader with factory.newCharReader(), owns it and always releases it, even when an exception is thrown. Parses the whole byte range [document.data(), document.data() + document.size()) into a fresh null Value. On success it returns that Value. On failure it throws Json::JsonParseError: what() is the formatted error text that CharReader::parse writes to its errs argument, and structuredErrors() is what CharReader::getStructuredErrors() returns right after that parse. Documented with a Doxygen comment that includes \throw Json::JsonParseError. Importable from `include/json/reader.h (#include <json/reader.h> or <json/json.h>), namespace Json; declared only when JSON_USE_EXCEPTION is non-zero`.

## Examples

Successful parse with a default builder.

```cpp
#include <json/json.h>
#include <iostream>

int main() {
  Json::CharReaderBuilder b;
  Json::Value v = Json::parseStringOrThrow(b, "{\"a\": [1, 2]}");
  std::cout << v["a"].size() << " " << v["a"][1].asInt() << std::endl;
  return 0;
}
```

Expected output:

```text
2 2
```

A failed parse throws JsonParseError, which carries the formatted text and the structured errors.

```cpp
#include <json/json.h>
#include <iostream>

int main() {
  Json::CharReaderBuilder b;
  try {
    Json::parseStringOrThrow(b, "{ 1 : 2 }");
  } catch (const Json::JsonParseError& e) {
    std::cout << e.what();
    for (const auto& err : e.structuredErrors())
      std::cout << err.offset_start << "-" << err.offset_limit << ": "
                << err.message << std::endl;
  }
  return 0;
}
```

Expected output:

```text
* Line 1, Column 3
  Missing '}' or object member name
2-3: Missing '}' or object member name
```

Strict-mode settings from the factory apply, and the exception can be caught as Json::RuntimeError.

```cpp
#include <json/json.h>
#include <iostream>

int main() {
  Json::CharReaderBuilder b;
  Json::CharReaderBuilder::strictMode(&b.settings_);
  try {
    Json::parseStringOrThrow(b, "123");
  } catch (const Json::RuntimeError& e) {
    std::cout << e.what();
  }
  return 0;
}
```

Expected output:

```text
* Line 1, Column 1
  A valid JSON document must be either an array or an object value.
```

An empty document is an error.

```cpp
#include <json/json.h>
#include <iostream>

int main() {
  Json::CharReaderBuilder b;
  try {
    Json::parseStringOrThrow(b, "");
  } catch (const Json::JsonParseError& e) {
    std::cout << e.structuredErrors().size() << std::endl << e.what();
  }
  return 0;
}
```

Expected output:

```text
1
* Line 1, Column 1
  Syntax error: value, object or array expected.
```

## Edge cases

- Empty document "": throws JsonParseError as in R5. It never returns a null Value.
- A document of only whitespace, e.g. "  ": throws JsonParseError with the message "Syntax error: value, object or array expected." and a single structured error whose offset_start and offset_limit are both 2 (the end of the input). what() is "* Line 1, Column 3\n  Syntax error: value, object or array expected.\n".
- Several errors: structuredErrors() keeps every error the reader reports, in the reader's order. what() is the full formatted text covering all of them, including any "See Line X, Column Y for detail.\n" lines. For example, with a default builder "{ \"property\" : \"v\\alue\" }" gives what() starting with "* Line 1, Column 16\n  Bad escape sequence in string\n" and followed by a "See Line 1, Column ... for detail.\n" line.
- Conflicting or unusual settings in the factory are not checked by parseStringOrThrow: it uses whatever reader factory.newCharReader() returns, and does not call validate(). Unknown setting keys behave exactly as they do with CharReader::parse.
- Trailing content with the default builder (failIfExtra false), e.g. "{} x": parsing succeeds and the returned Value is an empty object, exactly as with CharReader::parse.
- Comments with the default builder (collectComments true) stay attached to the returned Value, exactly as CharReader::parse would attach them.
- The whole std::string is passed to the reader, including bytes after the first NUL. How the reader treats an embedded NUL is unchanged: it ends the stream, the same as with CharReader::parse.
- If factory.newCharReader() throws, that exception passes through unchanged. If the reader throws during parsing (stackLimit, "keylength >= 2^30"), that Json::RuntimeError passes through unchanged and is not converted into a JsonParseError. In every case the CharReader is released, so nothing leaks.
- When JSON_USE_EXCEPTION is 0, neither JsonParseError nor parseStringOrThrow is declared or defined. All other library behaviour is unchanged.

## Out of scope

- No change to the error message wording, the formatting of getFormattedErrorMessages, the offsets in structured errors, or how any existing reader parses.
- No new CharReaderBuilder settings keys, and no changes to setDefaults(), strictMode(), ecma404Mode() or validate().
- operator>>(IStream&, Value&) and parseFromStream are not changed. operator>> still throws plain Json::RuntimeError, not JsonParseError.
- No stream-based or char-pointer-range overloads of parseStringOrThrow, and no overload that uses a default builder when no factory is passed.
- The deprecated Json::Reader class does not change and does not throw JsonParseError.
- No changes to Json::Exception, Json::RuntimeError, Json::LogicError, throwRuntimeError or throwLogicError.
- No new source or header files. No changelog.

## Compatibility

- Existing default behaviour does not change at all. The feature is opt-in: it only runs when user code calls parseStringOrThrow or constructs JsonParseError.
- CharReader::parse, CharReader::getStructuredErrors, parseFromStream and operator>> return and throw exactly what they did before.
- Code that catches Json::RuntimeError, Json::Exception or std::exception keeps working, because JsonParseError derives from Json::RuntimeError.
- The library still builds with -std=c++11, both with and without JSON_USE_EXCEPTION. The new declarations are guarded by the same #if JSON_USE_EXCEPTION condition as the existing exception classes.
- All existing tests in src/test_lib_json and the jsontestrunner regression tests keep passing unchanged.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
