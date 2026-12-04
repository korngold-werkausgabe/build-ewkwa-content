# Build Content Pipeline

Automated process for creating Edirom edition XAR files from structured XML documents.

## Citation

If you use this software in your research, please cite it as follows:

> Silke Reich (2026). Build Content Pipeline for the Korngold-Werkausgabe (Version 1.0.0) [Software]. Zenodo. https://doi.org/10.5281/zenodo.xxxxxx

For BibTeX users:

```bibtex
@software{reich_2026_xxxxxx,
  author       = {Silke Reich},
  title        = {Build Content Pipeline for the Korngold-Werkausgabe},
  year         = 2026,
  publisher    = {Zenodo},
  version      = {1.0.0},
  doi          = {10.5281/zenodo.xxxxxx},
  url          = {https://github.com/Korngold-Werkausgabe/build-ewkwa-content}
}
```

See [CITATION.cff](CITATION.cff) for more information.

## Installation as a Submodule

To integrate this repository into a volume project (series/volume repository) as a submodule:

```bash
# In the root of the volume repo
git submodule add <repo-url> build-ewkwa-content
cd build-ewkwa-content

# Copy the build script into the project root
cp template_build-ewkwa-content.sh ../build-ewkwa-content.sh
cd ..

# Use it from the project root
./build-ewkwa-content.sh
```

## Required Documents and Structure

### Directory Overview

The project expects the following folders in the **project root**:

```
.
├── frbr-tree.xml                    # Main directory with work overview (required)
├── Edirom-Config/                   # Configuration files
├── Quellenuebersicht/               # Source directory XML files
├── Textkritische-Anmerkungen/       # Text-critical annotation XML files
├── Konkordanzen/                    # Concordance CSV files
├── Quellen/                         # Source/manuscript XML files
├── Druckfahnen/                     # (Optional) galley proofs / proof sheets
├── Bandkontext/                     # (Optional) context_<edition_id>.json (plists.auto filled by CI) + generated <edition_id>.map
└── build-xar/                       # (Auto-generated) output directory for XAR files
```

### 1. frbr-tree.xml (Required)

**Location**: Project root  
**Description**: Main document containing the work overview and the structure of all opus groups

**MEI-XML structure**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<mei xmlns="http://www.music-encoding.org/ns/mei">
  <meiHead>
    <fileDesc>
      <titleStmt>
        <title type="volume">Title of the edition</title>
      </titleStmt>
      <pubStmt>
        <identifier type="volSlug">volume-identifier</identifier>
      </pubStmt>
    </fileDesc>
    <workList>
      <work type="collection" xml:id="work1">
        <relationList>
          <relation rel="hasPart" plist="#nav1 ..." />
        </relationList>
        <componentList>
          <work type="singleton" xml:id="work1-1"> ... </work>
        </componentList>
      </work>
    </workList>
  </meiHead>
</mei>
```

### 2. Quellenuebersicht/ (With kb_sources_*.xml)

**Location**: `Quellenuebersicht/`  
**Files**: `kb_sources_op09-1.xml`, `kb_sources_op14.xml`, etc.  
**Description**: Source indexes for each opus group

**XML format**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<sources>
  <source xml:id="source1">
    <identifier>Signature</identifier>
    <title>Title of the source</title>
    <!-- additional metadata -->
  </source>
</sources>
```

### 3. Textkritische-Anmerkungen/ (With tka_*.xml)

**Location**: `Textkritische-Anmerkungen/`  
**Files**: `tka_op09-1.xml`, `tka_op14-1.xml`, etc.  
**Description**: Text-critical comments and annotations

**XML format**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<annotations>
  <note xml:id="tka1">
    <label>1.1</label>
    <desc>Text-critical comment...</desc>
  </note>
