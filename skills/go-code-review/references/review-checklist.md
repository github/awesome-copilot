# Go Review Checklist

Use only the sections relevant to the requested scope. A finding must be supported by code or a failing check.

## Scope and Evidence

- Identify changed Go files, tests, package boundaries, and callers.
- Distinguish new behavior, refactoring, and test-only changes.
- Run formatting, tests, and vet where permitted; report unexecuted checks and why.
- Prefer repository gates over ad hoc commands when the repository defines them.

## Correctness

- Trace input validation, defaults, state transitions, and result ownership.
- Check nil maps and slices, zero values, off-by-one boundaries, and partial writes.
- Check slice aliasing and mutation through shared backing arrays.
- Check date and time zones, zero times, precision, and serialization.
- Check JSON field contracts, required fields, and error-response shapes.

## Errors and Resources

- Every error is handled, explicitly ignored, or wrapped with context.
- Root causes remain inspectable for programmatic handling.
- Deferred close and cleanup errors are not silently lost when they affect correctness.
- User responses do not leak internal details.

## Dependency Direction

- Business packages do not import platform or framework internals.
- Handlers adapt requests through small protocols, not global mutable setters.
- Interfaces belong to the consumer and expose only required methods.
- Cross-module data access goes through exported services or shared contracts.

## Concurrency

- Identify ownership of channels and close responsibility.
- Check cancellation propagation and context use.
- Check `WaitGroup` add and done placement, goroutine leaks, and deadlock risk.
- Run `go test -race` when concurrency changed.

## Security and Boundaries

- Authorization is server-side and object-specific; UI hiding is not authorization.
- Tenant or account IDs from clients are never trusted as authorization proof.
- Private files and proof URLs use scoped authorization and audit.
- Cross-tenant errors do not leak object existence.

## Tests

- Include negative, unauthorized, cross-tenant, invalid-state, and failure-recovery cases where applicable.
- Tests assert behavior, not incidental implementation details.
- Concurrency tests cover cancellation and race conditions.
- Contract or route inventory tests are updated when public behavior changes.

## Pattern Restraint

- Functional Options: only for genuinely variable optional construction.
- Generation: only for repeated type-safe boilerplate with reproducible checks.
- Visitor and Pipeline: only for stable structures or real stage composition requirements.
- Reflection and generic collection abstractions: require compile-time safety and measured need.

## Commands

Adapt paths to the repository:

```bash
gofmt -l <changed-go-files>
go test ./...
go vet ./...
go test -race ./... # when concurrency changed
golangci-lint run ./... # when installed and configured
```
