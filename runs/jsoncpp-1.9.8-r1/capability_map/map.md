# Capability map: https://github.com/open-source-parsers/jsoncpp @ 8519b8381f3c

## Extension points
- base class Exception (subclassed by LogicError, RuntimeError)
- base class Factory (subclassed by CharReaderBuilder, StreamWriterBuilder)
- base class ValueIteratorBase (subclassed by ValueConstIterator, ValueIterator)
- base class Writer (subclassed by FastWriter, StyledWriter)
- overridable methods: CharReader::Factory.newCharReader, StreamWriter.write, StreamWriter::Factory.newStreamWriter, Writer.write

## Public API by module
### include/json/allocator.h (include/json/allocator.h)
- class SecureAllocator: 
    - pointer allocate(size_type n)
    - void deallocate(pointer p, size_type n)
    - void construct(pointer p, Args&&... args)
    - size_type max_size() const
    - pointer address(reference x) const
    - void destroy(pointer p)
    - SecureAllocator()
- class SecureAllocator::rebind: 

### include/json/assertions.h (include/json/assertions.h)

### include/json/config.h (include/json/config.h) tests: src/test_lib_json/main.cpp
- def JSON_API const char* version(): 

### include/json/forwards.h (include/json/forwards.h)

### include/json/json.h (include/json/json.h) tests: src/test_lib_json/main.cpp

### include/json/json_features.h (include/json/json_features.h) tests: src/test_lib_json/main.cpp
- class Features: Configuration passed to reader and writer.
    - static Features all()
    - static Features strictMode()
    - Features()

### include/json/reader.h (include/json/reader.h) tests: src/test_lib_json/main.cpp
- class Reader: Unserialize a <a HREF="http://www.json.org">JSON</a> document into a
    - Reader()
    - bool parse(const std::string& document, Value& root, bool collectComments = true)
    - JSONCPP_DEPRECATED("Use getFormattedErrorMessages() instead.") String getFormatedErrorMessages() const
    - String getFormattedErrorMessages() const
    - std::vector<StructuredError> getStructuredErrors() const
    - bool pushError(const Value& value, const String& message)
    - bool good() const
- class Reader::StructuredError: An error tagged with where in the JSON text it was encountered.
- class CharReader: Reader
    - virtual bool parse(char const* beginDoc, char const* endDoc, Value* root, String* errs)
    - std::vector<StructuredError> getStructuredErrors() const
- class CharReader::StructuredError: 
- class CharReader::Factory: 
    - virtual CharReader* newCharReader() const = 0
- class CharReaderBuilder(Factory): CharReader
    - CharReaderBuilder()
    - CharReader* newCharReader() const override
    - bool validate(Json::Value* invalid) const
    - static void setDefaults(Json::Value* settings)
    - static void strictMode(Json::Value* settings)
    - static void ecma404Mode(Json::Value* settings)
- def bool JSON_API parseFromStream(CharReader::Factory const&, IStream&, Value* root, String* errs): Consume entire stream and use its begin/end.

### include/json/value.h (include/json/value.h) tests: src/test_lib_json/main.cpp
- class Exception(exception): Base class for all exceptions we throw.
    - Exception(String msg)
    - char const* what() const noexcept override
- class RuntimeError(Exception): Exceptions which the user cannot easily avoid.
    - RuntimeError(String const& msg)
- class LogicError(Exception): Exceptions thrown by JSON_ASSERT/JSON_FAIL macros.
    - LogicError(String const& msg)
- class StaticString: Lightweight wrapper to tag static string.
    - explicit StaticString(const char* czstring) : c_str_(czstring)
    - const char* c_str() const
- class Value: Represents a <a HREF="http://www.json.org">JSON</a> value.
    - static Value const& nullSingleton()
    - Value(ValueType type = nullValue)
    - void swap(Value& other)
    - void swapPayload(Value& other)
    - void copy(const Value& other)
    - void copyPayload(const Value& other)
    - ValueType type() const
    - int compare(const Value& other) const
    - const char* asCString() const
    - unsigned getCStringLength() const
    - String asString() const
    - bool getString(char const** begin, char const** end) const
    - Int asInt() const
    - UInt asUInt() const
    - Int64 asInt64() const
    - UInt64 asUInt64() const
    - LargestInt asLargestInt() const
    - LargestUInt asLargestUInt() const
    - float asFloat() const
    - double asDouble() const
    - bool asBool() const
    - bool isNull() const
    - bool isBool() const
    - bool isInt() const
    - bool isInt64() const
    - bool isUInt() const
    - bool isUInt64() const
    - bool isIntegral() const
    - bool isDouble() const
    - bool isNumeric() const
    - bool isString() const
    - bool isArray() const
    - bool isObject() const
    - T as() const JSONCPP_TEMPLATE_DELETE
    - bool is() const JSONCPP_TEMPLATE_DELETE
    - bool isConvertibleTo(ValueType other) const
    - ArrayIndex size() const
    - bool empty() const
    - void clear()
    - void resize(ArrayIndex newSize)
    - Value get(ArrayIndex index, const Value& defaultValue) const
    - bool isValidIndex(ArrayIndex index) const
    - Value& append(const Value& value)
    - bool insert(ArrayIndex index, const Value& newValue)
    - Value const* find(char const* begin, char const* end) const
    - Value const* findValue(const String& key) const
    - Value const* findNull(const String& key) const
    - Value const* findBool(const String& key) const
    - Value const* findInt(const String& key) const
    - Value const* findInt64(const String& key) const
    - Value const* findUInt(const String& key) const
    - Value const* findUInt64(const String& key) const
    - Value const* findIntegral(const String& key) const
    - Value const* findDouble(const String& key) const
    - Value const* findNumeric(const String& key) const
    - Value const* findString(const String& key) const
    - Value const* findArray(const String& key) const
    - Value const* findObject(const String& key) const
    - Value* demand(char const* begin, char const* end)
    - inline void removeMember(std::string_view key)
    - bool removeIndex(ArrayIndex index, Value* removed)
    - inline bool isMember(std::string_view key) const
    - Members getMemberNames() const
    - JSONCPP_DEPRECATED("Use setComment(String const&) instead.") void setComment(const char* comment, CommentPlacement placement)
    - bool hasComment(CommentPlacement placement) const
    - String getComment(CommentPlacement placement) const
    - String toStyledString() const
    - const_iterator begin() const
    - const_iterator end() const
    - ValueMembersView members()
    - const Value& front() const
    - const Value& back() const
    - void setOffsetStart(ptrdiff_t start)
    - void setOffsetLimit(ptrdiff_t limit)
    - ptrdiff_t getOffsetStart() const
    - ptrdiff_t getOffsetLimit() const