</annotations>
```

### 4. Konkordanzen/ (With .csv files)

**Location**: `Konkordanzen/`  
**Files**: `op09-1_Konkordanz.csv`, `op14-1_Konkordanz.csv`, etc.  
**Description**: Concordances between different sources/versions

**CSV format**:
```
# [mdiv]_[measure]
edition,siglumA,siglumB,siglumC
1_1,1_1,1_1,1_1
```

### 5. Quellen

**Location**: `Quellen/`  
**Files**: `A-Wn_MS51588-4-01.xml`, `US-Wc_KC06-02.xml`, etc.  
**Description**: MEI-encoded sources/manuscripts

### 6. Edirom-Config

**Location**: `Edirom-Config/`  
**Files**: `nav.xml` or, for multiple works, `[edition-slug]-nav.xml`  
**Description**: Navigation structures and work properties

**XML format**:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ediromFile viewType="map">
  <work type="collection" title="Work">
    <!-- Navigation and links -->
  </work>
</ediromFile>
```

## Build Process

### Automatic Build (Recommended)

```bash
./build-ewkwa-content.sh
```

What happens:
1. **Docker image is built** with all dependencies
2. **Python script runs**: `prepare-content.py` processes the XML files
3. **Edirom packaging**: Generates the XAR file
4. **Output**: The XAR file is saved in `build-xar/`
5. **Logs**: `prepare-content.log` is stored in `build-xar/`

### Output

After a successful build:
- `build-xar/*.xar` - Final Edirom edition (deployable)
- `build-xar/prepare-content.log` - Build log with error messages

## QR Code Map

