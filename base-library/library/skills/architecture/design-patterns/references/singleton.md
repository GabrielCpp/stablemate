# Singleton

**Family**: Creation. **Owner**: the Instance.

**Applies when** the outside world holds exactly one of a resource, such as a device or a
process-wide lock, and a second instance would be wrong.

**Use the cheaper thing when** one instance is a convenience. Build it once in the [Composition
root](composition-root.md) and pass it.

## Roles

- **Instance**: the part there is one of.
- **Holder**: the one part that builds it.
- **Client**: each part that uses it.

## Rules

- **SG1.** Exactly one part constructs the instance. Check: mechanical, over the construction
  sites.
- **SG2.** A client receives the instance as an argument typed as its role. It calls no global
  accessor. Check: mechanical, over the client's imports and calls.
- **SG3.** No module-level mutable name stands in for the instance. Check: mechanical, over
  module-level assignments.
- **SG4.** A test can build its own instance without touching the real resource. Check: judged,
  per class.

## Claim

```markdown
- **Creation**: singleton, per `design-patterns` "Singleton".
  - Instance: ...
  - Holder: ...
  - Client: ...
```
