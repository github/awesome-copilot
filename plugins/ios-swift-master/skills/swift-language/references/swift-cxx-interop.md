# Swift and C++ interoperability

Calling C++ from Swift and Swift from C++ without an Objective-C++ wrapper (Swift 5.9 and later). For C and Objective-C, plain bridging headers and module maps still apply.

## Contents
1. Turning it on
2. Module maps
3. How C++ types import
4. Reference types and ownership
5. Standard library types
6. Pointers, references and safety
7. Calling Swift from C++
8. Review checklist

---

## 1. Turning it on
| Build system | Setting |
|---|---|
| SwiftPM | `swiftSettings: [.interoperabilityMode(.Cxx)]` on the target |
| Xcode | Build setting **C++ and Objective-C Interoperability** set to **C++ / Objective-C++** |
| Other | `-cxx-interoperability-mode=default` passed to `swiftc` |

- Every target that depends on a target with C++ interop on must turn it on too. For a published package, turning it on is a breaking change, so ship it in a new major version.
- Interop is still evolving between Swift releases. Pin the toolchain in CI and rebuild both sides after a Swift update.

## 2. Module maps
Swift imports C++ through a Clang module. SwiftPM generates the module map when a C++ target has an umbrella header in `include/`, and Xcode does it for framework targets. Otherwise write one next to the headers:
```
module Geometry {
    header "point.h"
    header "polygon.h"
    requires cplusplus
    export *
}
```
and pass the headers directory with `-I`. Then `import Geometry` in Swift.

## 3. How C++ types import
- C++ structs and classes import as Swift `struct`s and are copied when passed around. Swift calls the copy constructor to copy and the destructor when a value is destroyed.
- A deleted copy constructor makes the type `~Copyable` in Swift. `SWIFT_NONCOPYABLE` does the same for a copyable type (it must still be movable in C++).
- Templates import only when specialized. Give Swift a name with a `using` alias: `using IntBox = Box<int>;`.
- Overloaded operators, `enum class`, namespaces (as Swift enums, so `geometry.Point`) and default arguments import. Exceptions don't cross into Swift: a C++ exception thrown through a Swift frame terminates the program, so catch inside C++ and return an error value.
- A value type is copied by value, so a derived object passed as its base is sliced, as in C++. Import polymorphic class hierarchies as reference types (section 4).

## 4. Reference types and ownership
Include `<swift/bridging>` for these annotations:
```cpp
#include <swift/bridging>

class Renderer {
public:
    static Renderer *create();
    void draw();
} SWIFT_SHARED_REFERENCE(retainRenderer, releaseRenderer);

void retainRenderer(Renderer *);
void releaseRenderer(Renderer *);
```
- `SWIFT_SHARED_REFERENCE(retain, release)`: reference counted. Swift calls your retain and release functions and imports the type as a class.
- `SWIFT_IMMORTAL_REFERENCE`: never freed, such as a singleton.
- `SWIFT_UNSAFE_REFERENCE`: lifetime managed by hand outside Swift. Swift does nothing, so you own the bugs.
- Use exactly one of the three per type.
- For functions that return a shared reference, say whether the caller owns it: `SWIFT_RETURNS_RETAINED` or `SWIFT_RETURNS_UNRETAINED`, or `SWIFT_RETURNED_AS_UNRETAINED_BY_DEFAULT` on the type.

## 5. Standard library types
- `import CxxStdlib`. `std::string` is `std.string`; convert with `String(cxxString)` and `std.string(swiftString)`.
- `std::vector` conforms to `RandomAccessCollection`; `std::set` and similar conform to `CxxConvertibleToCollection` (convert with `Array(...)` or `Set(...)`); `std::map` and `std::unordered_map` conform to `CxxDictionary` and support subscripts.
- Swift never converts containers implicitly. Convert once at the boundary, not inside a loop. A `for-in` over a C++ container can deep-copy it; `forEach` avoids that.

## 6. Pointers, references and safety
- Member functions that return a reference, a raw pointer or a view type (like `std::string_view` or a span) are treated as unsafe. Swift renames them with a `__` prefix and an `Unsafe` suffix, so the risk shows at the call site.
- If the returned value doesn't depend on the object's lifetime, mark the method `SWIFT_RETURNS_INDEPENDENT_VALUE`. Mark an owning type that only looks like a view with `SWIFT_SELF_CONTAINED`.
- Swift 6.2 adds a safe interop mode that works with strict memory safety checking (SE-0458) and lifetime annotations, so spans and views can import as safe Swift types. Prefer it for new code, and turn on strict memory safety in the target that wraps the C++.
- Keep the C++ surface small: wrap it in one Swift module with a Swift-shaped API, and keep raw pointers out of app code.

## 7. Calling Swift from C++
- Xcode and SwiftPM generate a header named `<Module>-Swift.h`. Include it as `#include <Module/Module-Swift.h>`.
- With another build system, pass `-emit-clang-header-path Module-Swift.h` together with `-cxx-interoperability-mode=default` to the Swift frontend.
- Public Swift structs, classes, enums and functions appear in a C++ namespace named after the module. Include the headers for any C++ types used in Swift signatures before the generated header.
- Not everything is exposed: async functions, actors, and some generic and protocol features aren't available to C++. Keep the exposed API to concrete synchronous types.

## 8. Review checklist
- [ ] Interop turned on in the target and every target that depends on it.
- [ ] Module map present; headers compile on their own.
- [ ] Each C++ class used from Swift is a value type or has exactly one reference annotation.
- [ ] Ownership of returned references annotated.
- [ ] No C++ exception can unwind through Swift.
- [ ] Unsafe (`__...Unsafe`) calls wrapped and justified; raw pointers don't leak into app code.
- [ ] Container conversions happen once at the boundary.
- [ ] Toolchain pinned in CI.
