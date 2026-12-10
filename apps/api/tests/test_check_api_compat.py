"""scripts/check_api_compat.py: what breaks clients is reported, additive changes are not."""

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.check_api_compat import breaking_changes

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "check_api_compat.py"


def spec() -> dict[str, Any]:
    """A small spec in the shape FastAPI writes: an envelope, $refs, Optional as anyOf."""
    return {
        "paths": {
            "/api/v1/things": {
                "get": {
                    "parameters": [
                        {
                            "in": "query",
                            "name": "limit",
                            "required": False,
                            "schema": {"type": "integer"},
                        },
                    ],
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/ApiResponse_Thing_"}
                                }
                            }
                        },
                        "404": {"description": "Not found"},
                    },
                },
                "post": {
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ThingCreate"}
                            }
                        },
                    },
                    "responses": {"200": {"description": "ok"}},
                },
            },
        },
        "components": {
            "schemas": {
                "ApiResponse_Thing_": {
                    "type": "object",
                    "properties": {"data": {"$ref": "#/components/schemas/Thing"}},
                    "required": ["data"],
                },
                "Thing": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                        "note": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                        "tags": {"type": "array", "items": {"$ref": "#/components/schemas/Tag"}},
                    },
                    "required": ["id", "name", "tags"],
                },
                "Tag": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "parent": {
                            "anyOf": [{"$ref": "#/components/schemas/Tag"}, {"type": "null"}]
                        },
                    },
                    "required": ["label"],
                },
                "ThingCreate": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "kind": {"type": "string", "enum": ["a", "b"]},
                    },
                    "required": ["name"],
                },
            }
        },
    }


def changed(change) -> list[str]:
    new = copy.deepcopy(spec())
    change(new)
    return breaking_changes(spec(), new)


def schemas(s: dict[str, Any]) -> dict[str, Any]:
    return s["components"]["schemas"]


def test_the_same_spec_is_compatible():
    assert breaking_changes(spec(), spec()) == []


def test_additive_changes_are_compatible():
    def add(s):
        schemas(s)["Thing"]["properties"]["colour"] = {"type": "string"}
        schemas(s)["Thing"]["required"].append("colour")  # a new field the API always sends
        schemas(s)["ThingCreate"]["properties"]["size"] = {"type": "integer"}  # optional input
        schemas(s)["ThingCreate"]["properties"]["kind"]["enum"].append("c")
        s["paths"]["/api/v1/things"]["get"]["parameters"].append(
            {"in": "query", "name": "q", "required": False, "schema": {"type": "string"}}
        )
        s["paths"]["/api/v1/other"] = {"get": {"responses": {"200": {"description": "ok"}}}}
        del s["paths"]["/api/v1/things"]["get"]["responses"]["404"]  # error responses may change

    assert changed(add) == []


def test_a_removed_path_or_operation_breaks():
    assert changed(lambda s: s["paths"].pop("/api/v1/things")) == [
        "GET /api/v1/things: removed",
        "POST /api/v1/things: removed",
    ]
    assert changed(lambda s: s["paths"]["/api/v1/things"].pop("post")) == [
        "POST /api/v1/things: removed"
    ]


def test_a_removed_or_optional_response_field_breaks():
    assert changed(lambda s: schemas(s)["Thing"]["properties"].pop("name")) == [
        "GET /api/v1/things response 200.data.name: removed"
    ]
    assert changed(lambda s: schemas(s)["Thing"]["required"].remove("name")) == [
        "GET /api/v1/things response 200.data.name: no longer always present"
    ]


def test_a_response_field_that_can_now_be_null_breaks():
    def nullable(s):
        schemas(s)["Thing"]["properties"]["name"] = {
            "anyOf": [{"type": "string"}, {"type": "null"}]
        }

    assert changed(nullable) == ["GET /api/v1/things response 200.data.name: can now be null"]


def test_a_changed_type_breaks_even_inside_a_list():
    def retype(s):
        schemas(s)["Tag"]["properties"]["label"] = {"type": "integer"}

    assert changed(retype) == [
        "GET /api/v1/things response 200.data.tags[].label: type ['string'] -> ['integer']"
    ]


def test_requests_that_used_to_work_must_still_work():
    def stricter(s):
        schemas(s)["ThingCreate"]["required"].append("kind")
        schemas(s)["ThingCreate"]["properties"]["kind"]["enum"] = ["a"]
        schemas(s)["ThingCreate"]["properties"]["owner"] = {"type": "string"}
        schemas(s)["ThingCreate"]["required"].append("owner")
        s["paths"]["/api/v1/things"]["get"]["parameters"][0]["required"] = True

    assert sorted(changed(stricter)) == sorted(
        [
            "GET /api/v1/things query parameter limit: now required",
            "POST /api/v1/things request.kind: now required",
            "POST /api/v1/things request.kind: no longer accepts ['b']",
            "POST /api/v1/things request.owner: new required field",
        ]
    )


def test_the_command_line_exits_1_on_a_break_and_names_it(tmp_path):
    old, new = spec(), spec()
    schemas(new)["Thing"]["properties"].pop("id")
    (tmp_path / "old.json").write_text(json.dumps(old))
    (tmp_path / "new.json").write_text(json.dumps(new))

    def run(base: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--base-file",
                base,
                "--new-file",
                str(tmp_path / "new.json"),
            ],
            capture_output=True,
            text=True,
        )

    broken = run(str(tmp_path / "old.json"))
    assert broken.returncode == 1
    assert "200.data.id: removed" in broken.stderr

    (tmp_path / "same.json").write_text(json.dumps(new))
    assert run(str(tmp_path / "same.json")).returncode == 0


def test_the_committed_openapi_json_is_compatible_with_itself():
    current = json.loads((REPO_ROOT / "openapi.json").read_text(encoding="utf-8"))
    assert breaking_changes(current, current) == []