`build-qr-map/context_json_to_map.py` turns the context JSON of a volume into a map file for the
[QR code resolver](https://github.com/korngold-werkausgabe/qr-code-resolver) (nginx). It is independent of the
Edirom build.

```bash
# From the project root: converts every Bandkontext/context_*.json into Bandkontext/<edition_id>.map
python3 build-ewkwa-content/build-qr-map/context_json_to_map.py
```

**Options.** None of them is required. Relative paths are resolved against the current working directory, so run the script from the root of the edition repository (as the CI does).

| Option | Default | Meaning |
|---|---|---|
| `--context_path` | `Bandkontext` | A context JSON **file** or a **folder**. For a folder, every `context_*.json` directly in it is converted (not in subfolders); other files are ignored. A folder without any `context_*.json` is not an error: a warning is printed, nothing is written, exit status 0. A path that does not exist is an error. |
| `--output_path` | the folder of each context JSON | Folder the map files are written to. It is created if it does not exist. |
| `--frbr_path` | `frbr-tree.xml` | Reserved for reading the Edirom URL from the FRBR tree. **Not used yet**: the file is neither read nor required to exist (see `TODO` in `get_edirom_url()`). |

**Implicit names and values** (not configurable):

- Input file name: must be `context_<edition_id>.json`, also when a single file is given with `--context_path`.
  Any other name is an error.
- `edition_id`: taken from that file name: `context_b1-6.json` → `b1-6`.
- Output file name: always `<edition_id>.map` (e.g. `b1-6.map`) in the output folder; an existing file is overwritten.
- QR code host: `https://qr.korngold-werkausgabe.de` (constant `QR_BASE_URL`); QR code URLs with another host are an error.
- Edirom URL: placeholder `https://korngold-werkausgabe.de/edition/<edition_id>/edirom` until it can be read from `frbr-tree.xml`.

**Map content:**

- Every entry in `double_pages` with a `qr_code.url` becomes one line; entries without a QR code are left out.
- Key: the path of the QR code URL (after `https://qr.korngold-werkausgabe.de`).
- Target: `{edirom_url}?edition={edition_id}&work={work_id}&connection={connection_id};`
  (`work` only if `work_id` is not empty). The Edirom URL is a placeholder for now (see `TODO` in the script).
- Errors (wrong QR host, missing `connection_id`, duplicate short URL, …) exit with status 1 and write nothing.

```
/b1-6/001 https://korngold-werkausgabe.de/edition/b1-6/edirom?edition=b1-6&work=1234&connection=abcd;
```

The generated `.map` files are not committed: the edition repository's CI generates them, checks them with the
resolver's `check-targets` and keeps them as a job artifact.
`

## Context Plists (automatic concordance per double page)

`build-context-plists/fill_context_plists.py` fills `plists.auto` of every double page in
`Bandkontext/context_<edition_id>.json` with the measures of all sources that belong to the pages of that double page.
These plists are the basis for the Edirom connections of the double pages.

```bash
# From the project root: updates every Bandkontext/context_*.json in place
python3 build-ewkwa-content/build-context-plists/fill_context_plists.py
```

**Inputs:**

- The measured edition: the only `Quellen/Vertaktung_*.xml` (or `--edition_path`). Every `<pb n="…">` starts a page;
  all `<measure>` elements up to the next `<pb>` belong to it (across `<mdiv>` boundaries).
- The concordances: every `*.xml` in `Konkordanzen/`. **The edition must be one of the `<source>` elements of each
  `<connection>`** (`source-target` = root `xml:id` of the edition). Connections are found via the measure ids of the
  edition, not via `@n`, so measure numbers that restart in every movement are no problem.
- The source files in `Quellen/`: `source-target` is resolved to the file whose root element has that `xml:id`.

**Result per double page:**

```json
"plists": {
    "auto":   { "all": "Vertaktung_b1-6.xml#m1#m2 edirom-source_A.xml#a1#a2 edirom-source_B.xml#b1" },
    "manual": { "de": "…", "en": "…" }
}
```

- Ids of the same file are merged into one entry (`file.xml#id1#id2`); files keep the order of their first appearance.
- `plists.auto` belongs to the script: it is created or **replaced as a whole** (other language keys under `auto`
  disappear). `plists.manual` and all other keys are never touched.
- A file is only rewritten if its content changes (4-space indent, UTF-8, `\n` at the end).

**Errors and warnings:**

- Error (exit 1, nothing is written): a page label that is not a `pb/@n` of the edition or occurs more than once,
  a double page without `page_labels`, a `source-target` without a matching file in `Quellen/`, more than one or no
  `Vertaktung_*.xml`, invalid XML/JSON.
- Warning (exit 0): a measure of the edition without connection.

| Option | Default | Meaning |
|---|---|---|
| `--context_path` | `Bandkontext` | A context JSON file or a folder with `context_*.json`. |
| `--edition_path` | the only `Quellen/Vertaktung_*.xml` | The measured edition. |
| `--conc_path` | `Konkordanzen` | A concordance XML file or a folder with `*.xml`. |
| `--sources_path` | `Quellen` | Folder with the source XML files. |
| `--check` | off | Write nothing; exit 1 if a context JSON is not up to date. |

**CI.** In the edition repository the job `fill-context-plists` runs the script on every pipeline on `dev`/`main` and
commits a changed context JSON back with `git push -o ci.skip` (no new pipeline, so no loop). It needs a project
access token in the CI/CD variable `CONTEXT_PUSH_TOKEN`; see [build-context-plists/TODO.md](build-context-plists/TODO.md).

Tests: `cd build-context-plists && python3 -m unittest discover tests`

## Development

For direct debugging in the container:

`.env` determines which repositories the data is pulled from.

```bash
# Start the development container with docker-compose
docker compose -f build-edirom/dev.docker-compose.yml up -d

# Open a bash shell in the container
docker compose -f build-edirom/dev.docker-compose.yml exec dev bash

# Run the Python script directly (for debugging)
python build-edirom/main.py
```

## Troubleshooting

- **XAR file is empty**: Check `prepare-content.log` for errors in the Python script
- **Build fails**: Rebuild the Docker image: `docker build -f build-ewkwa-content/build-edirom/Dockerfile.dev -t edirom-content-builder:local .`
- **Permission errors**: `chmod +x ./build-ewkwa-content.sh`

## Dev-Env
`docker compose -f build-edirom/dev.docker-compose.yml exec dev python /app/build-ewkwa-content/main.py`
