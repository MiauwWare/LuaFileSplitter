# Lua File Splitter

`lua_file_splitter.py` helps post-process generated Lua type/stub files so they stay under Lua local variable limits.

## Why

UE4SS generated type files can contain too many active top-level `local` declarations in one chunk. This tool splits files into `*.partNN.lua` chunks based on a configurable local declaration threshold.

## Install

No install step is required.

Run directly with Python from this folder:

```powershell
python .\lua_file_splitter.py --help
```

## Commands

### Split one file

```powershell
python .\lua_file_splitter.py "D:\path\Engine.lua" "D:\path\types_split" --max-locals 180
```

### Scan a directory recursively and build a full output tree

```powershell
python .\lua_file_splitter.py "D:\path\types" "D:\path\types_split" --max-locals 180
```

### Dry run

```powershell
python .\lua_file_splitter.py "D:\path\types" "D:\path\types_split" --max-locals 180 --dry-run
```

### In-place mode (no output path)

```powershell
python .\lua_file_splitter.py "D:\path\types" --max-locals 180
```

This warns and asks for confirmation before replacing in place.

## Generate Missing Type Stubs

`generate_missing_type_stubs.py` scans EmmyLua annotations and detects referenced type names that do not have a matching `---@class` declaration. It can append fallback stubs into `MissingTypes.lua`.

### Directory mode

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split" "D:\path\shared"
```

### Directory mode with chunking

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split" "D:\path\shared" --max-stubs 500
```

### Directory mode dry run

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split" "D:\path\shared" --max-stubs 500 --dry-run
```

### File mode

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split\SomeType.lua" "D:\path\shared\MissingTypes.lua"
```

### File mode with chunking and dry run

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split\SomeType.lua" "D:\path\shared\MissingTypes.lua" --max-stubs 200 --dry-run
```

### In-place mode (no output path)

```powershell
python .\generate_missing_type_stubs.py "D:\path\types_split" --max-stubs 500
```

This warns and asks for confirmation before replacing in place.

When a max-stub value is provided, chunk files like `MissingTypes.part01.lua`, `MissingTypes.part02.lua`, ... are written using the output file stem.

## Normalize Malformed Stub Signatures

Some generated stubs contain malformed signatures like:

```lua
function(self, ) end
```

Use `normalize_lua_stub_signatures.py` to convert these to:

```lua
function(self, ...) end
```

### Preview changes

```powershell
python .\normalize_lua_stub_signatures.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_signatures.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_signatures.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Normalize C++ Style Type Names

Some generated annotations use C++ scope names like `EAnimGroupRole::Type`, which Lua annotation tooling often cannot resolve.

Use `normalize_lua_stub_type_names.py` to rewrite these to Lua-safe names like `EAnimGroupRole_Type` on annotation lines.

### Preview changes

```powershell
python .\normalize_lua_stub_type_names.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_type_names.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_type_names.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Normalize Duplicate Class Name Collisions

Some generated files reuse helper class names (for example, `FAnimBlueprintGeneratedConstantData`) across many files.
Lua annotation tooling merges those class definitions globally and can report duplicate field diagnostics.

Use `normalize_lua_stub_duplicate_class_names.py` to rename repeated class names to file-scoped names, such as:

- `FAnimBlueprintGeneratedConstantData`
- `FAnimBlueprintGeneratedConstantData__ABP_Player`

### Preview changes

```powershell
python .\normalize_lua_stub_duplicate_class_names.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_duplicate_class_names.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_duplicate_class_names.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Run All Normalization Passes In One Command

Use `run_lua_stub_normalization_pipeline.py` to run all three normalization passes in sequence:

1. malformed signature normalization
2. missing-return normalization for one-line empty stubs with `---@return`
3. `::` type-name normalization
4. identifier normalization for invalid class symbols
5. circular self-inheritance normalization
6. duplicate class-name collision normalization

## Normalize Missing Return Stubs

Some generated stubs include `---@return` annotations but still use empty one-line function bodies:

- `function Foo:Bar() end`

Use `normalize_lua_stub_missing_returns.py` to rewrite these to include explicit returns:

- `function Foo:Bar() return nil end`

### Preview changes

```powershell
python .\normalize_lua_stub_missing_returns.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_missing_returns.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_missing_returns.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Normalize Circular Self-Inheritance

Some generated classes are emitted as self-inheriting annotations, for example:

- `---@class Foo : Foo`

Use `normalize_lua_stub_circular_inheritance.py` to rewrite these to non-circular class declarations.

### Preview changes

```powershell
python .\normalize_lua_stub_circular_inheritance.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_circular_inheritance.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_circular_inheritance.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Normalize Invalid Lua Class Identifiers

Some generated stubs include class symbols that are not valid Lua identifiers, such as names with spaces or parentheses:

- `ULS_Arena_PreBattle_Cutscene (Director BP)_C`

Use `normalize_lua_stub_identifiers.py` to sanitize these names and rewrite references consistently.

### Preview changes

```powershell
python .\normalize_lua_stub_identifiers.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply changes

```powershell
python .\normalize_lua_stub_identifiers.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\normalize_lua_stub_identifiers.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

### Preview full pipeline

```powershell
python .\run_lua_stub_normalization_pipeline.py "D:\path\types_split" "D:\path\types_split" --dry-run
```

### Apply full pipeline

```powershell
python .\run_lua_stub_normalization_pipeline.py "D:\path\types_split" "D:\path\types_split"
```

### In-place mode (no output path)

```powershell
python .\run_lua_stub_normalization_pipeline.py "D:\path\types_split"
```

This warns and asks for confirmation before replacing in place.

## Notes

- By default, files named like `*.partNN.lua` are skipped in directory mode.
- All tools follow the same CLI shape: `script in [out] --optional-args`.
- If `out` is omitted, tools run in-place and prompt for confirmation before writing.
- Relative folder structure from `in` is preserved under `out` in directory modes.
- Header lines before the first `---@class` block are only included in part 1 for split output.
- In `lua_file_splitter.py directory`, files under the local threshold are copied to `out` as-is.
- Files over the threshold are written as `*.partNN.lua` in the output tree.
- The original unsplit `.lua` file is not kept in output for files that were split.
- Missing-type generation supports Unreal-style class/struct/enum naming and normalizes `::` to `_` for Lua-safe type names.
- Optional `--max-stubs` enables chunked missing-type output.
- Optional `--dry-run` previews changes without writing files.
- Signature normalization can bulk-fix malformed generated stubs with trailing commas in function parameter lists.
- Type-name normalization can convert `::` scoped names to Lua-safe `_` names in annotations.
- Duplicate-class-name normalization can rewrite colliding generated class names to file-scoped names.
- Identifier normalization can sanitize invalid class identifiers used in generated files.
- Circular-inheritance normalization can remove self-inheritance class annotations.
- Missing-return normalization can satisfy required return annotations in generated one-line stubs.
- The one-shot normalization pipeline runs signature, missing-return, type-name, identifier, circular-inheritance, and duplicate-class-name passes in order.
