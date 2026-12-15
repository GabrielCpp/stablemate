# Registry

**Family**: Creation. **Owner**: the Registry.

**Applies when** variants are found by name at run time, and a new one is added without an edit
to the part that chooses.

**Use the cheaper thing when** the variants are known when the program is written. Keep a table
in the [Composition root](composition-root.md).

## Roles

- **Registry**: the part that maps a name to an entry.
- **Entry**: each variant that can be looked up.
- **Registrar**: the one place or the one mechanism that adds entries.
- **Client**: the part that looks an entry up.

## Rules

- **RG1.** Entries are added in one stated place or by one stated mechanism. Check: mechanical,
  over the call sites of the add operation.
- **RG2.** An unknown name is refused, and the refusal lists the known names. Check: judged, per
  function.
- **RG3.** A name added twice is refused when it is added. Check: judged, per function.
- **RG4.** The registry does not change after start-up. Check: judged, per class.
- **RG5.** The client receives an entry typed as the role, never as a variant. Check:
  mechanical, over the lookup's return type.

## Example

An editor finds the exporter for a format by its name.

```mermaid
classDiagram
    class ExporterRegistry {
        +add(name, exporter) Added or Taken
        +find(name) Exporter or Unknown
    }
    class Exporter {
        <<interface>>
        +export(document) Bytes
    }
    ExporterRegistry o-- "many" Exporter
    Exporter <|.. PdfExporter
    Exporter <|.. HtmlExporter
    PluginLoader ..> ExporterRegistry : adds
    PluginLoader ..> Exporter : loads
    ExportMenu ..> ExporterRegistry : finds
    ExportMenu ..> Exporter : calls
```

Only the loader adds (RG1). `Unknown` carries the known names (RG2). `Taken` refuses a second use of
a name (RG3). The loader runs once, at start-up (RG4). `find` returns the role (RG5).

## Claim

```markdown
- **Creation**: registry, per `design-patterns` "Registry".
  - Registry: Exporter Registry
  - Entry: Pdf Exporter, Html Exporter
  - Registrar: Plugin Loader
  - Client: Export Menu
```
