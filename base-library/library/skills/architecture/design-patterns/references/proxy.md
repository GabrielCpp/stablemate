# Proxy

**Family**: Structure. **Owner**: the Subject.

**Applies when** a stand-in must decide whether, when or where a call reaches one part: on first
use, across a network, or after a permission check.

**Use the cheaper thing when** the call always goes through. Addition around a call is a
[Decorator](decorator.md).

## Roles

- **Subject**: the role both the proxy and the real part fill.
- **Proxy**: the stand-in.
- **Real subject**: the part the proxy guards.
- **Client**: the part that calls the subject.

## Rules

- **PX1.** The proxy fills the subject role. Check: mechanical, over the proxy's bases.
- **PX2.** The client uses no member the subject role does not state. Check: mechanical, over
  the client's attribute use.
- **PX3.** The proxy controls one thing: access, loading or location. Check: judged, per class.
- **PX4.** A refusal or a failure of that control is an answer the subject role states. Check:
  judged, per method.

## Example

A medical record opens only for staff on the patient's ward.

```mermaid
classDiagram
    class Records {
        <<interface>>
        +open(patient, reader) Record or Denied
    }
    class WardCheckedRecords {
        +open(patient, reader) Record or Denied
    }
    class StoredRecords {
        +open(patient, reader) Record or Denied
    }
    Records <|.. WardCheckedRecords
    Records <|.. StoredRecords
    WardCheckedRecords o-- Records : guards
    ChartScreen ..> Records : opens
```

The proxy fills the same role as the real part (PX1). The screen points at the role (PX2). The
proxy checks the ward and does nothing else (PX3). `Denied` is an answer of the role, so the screen
expects it (PX4).

## Claim

```markdown
- **Structure**: proxy, per `design-patterns` "Proxy".
  - Subject: Records
  - Proxy: Ward Checked Records
  - Real subject: Stored Records
  - Client: Chart Screen
```
