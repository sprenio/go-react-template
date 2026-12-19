---
name: translation
description: Synchronize frontend and backend translations from Polish (pl) as source of truth. Use for phrases "sync translations", "sync translations frontend {module}", and "sync translations backend".
---

# Translation Synchronization Workflow (Frontend + Backend)

## Goal

Using `pl` (Polish) as the source of truth:

* Synchronize missing / outdated translations in all other languages (`en`, `de`, `uk`, etc.)
* Ensure identical file structure and translation keys
* Generate translations in proper product context (not literal word‑by‑word)

---

## Audit script (run first — always)

Do **not** manually diff locale files. Start every sync by running the checker from the **repository root**:

```bash
./.cursor/scripts/check_translations.py
```

The script reports only real drift vs `pl`:

* **frontend:** missing/extra module files, missing/extra keys, key order (nested keys as `filters.lbl_name`)
* **backend:** missing/extra `id`, order vs `pl.json`
* For `MISSING_KEY` / `MISSING_ID`, output includes the Polish `pl_value` as translation reference

**Options:**

```bash
./.cursor/scripts/check_translations.py --frontend
./.cursor/scripts/check_translations.py --frontend --module login
./.cursor/scripts/check_translations.py --backend
./.cursor/scripts/check_translations.py --json
```

**Agent workflow:**

1. Run the script (scope matching the user request: full / frontend / backend / `--module`).
2. Fix **only** what the script lists (add translations, remove obsolete keys/ids, fix order if reported).
3. Re-run the script until exit code `0` and message `OK: translations match pl`.

Exit code `1` means issues remain; `0` means in sync.

---

# 1. FRONTEND

## Source Structure (Reference)

```
./frontend/src/locales/pl/{module}.json
```

## Target Structure

```
./frontend/src/locales/{lang_code}/{module}.json
```

---

## Rules

1. `pl` is the single source of truth.
2. Every language must:

   * Have exactly the same `{module}.json` files as `pl`
   * Contain exactly the same translation keys inside each file
3. If a module file does not exist → create it.
4. If a key exists in `pl` but not in target language → add it.
5. If a key was removed from `pl` → remove it from other languages.
6. Do NOT modify existing translations unless the Polish source meaning changed.
7. Preserve:

   * JSON structure
   * Key names
   * Placeholders (`{{variable}}`, `{count}`, etc.)
   * Formatting

---

## Frontend Algorithm

1. Run `./.cursor/scripts/check_translations.py --frontend` (add `--module NAME` when scoped).
2. For each reported issue, update target locale files.
3. For each language ≠ `pl`:

   * `MISSING_FILE` → create `{module}.json` and translate all keys from `pl`
   * `MISSING_KEY` → add key (use `pl_value` from script output)
   * `EXTRA_KEY` → remove key from target language
   * `KEY_ORDER` → reorder keys to match `pl` file structure
4. Re-run the script until clean.

Translations must reflect:

* UI context (e.g., `login.json` → authentication screen)
* Product tone (consistent with Polish)
* Natural UX wording

---

# 2. BACKEND

## Source Structure (Reference)

```
./backend/locale/translates/pl.json
```

Each entry structure:

```json
{
  "id": "welcome.confirm_email",
  "translation": "Potwierdź adres e-mail"
}
```

## Target Structure

```
./backend/locale/translates/{lang_code}.json
```

---

## Rules

1. `pl.json` is the single source of truth.
2. Every language must contain exactly the same `id` values.
3. Maintain the same order as in `pl.json`.
4. If an `id`:

   * Exists in `pl` but not in target → add it
   * Was removed from `pl` → remove it from target
5. Preserve:

   * HTML (e.g., `<br/>`)
   * Backend interpolation syntax (`{{ .AppName }}`)
   * Variables inside placeholders
6. Never translate placeholder variable names.

---

## Backend Algorithm

1. Run `./.cursor/scripts/check_translations.py --backend`.
2. For each reported issue:

   * `MISSING_ID` → add entry (use `pl_value` from script output)
   * `EXTRA_ID` → remove entry from target language
   * `ID_ORDER` → reorder entries to match `pl.json`
3. Re-run the script until clean.

---

# 3. Translation Guidelines

* Do NOT translate:

  * Keys
  * Placeholder variable names
  * HTML tags
* Keep translations concise and product‑appropriate
* Preserve tone consistency
* Avoid unnecessary expansion of text length
* Do not add comments to JSON files

---

# 4. Execution Modes

## Full Synchronization

Trigger phrase:

> sync translations

Actions:

* All frontend modules
* Backend
* All languages except `pl`

---

## Frontend Module Only

Trigger phrase:

> sync translations frontend {module}

Actions:

* Only specified module
* All languages except `pl`

---

## Backend Only

Trigger phrase:

> sync translations backend

---

# 5. Completion Criteria

Process is complete when:

* `./.cursor/scripts/check_translations.py` exits with code `0` (for the requested scope)
* Every language mirrors `pl` structure exactly
* No missing keys / ids
* No extra keys / ids
* Valid JSON syntax in all files
