"""Fail when openapi.json breaks clients that work against the base version (origin/main).

    python scripts/check_api_compat.py                      # against origin/main
    python scripts/check_api_compat.py --base-ref dev       # against another git ref
    python scripts/check_api_compat.py --base-file old.json # against a file

Inside /api/v1 changes are additive (docs/api.md, "Versioning"). Breaking, and reported:
- a removed path or operation
- a removed response field, or one that became nullable
- a request field or parameter that became required, or a new required one
- a changed type, or an enum value a request could send that is no longer accepted

A PR labelled `breaking-change` skips this check in CI. Plain Python, no dependencies.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parents[1]
OPENAPI_FILE = API_DIR / "openapi.json"
METHODS = ("get", "put", "post", "delete", "patch", "options", "head")

Schema = dict[str, Any]


class Checker:
    def __init__(self, old: Schema, new: Schema) -> None:
        self.old_spec, self.new_spec = old, new
        self.problems: list[str] = []
        self._seen: set[tuple[int, int, str]] = set()

    def _resolve(self, spec: Schema, schema: Schema) -> Schema:
        while "$ref" in schema:
            node: Any = spec
            for part in schema["$ref"].removeprefix("#/").split("/"):
                node = node[part]
            schema = node
        return schema

    # The schema's types, with null kept apart: {"string"}, True when it may be null
    def _types(self, spec: Schema, schema: Schema) -> tuple[set[str], bool]:
        schema = self._resolve(spec, schema)
        variants = schema.get("anyOf") or schema.get("oneOf")
        if variants:
            types: set[str] = set()
            nullable = False
            for variant in variants:
                sub, sub_null = self._types(spec, variant)
                types |= sub
                nullable = nullable or sub_null
            return types, nullable
        kind = schema.get("type")
        if kind is None:
            return ({"object"} if "properties" in schema else set()), False
        kinds = set(kind) if isinstance(kind, list) else {kind}
        nullable = "null" in kinds
        return kinds - {"null"}, nullable

    def _object(self, spec: Schema, schema: Schema) -> Schema | None:
        schema = self._resolve(spec, schema)
        if "properties" in schema:
            return schema
        for variant in schema.get("anyOf") or schema.get("oneOf") or []:
            found = self._object(spec, variant)
            if found is not None:
                return found
        return None

    def _items(self, spec: Schema, schema: Schema) -> Schema | None:
        schema = self._resolve(spec, schema)
        if "items" in schema:
            return schema["items"]
        for variant in schema.get("anyOf") or schema.get("oneOf") or []:
            found = self._items(spec, variant)
            if found is not None:
                return found
        return None

    def compare(self, old: Schema, new: Schema, where: str, direction: str) -> None:
        """direction: "response" (the API sends it) or "request" (clients send it)."""
        key = (
            id(self._resolve(self.old_spec, old)),
            id(self._resolve(self.new_spec, new)),
            direction,
        )
        if key in self._seen:  # recursive schemas
            return
        self._seen.add(key)

        old_types, old_null = self._types(self.old_spec, old)
        new_types, new_null = self._types(self.new_spec, new)
        # Sending an integer where a number was sent still works for a client; nothing else does
        narrowed = direction == "response" and old_types == {"number"} and new_types == {"integer"}
        if old_types and new_types and old_types != new_types and not narrowed:
            self.problems.append(f"{where}: type {sorted(old_types)} -> {sorted(new_types)}")
            return
        if direction == "response" and new_null and not old_null:
            self.problems.append(f"{where}: can now be null")
        if direction == "request" and old_null and not new_null:
            self.problems.append(f"{where}: no longer accepts null")

        if direction == "request":
            old_enum = self._resolve(self.old_spec, old).get("enum")
            new_enum = self._resolve(self.new_spec, new).get("enum")
            if old_enum and new_enum:
                removed = sorted(set(map(str, old_enum)) - set(map(str, new_enum)))
                if removed:
                    self.problems.append(f"{where}: no longer accepts {removed}")

        old_obj = self._object(self.old_spec, old)
        new_obj = self._object(self.new_spec, new)
        if old_obj is not None and new_obj is not None:
            self._compare_object(old_obj, new_obj, where, direction)

        old_items = self._items(self.old_spec, old)
        new_items = self._items(self.new_spec, new)
        if old_items is not None and new_items is not None:
            self.compare(old_items, new_items, f"{where}[]", direction)

    def _compare_object(self, old: Schema, new: Schema, where: str, direction: str) -> None:
        old_props, new_props = old.get("properties", {}), new.get("properties", {})
        old_required, new_required = set(old.get("required", [])), set(new.get("required", []))
        for name, old_prop in old_props.items():
            path = f"{where}.{name}"
            if name not in new_props:
                if direction == "response":
                    self.problems.append(f"{path}: removed")
                continue
            if direction == "response" and name in old_required and name not in new_required:
                self.problems.append(f"{path}: no longer always present")
            if direction == "request" and name in new_required and name not in old_required:
                self.problems.append(f"{path}: now required")
            self.compare(old_prop, new_props[name], path, direction)
        if direction == "request":
            for name in sorted(new_required - set(old_props)):
                self.problems.append(f"{where}.{name}: new required field")

    def _json_schema(self, spec: Schema, holder: Schema | None) -> Schema | None:
        if not holder:
            return None
        holder = self._resolve(spec, holder)
        return holder.get("content", {}).get("application/json", {}).get("schema")

    def _parameters(self, spec: Schema, path_item: Schema, operation: Schema) -> dict:
        params = {}
        for raw in path_item.get("parameters", []) + operation.get("parameters", []):
            param = self._resolve(spec, raw)
            params[(param["in"], param["name"])] = param
        return params

    def check_operation(self, name: str, old_path: Schema, new_path: Schema, method: str) -> None:
        old_op, new_op = old_path[method], new_path[method]

        old_params = self._parameters(self.old_spec, old_path, old_op)
        new_params = self._parameters(self.new_spec, new_path, new_op)
        for key, param in new_params.items():
            where = f"{name} {key[0]} parameter {key[1]}"
            if param.get("required") and not (old_params.get(key) or {}).get("required"):
                self.problems.append(f"{where}: now required")
            if key in old_params and "schema" in param and "schema" in old_params[key]:
                self.compare(old_params[key]["schema"], param["schema"], where, "request")

        old_body = self._json_schema(self.old_spec, old_op.get("requestBody"))
        new_body = self._json_schema(self.new_spec, new_op.get("requestBody"))
        new_body_required = (new_op.get("requestBody") or {}).get("required", False)
        if new_body is not None and old_body is None and new_body_required:
            self.problems.append(f"{name} request body: now required")
        if old_body is not None and new_body is not None:
            self.compare(old_body, new_body, f"{name} request", "request")

        for status, old_response in old_op.get("responses", {}).items():
            if not str(status).startswith("2"):
                continue
            new_response = new_op.get("responses", {}).get(status)
            if new_response is None:
                self.problems.append(f"{name} response {status}: removed")
                continue
            old_schema = self._json_schema(self.old_spec, old_response)
            new_schema = self._json_schema(self.new_spec, new_response)
            if old_schema is not None and new_schema is not None:
                self.compare(old_schema, new_schema, f"{name} response {status}", "response")

    def run(self) -> list[str]:
        new_paths = self.new_spec.get("paths", {})
        for path, old_item in self.old_spec.get("paths", {}).items():
            new_item = new_paths.get(path)
            for method in METHODS:
                if method not in old_item:
                    continue
                name = f"{method.upper()} {path}"
                if new_item is None or method not in new_item:
                    self.problems.append(f"{name}: removed")
                    continue
                self.check_operation(name, old_item, new_item, method)
        return self.problems


def breaking_changes(old: Schema, new: Schema) -> list[str]:
    return Checker(old, new).run()


def _base_from_git(ref: str) -> Schema:
    relative = OPENAPI_FILE.relative_to(
        Path(
            subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=API_DIR,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
    )
    shown = subprocess.run(
        ["git", "show", f"{ref}:{relative.as_posix()}"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )
    if shown.returncode != 0:
        raise SystemExit(f"Cannot read {relative} at {ref}: {shown.stderr.strip()}")
    return json.loads(shown.stdout)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-ref", default="origin/main")
    parser.add_argument("--base-file", type=Path)
    parser.add_argument("--new-file", type=Path, default=OPENAPI_FILE)
    args = parser.parse_args(argv)

    old = (
        json.loads(args.base_file.read_text(encoding="utf-8"))
        if args.base_file
        else _base_from_git(args.base_ref)
    )
    new = json.loads(args.new_file.read_text(encoding="utf-8"))
    problems = breaking_changes(old, new)
    base = args.base_file or args.base_ref
    if problems:
        print(f"openapi.json breaks clients of {base}:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        print(
            "Make the change additive, or follow the deprecation process in docs/api.md and "
            "label the PR breaking-change.",
            file=sys.stderr,
        )
        return 1
    print(f"openapi.json is compatible with {base}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