- class PathArgument: Experimental and untested: represents an element of the "path" to
    - PathArgument()
- class Path: Experimental and untested: represents a "path" to access a node.
    - Path(const String& path, const PathArgument& a1 = PathArgument(), const PathArgument& a2 = PathArgument(), const PathArgument& a3 = PathArgument(), const PathArgument& a4 = PathArgument(), const PathA
    - const Value& resolve(const Value& root) const
    - Value& make(Value& root) const
- class ValueIteratorBase: base class for Value iterators.
    - Value key() const
    - UInt index() const
    - String name() const
    - JSONCPP_DEPRECATED("Use `key = name();` instead.") char const* memberName() const
    - ValueIteratorBase()
- class ValueConstIterator(ValueIteratorBase): const iterator for object and array value.
    - ValueConstIterator()
- class ValueIterator(ValueIteratorBase): Iterator for object and array value.
    - ValueIterator()
- class MemberProxy: Proxy struct to enable range-based for loops over object members.
- class ConstMemberProxy: Proxy struct to enable range-based for loops over const object
- class ValueMembersIterator: Iterator adapter for range-based for loops.
    - ValueMembersIterator() = default
- class ValueConstMembersIterator: Iterator adapter for range-based for loops.
    - ValueConstMembersIterator() = default
- class ValueMembersView: Range-based for loop adapter for object members.
    - ValueMembersView(ValueIterator begin, ValueIterator end) : begin_(begin), end_(end)
    - ValueMembersIterator begin() const
    - ValueMembersIterator end() const
- class ValueConstMembersView: Range-based for loop adapter for object members.
    - ValueConstMembersView(ValueConstIterator begin, ValueConstIterator end) : begin_(begin), end_(end)
    - ValueConstMembersIterator begin() const
    - ValueConstMembersIterator end() const
- def JSONCPP_NORETURN void throwRuntimeError(String const& msg): used internally
- def JSONCPP_NORETURN void throwLogicError(String const& msg): used internally
- def inline ValueMembersView Value::members(): 
- def inline void swap(Value& a, Value& b): 
- def inline const Value& Value::front() const: 
- def inline const Value& Value::back() const: 

### include/json/version.h (include/json/version.h)

### include/json/writer.h (include/json/writer.h) tests: src/test_lib_json/main.cpp
- class StreamWriter: Usage:
    - StreamWriter()
    - virtual int write(Value const& root, OStream* sout) = 0
- class StreamWriter::Factory: A simple abstract factory.
    - virtual StreamWriter* newStreamWriter() const = 0
- class StreamWriterBuilder(Factory): Build a StreamWriter implementation.
    - StreamWriterBuilder()
    - StreamWriter* newStreamWriter() const override
    - bool validate(Json::Value* invalid) const
    - static void setDefaults(Json::Value* settings)
- class Writer: Abstract class for writers.
    - virtual String write(const Value& root) = 0
- class FastWriter(Writer): Outputs a Value in <a HREF="http://www.json.org">JSON</a> format
    - FastWriter()
    - void enableYAMLCompatibility()
    - void dropNullPlaceholders()
    - void omitEndingLineFeed()
    - String write(const Value& root) override
- class StyledWriter(Writer): Writes a Value in <a HREF="http://www.json.org">JSON</a> format in a
    - StyledWriter()
    - String write(const Value& root) override
- class StyledStreamWriter: Writes a Value in <a HREF="http://www.json.org">JSON</a> format in a
    - StyledStreamWriter(String indentation = "\t")
    - void write(OStream& out, const Value& root)
- def String JSON_API writeString(StreamWriter::Factory const& factory, Value const& root): StreamWriter
- def String JSON_API valueToString(Int value): 
- def String JSON_API valueToQuotedString(const char* value): 
