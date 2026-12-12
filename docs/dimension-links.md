# Shared variables and dimensional dependencies

Use `se_link_dimension` to associate an existing independent length with a native formula in the same writable Ordered Part. It previews by default. Applying a link preserves the target's current value. Change an independent source afterward to resize the model.

## Example

Suppose a circular profile has a 10 mm diameter named `ProfileDiameter` and an X offset of 20 mm named `CentreX`. Identify the active Part with `se_identify_active_document` and substitute its current token.

```json
{
  "target_token": "<current token>",
  "target": "CentreX",
  "expected_m": 0.020,
  "formula": "ProfileDiameter * 2",
  "action": "preview"
}
```

Check the returned source values and formulas, then send the same request with `action` set to `apply`. The tool rechecks the dependency graph before writing and verifies the stored formula and value afterward. A preview is advisory and does not lock the document. Exclude concurrent edits and document switches.

With the same foreground part verified, use `manage_variable(action="set", name="ProfileDiameter", value=0.012)` to change the diameter to 12 mm. The linked X offset becomes 24 mm. Verify the variable table, sketch, native feature health and measured solid after every edit. Reacquire the document token after reopening.

## Supported formulas

| Form | Example | Meaning |
| --- | --- | --- |
| A | `MasterPitch` | Follow another length |
| A + B | `CentreX + ProfileDiameter` | Add lengths |
| A − B | `CentreX - CentreY` | Subtract lengths |
| A × N | `ProfileDiameter * 2` | Multiply by a positive integer |
| A ÷ N | `CentreY / 2` | Divide by a positive integer |

Use exact display names with up to 128 ASCII letters, digits or underscores and no leading digit. Integer factors range from 1 to 999999. Each formula has at most one operator. Referencing another calculated length allows chains. Inspection follows up to 32 source levels and bounds the total graph size. Unsupported source formulas, cycles, unknown names, incompatible units, nonpositive lengths and existing target formulas are rejected.

Use the existing variable tools to create an independent named length if needed. Specify an explicit unit in a creation formula such as `12 mm`. Numeric values and `expected_m` use metres. Offset dimensions represent positive magnitudes even when the sketch coordinate is negative. Select the intended sketch or feature driver by its verified display name. The tool checks table values and units and cannot determine design intent from the name.

## Limits and recovery

A link is one native `Variables.Edit` operation. The tool supports same-document lengths only. It does not replace existing formulas, write arbitrary expressions, predict future geometric validity or undo earlier links. If a write or verification fails, inspect the live document and variable table before other actions. The tool reports recovery required and does not automatically retry or save.

## Validation on Solid Edge 2021 build 221.00.00.114

Three fresh ISO Metric Ordered Parts used XY circles and finite protrusions. All nine links were previewed and applied individually.

| Case | Relationships | Source trial in mm |
| --- | --- | --- |
| Chain | Y = diameter, X = diameter × 2, depth = X − Y | Diameter 10 → 12 → 10 |
| Two sources | Y = X + diameter, depth = Y ÷ 2 | Diameter 10 → 14 → 10 and X magnitude 20 → 24 → 20 independently |
| Shared variable | Diameter and Y follow MasterPitch, X = MasterPitch × 2, depth = diameter | MasterPitch 12 → 14 → 12 |

Each sweep ran before and after reopening. A second save and reopen verified the restored model and persisted formulas. The runner checked native sketch dimensions and constraint participants, feature health, one solid shell, volume, surface area, centroid, the cylindrical face and both circular edges. The live scope covers these relationships and edit ranges.

The offline suite passed 3,713 tests with 77 skipped and 3,778 with 12 skipped using archived SE2021 type library data. The candidate adds one tool while preserving 137 previous input schemas, 41 resources and 15 resource templates. All eight inherited audit reports matched Stage 1, including 18 known receiver findings.

The trials covered 16 source edits and restorations, 40 solid measurements and 120 unique geometry selections.
