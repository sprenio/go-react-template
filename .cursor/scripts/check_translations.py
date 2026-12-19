#!/usr/bin/env python3
"""
Compare frontend and/or backend translations against Polish (pl) as source of truth.

Run from repository root:
  ./.cursor/scripts/check_translations.py
  ./.cursor/scripts/check_translations.py --frontend --module login
  ./.cursor/scripts/check_translations.py --backend
  ./.cursor/scripts/check_translations.py --json

Exit code 0 when in sync, 1 when differences were found.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_LOCALES_DIR = REPO_ROOT / "frontend" / "src" / "locales"
BACKEND_TRANSLATES_DIR = REPO_ROOT / "backend" / "locale" / "translates"
SOURCE_LANG = "pl"

Issue = dict[str, Any]


def discover_frontend_target_languages() -> list[str]:
    if not FRONTEND_LOCALES_DIR.is_dir():
        return []
    return sorted(
        directory.name
        for directory in FRONTEND_LOCALES_DIR.iterdir()
        if directory.is_dir() and directory.name != SOURCE_LANG
    )


def discover_backend_target_languages() -> list[str]:
    if not BACKEND_TRANSLATES_DIR.is_dir():
        return []
    languages: list[str] = []
    for path in BACKEND_TRANSLATES_DIR.glob("*.json"):
        if path.stem != SOURCE_LANG:
            languages.append(path.stem)
    return sorted(languages)


def flatten_json_keys(object_value: object, key_prefix: str = "") -> list[str]:
    keys: list[str] = []
    if not isinstance(object_value, dict):
        return keys
    for key, value in object_value.items():
        full_key = f"{key_prefix}.{key}" if key_prefix else key
        if isinstance(value, dict):
            keys.extend(flatten_json_keys(value, full_key))
        else:
            keys.append(full_key)
    return keys


def get_nested_value(object_value: object, dotted_key: str) -> Any:
    current: Any = object_value
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def load_json_file(path: Path) -> object:
    with path.open(encoding="utf-8") as file_handle:
        return json.load(file_handle)


def check_frontend(module_filter: str | None, target_languages: list[str]) -> list[Issue]:
    issues: list[Issue] = []
    polish_dir = FRONTEND_LOCALES_DIR / SOURCE_LANG
    if not polish_dir.is_dir():
        issues.append(
            {
                "scope": "frontend",
                "type": "MISSING_SOURCE",
                "path": str(polish_dir),
            }
        )
        return issues

    polish_modules = sorted(path.name for path in polish_dir.glob("*.json"))
    if module_filter is not None:
        module_file_name = (
            module_filter if module_filter.endswith(".json") else f"{module_filter}.json"
        )
        if module_file_name not in polish_modules:
            issues.append(
                {
                    "scope": "frontend",
                    "type": "UNKNOWN_MODULE",
                    "module": module_file_name,
                    "available_modules": polish_modules,
                }
            )
            return issues
        polish_modules = [module_file_name]

    for module_file_name in polish_modules:
        polish_path = polish_dir / module_file_name
        try:
            polish_data = load_json_file(polish_path)
        except json.JSONDecodeError as error:
            issues.append(
                {
                    "scope": "frontend",
                    "type": "INVALID_JSON",
                    "lang": SOURCE_LANG,
                    "module": module_file_name,
                    "error": str(error),
                }
            )
            continue

        polish_keys = flatten_json_keys(polish_data)

        for target_lang in target_languages:
            target_path = FRONTEND_LOCALES_DIR / target_lang / module_file_name
            if not target_path.is_file():
                issues.append(
                    {
                        "scope": "frontend",
                        "type": "MISSING_FILE",
                        "lang": target_lang,
                        "module": module_file_name,
                        "polish_reference": str(polish_path.relative_to(REPO_ROOT)),
                    }
                )
                continue

            try:
                target_data = load_json_file(target_path)
            except json.JSONDecodeError as error:
                issues.append(
                    {
                        "scope": "frontend",
                        "type": "INVALID_JSON",
                        "lang": target_lang,
                        "module": module_file_name,
                        "error": str(error),
                    }
                )
                continue

            target_keys = flatten_json_keys(target_data)
            target_key_set = set(target_keys)
            polish_key_set = set(polish_keys)

            for missing_key in polish_keys:
                if missing_key not in target_key_set:
                    issues.append(
                        {
                            "scope": "frontend",
                            "type": "MISSING_KEY",
                            "lang": target_lang,
                            "module": module_file_name,
                            "key": missing_key,
                            "pl_value": get_nested_value(polish_data, missing_key),
                        }
                    )

            for extra_key in sorted(target_key_set - polish_key_set):
                issues.append(
                    {
                        "scope": "frontend",
                        "type": "EXTRA_KEY",
                        "lang": target_lang,
                        "module": module_file_name,
                        "key": extra_key,
                    }
                )

            if target_keys == polish_keys:
                continue
            if target_key_set == polish_key_set and target_keys != polish_keys:
                issues.append(
                    {
                        "scope": "frontend",
                        "type": "KEY_ORDER",
                        "lang": target_lang,
                        "module": module_file_name,
                        "expected_order": polish_keys,
                        "actual_order": target_keys,
                    }
                )

    return issues


def load_backend_translation_entries(path: Path) -> list[dict[str, str]]:
    raw = load_json_file(path)
    if not isinstance(raw, list):
        raise ValueError("Backend locale file must be a JSON array")
    entries: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Each backend locale entry must be an object")
        entry_id = item.get("id")
        if not isinstance(entry_id, str):
            raise ValueError("Backend locale entry must have string id")
        entries.append(item)  # type: ignore[arg-type]
    return entries


def check_backend(target_languages: list[str]) -> list[Issue]:
    issues: list[Issue] = []
    polish_path = BACKEND_TRANSLATES_DIR / f"{SOURCE_LANG}.json"
    if not polish_path.is_file():
        issues.append(
            {
                "scope": "backend",
                "type": "MISSING_SOURCE",
                "path": str(polish_path),
            }
        )
        return issues

    try:
        polish_entries = load_backend_translation_entries(polish_path)
    except (json.JSONDecodeError, ValueError) as error:
        issues.append(
            {
                "scope": "backend",
                "type": "INVALID_JSON",
                "lang": SOURCE_LANG,
                "error": str(error),
            }
        )
        return issues

    polish_ids = [entry["id"] for entry in polish_entries]
    polish_id_set = set(polish_ids)
    polish_by_id = {entry["id"]: entry.get("translation") for entry in polish_entries}

    for target_lang in target_languages:
        target_path = BACKEND_TRANSLATES_DIR / f"{target_lang}.json"
        if not target_path.is_file():
            issues.append(
                {
                    "scope": "backend",
                    "type": "MISSING_FILE",
                    "lang": target_lang,
                    "polish_reference": str(polish_path.relative_to(REPO_ROOT)),
                }
            )
            continue

        try:
            target_entries = load_backend_translation_entries(target_path)
        except (json.JSONDecodeError, ValueError) as error:
            issues.append(
                {
                    "scope": "backend",
                    "type": "INVALID_JSON",
                    "lang": target_lang,
                    "error": str(error),
                }
            )
            continue

        target_ids = [entry["id"] for entry in target_entries]
        target_id_set = set(target_ids)

        for entry_id in polish_ids:
            if entry_id not in target_id_set:
                issues.append(
                    {
                        "scope": "backend",
                        "type": "MISSING_ID",
                        "lang": target_lang,
                        "id": entry_id,
                        "pl_value": polish_by_id.get(entry_id),
                    }
                )

        for extra_id in sorted(target_id_set - polish_id_set):
            issues.append(
                {
                    "scope": "backend",
                    "type": "EXTRA_ID",
                    "lang": target_lang,
                    "id": extra_id,
                }
            )

        if target_ids != polish_ids and target_id_set == polish_id_set:
            issues.append(
                {
                    "scope": "backend",
                    "type": "ID_ORDER",
                    "lang": target_lang,
                    "expected_order": polish_ids,
                    "actual_order": target_ids,
                }
            )

    return issues


def format_issues_text(issues: list[Issue]) -> str:
    if not issues:
        return "OK: translations match pl (no missing/extra keys or ids)."

    lines: list[str] = []
    for issue in issues:
        scope = issue.get("scope", "?")
        issue_type = issue.get("type", "?")

        if issue_type == "MISSING_KEY":
            lines.append(
                f"[{scope}] {issue['lang']}/{issue['module']}: MISSING_KEY {issue['key']}"
                f" | pl: {json.dumps(issue.get('pl_value'), ensure_ascii=False)}"
            )
        elif issue_type == "EXTRA_KEY":
            lines.append(f"[{scope}] {issue['lang']}/{issue['module']}: EXTRA_KEY {issue['key']}")
        elif issue_type == "MISSING_FILE":
            lines.append(
                f"[{scope}] {issue['lang']}: MISSING_FILE {issue.get('module') or issue.get('path', '')}"
            )
        elif issue_type == "KEY_ORDER":
            lines.append(f"[{scope}] {issue['lang']}/{issue['module']}: KEY_ORDER differs from pl")
        elif issue_type == "MISSING_ID":
            pl_value = json.dumps(issue.get("pl_value"), ensure_ascii=False)
            lines.append(f"[{scope}] {issue['lang']}: MISSING_ID {issue['id']} | pl: {pl_value}")
        elif issue_type == "EXTRA_ID":
            lines.append(f"[{scope}] {issue['lang']}: EXTRA_ID {issue['id']}")
        elif issue_type == "ID_ORDER":
            lines.append(f"[{scope}] {issue['lang']}: ID_ORDER differs from pl")
        else:
            lines.append(f"[{scope}] {issue_type}: {json.dumps(issue, ensure_ascii=False)}")

    lines.append("")
    lines.append(f"Total issues: {len(issues)}")
    return "\n".join(lines)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find missing or extra translation keys/ids compared to pl.",
    )
    scope_group = parser.add_mutually_exclusive_group()
    scope_group.add_argument(
        "--frontend",
        action="store_true",
        help="Check frontend locale JSON modules only.",
    )
    scope_group.add_argument(
        "--backend",
        action="store_true",
        help="Check backend locale translates only.",
    )
    parser.add_argument(
        "--module",
        metavar="NAME",
        help="Frontend module name without .json (e.g. login). Requires --frontend or full check.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of text.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_arguments()
    check_frontend_locales = args.frontend or (not args.frontend and not args.backend)
    check_backend_locales = args.backend or (not args.frontend and not args.backend)

    if args.module and not check_frontend_locales:
        print("--module can only be used with --frontend or the default full check.", file=sys.stderr)
        return 2

    all_issues: list[Issue] = []

    if check_frontend_locales:
        frontend_languages = discover_frontend_target_languages()
        all_issues.extend(check_frontend(args.module, frontend_languages))

    if check_backend_locales:
        backend_languages = discover_backend_target_languages()
        all_issues.extend(check_backend(backend_languages))

    report = (
        json.dumps({"ok": len(all_issues) == 0, "issues": all_issues}, ensure_ascii=False, indent=2)
        if args.json
        else format_issues_text(all_issues)
    )
    # Failures go to stderr so IDE Git push dialogs (Cursor/VS Code) show the details.
    if len(all_issues) > 0:
        print(report, file=sys.stderr)
        return 1

    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())