from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sqlite3
import traceback
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(
    os.environ.get("LAB8_DB_PATH", str(BASE_DIR / "data" / "directory_module.sqlite3"))
)
PROFILE_PATH = Path(os.environ.get("LAB8_PROFILE_PATH", str(BASE_DIR / "profile.json")))
SCHEMA_PATH = BASE_DIR / "schema.sql"
STATIC_DIR = BASE_DIR / "static"
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

DEFAULT_PROFILE = {
    "full_name": "Укажите своё ФИО",
    "course": "Укажите курс",
    "group": "Укажите группу",
    "year": "2026",
}


class NotFoundError(Exception):
    pass


class ValidationError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__("Некорректные данные формы.")
        self.errors = errors


def current_timestamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def quote_identifier(identifier: str) -> str:
    if not IDENTIFIER_RE.fullmatch(identifier):
        raise ValueError(f"Unsupported SQL identifier: {identifier}")
    return f'"{identifier}"'


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def ensure_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as connection:
        connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_profile() -> dict[str, str]:
    profile = DEFAULT_PROFILE.copy()
    if not PROFILE_PATH.exists():
        return profile

    try:
        payload = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return profile

    for key in profile:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            profile[key] = value.strip()

    return profile


def fetch_dictionary_list(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT slug, title, description
        FROM dictionaries
        ORDER BY title COLLATE NOCASE
        """
    ).fetchall()
    return [dict(row) for row in rows]


def load_dictionary(
    connection: sqlite3.Connection, slug: str, *, include_options: bool = True
) -> dict[str, Any]:
    dictionary_row = connection.execute(
        """
        SELECT slug, title, description, table_name, default_sort_field
        FROM dictionaries
        WHERE slug = ?
        """,
        (slug,),
    ).fetchone()

    if dictionary_row is None:
        raise NotFoundError("Справочник не найден.")

    field_rows = connection.execute(
        """
        SELECT field_key,
               column_name,
               title,
               data_type,
               input_type,
               required,
               show_in_list,
               form_order,
               help_text,
               decimal_places,
               reference_dictionary_slug,
               reference_label_field_key,
               reference_hint_field_key
        FROM dictionary_fields
        WHERE dictionary_id = (
            SELECT id
            FROM dictionaries
            WHERE slug = ?
        )
        ORDER BY form_order
        """,
        (slug,),
    ).fetchall()

    fields: list[dict[str, Any]] = []
    field_map: dict[str, dict[str, Any]] = {}
    for row in field_rows:
        field = {
            "field_key": row["field_key"],
            "column_name": row["column_name"],
            "title": row["title"],
            "data_type": row["data_type"],
            "input_type": row["input_type"],
            "required": bool(row["required"]),
            "show_in_list": bool(row["show_in_list"]),
            "form_order": row["form_order"],
            "help_text": row["help_text"] or "",
            "decimal_places": row["decimal_places"],
            "reference_dictionary_slug": row["reference_dictionary_slug"],
            "reference_label_field_key": row["reference_label_field_key"],
            "reference_hint_field_key": row["reference_hint_field_key"],
        }
        if include_options and field["input_type"] == "select":
            field["options"] = fetch_select_options(connection, field)
        fields.append(field)
        field_map[field["field_key"]] = field

    return {
        "slug": dictionary_row["slug"],
        "title": dictionary_row["title"],
        "description": dictionary_row["description"],
        "table_name": dictionary_row["table_name"],
        "default_sort_field": dictionary_row["default_sort_field"],
        "fields": fields,
        "_field_map": field_map,
    }


def fetch_select_options(
    connection: sqlite3.Connection, field: dict[str, Any]
) -> list[dict[str, Any]]:
    related_slug = field["reference_dictionary_slug"]
    if not related_slug:
        return []

    related_dictionary = load_dictionary(connection, related_slug, include_options=False)
    label_key = field["reference_label_field_key"]
    hint_key = field["reference_hint_field_key"]

    label_field = related_dictionary["_field_map"].get(label_key)
    hint_field = related_dictionary["_field_map"].get(hint_key) if hint_key else None
    if label_field is None:
        return []

    columns = [
        f'{quote_identifier(label_field["column_name"])} AS label_value',
    ]
    order_parts = ['label_value COLLATE NOCASE']
    if hint_field is not None:
        columns.append(f'{quote_identifier(hint_field["column_name"])} AS hint_value')
        order_parts.append('hint_value COLLATE NOCASE')

    query = f"""
        SELECT id, {", ".join(columns)}
        FROM {quote_identifier(related_dictionary["table_name"])}
        WHERE is_deleted = 0
        ORDER BY {", ".join(order_parts)}
    """
    rows = connection.execute(query).fetchall()

    options: list[dict[str, Any]] = []
    for row in rows:
        label = build_option_label(row["label_value"], row["hint_value"] if hint_field else None)
        options.append({"id": row["id"], "label": label})
    return options


def build_option_label(label: Any, hint: Any | None) -> str:
    base = str(label or "").strip() or "Без названия"
    suffix = str(hint or "").strip()
    return f"{base} — {suffix}" if suffix else base


def public_dictionary_payload(dictionary: dict[str, Any]) -> dict[str, Any]:
    fields = []
    for field in dictionary["fields"]:
        serialized = {
            "field_key": field["field_key"],
            "title": field["title"],
            "data_type": field["data_type"],
            "input_type": field["input_type"],
            "required": field["required"],
            "show_in_list": field["show_in_list"],
            "form_order": field["form_order"],
            "help_text": field["help_text"],
            "decimal_places": field["decimal_places"],
            "reference_dictionary_slug": field["reference_dictionary_slug"],
        }
        if "options" in field:
            serialized["options"] = field["options"]
        fields.append(serialized)

    return {
        "slug": dictionary["slug"],
        "title": dictionary["title"],
        "description": dictionary["description"],
        "default_sort_field": dictionary["default_sort_field"],
        "fields": fields,
    }


def fetch_record_row(
    connection: sqlite3.Connection,
    dictionary: dict[str, Any],
    record_id: int,
    *,
    include_deleted: bool = False,
) -> sqlite3.Row | None:
    columns = ", ".join(
        [quote_identifier(field["column_name"]) for field in dictionary["fields"]]
    )
    query = f"""
        SELECT id, {columns}
        FROM {quote_identifier(dictionary["table_name"])}
        WHERE id = ?
    """
    params: list[Any] = [record_id]
    if not include_deleted:
        query += " AND is_deleted = 0"
    return connection.execute(query, params).fetchone()


def build_option_maps(
    connection: sqlite3.Connection, dictionary: dict[str, Any]
) -> dict[str, dict[int, str]]:
    maps: dict[str, dict[int, str]] = {}
    for field in dictionary["fields"]:
        if field["input_type"] != "select":
            continue
        options = fetch_select_options(connection, field)
        maps[field["column_name"]] = {option["id"]: option["label"] for option in options}
    return maps


def format_date_value(raw_value: Any) -> str:
    if raw_value in (None, ""):
        return "—"
    try:
        parsed = date.fromisoformat(str(raw_value))
    except ValueError:
        return str(raw_value)
    return parsed.strftime("%d.%m.%Y")


def format_decimal_value(raw_value: Any, decimal_places: int | None) -> str:
    if raw_value in (None, ""):
        return "—"
    value = Decimal(str(raw_value))
    if decimal_places is not None:
        quantum = Decimal("1").scaleb(-decimal_places)
        value = value.quantize(quantum)
        return f"{value:.{decimal_places}f}".replace(".", ",")
    return format(value.normalize(), "f").replace(".", ",")


def format_display_value(
    field: dict[str, Any], raw_value: Any, option_maps: dict[str, dict[int, str]]
) -> str:
    if field["input_type"] == "select":
        if raw_value is None:
            return "Не выбрано"
        return option_maps.get(field["column_name"], {}).get(raw_value, "Связь недоступна")

    if field["data_type"] == "date":
        return format_date_value(raw_value)

    if field["data_type"] == "integer":
        return "—" if raw_value is None else str(raw_value)

    if field["data_type"] == "decimal":
        return format_decimal_value(raw_value, field["decimal_places"])

    text = str(raw_value or "").strip()
    return text or "—"


def json_ready_raw_value(field: dict[str, Any], raw_value: Any) -> Any:
    if raw_value is None:
        return None
    if field["data_type"] == "decimal":
        places = field["decimal_places"] or 2
        value = Decimal(str(raw_value)).quantize(Decimal("1").scaleb(-places))
        return f"{value:.{places}f}"
    if field["data_type"] == "integer" or field["input_type"] == "select":
        return int(raw_value)
    return raw_value


def serialize_record(
    dictionary: dict[str, Any],
    row: sqlite3.Row,
    option_maps: dict[str, dict[int, str]],
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    display_values: dict[str, str] = {}
    for field in dictionary["fields"]:
        column_name = field["column_name"]
        raw_value = row[column_name]
        values[field["field_key"]] = json_ready_raw_value(field, raw_value)
        display_values[field["field_key"]] = format_display_value(
            field, raw_value, option_maps
        )
    return {"id": row["id"], "values": values, "display_values": display_values}


def make_snapshot(dictionary: dict[str, Any], row: sqlite3.Row) -> dict[str, Any]:
    snapshot = {"id": row["id"]}
    for field in dictionary["fields"]:
        snapshot[field["field_key"]] = json_ready_raw_value(field, row[field["column_name"]])
    return snapshot


def sort_primary_value(record: dict[str, Any], field: dict[str, Any]) -> Any:
    raw_value = record["values"][field["field_key"]]
    if field["input_type"] == "select":
        return record["display_values"][field["field_key"]].casefold()
    if field["data_type"] in {"text", "textarea"}:
        return str(raw_value or "").casefold()
    if field["data_type"] == "date":
        return str(raw_value or "")
    if field["data_type"] == "integer":
        return int(raw_value or 0)
    if field["data_type"] == "decimal":
        return Decimal(str(raw_value or "0"))
    return str(raw_value or "").casefold()


def fetch_records(
    connection: sqlite3.Connection,
    dictionary: dict[str, Any],
    *,
    sort_field: str | None,
    direction: str | None,
) -> tuple[list[dict[str, Any]], str, str]:
    columns = ", ".join(
        [quote_identifier(field["column_name"]) for field in dictionary["fields"]]
    )
    rows = connection.execute(
        f"""
        SELECT id, {columns}
        FROM {quote_identifier(dictionary["table_name"])}
        WHERE is_deleted = 0
        """
    ).fetchall()

    option_maps = build_option_maps(connection, dictionary)
    records = [serialize_record(dictionary, row, option_maps) for row in rows]

    normalized_sort = sort_field or dictionary["default_sort_field"]
    field = dictionary["_field_map"].get(normalized_sort)
    if field is None:
        field = dictionary["_field_map"][dictionary["default_sort_field"]]
        normalized_sort = dictionary["default_sort_field"]

    normalized_direction = "desc" if str(direction).lower() == "desc" else "asc"
    reverse = normalized_direction == "desc"

    records.sort(key=lambda record: sort_primary_value(record, field), reverse=reverse)
    records.sort(key=lambda record: record["values"][field["field_key"]] is None)
    return records, normalized_sort, normalized_direction


def validate_payload(
    connection: sqlite3.Connection, dictionary: dict[str, Any], payload: dict[str, Any]
) -> dict[str, Any]:
    errors: dict[str, str] = {}
    values: dict[str, Any] = {}

    for field in dictionary["fields"]:
        field_key = field["field_key"]
        raw_value = payload.get(field_key)
        column_name = field["column_name"]

        if field["input_type"] in {"text", "textarea"}:
            value = str(raw_value or "").strip()
            if field["required"] and not value:
                errors[field_key] = "Поле обязательно для заполнения."
            values[column_name] = value
            continue

        if field["data_type"] == "date":
            value = str(raw_value or "").strip()
            if not value:
                if field["required"]:
                    errors[field_key] = "Выберите дату."
                values[column_name] = None
                continue
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                errors[field_key] = "Введите корректную дату."
                continue
            values[column_name] = parsed.isoformat()
            continue

        if field["data_type"] == "integer" and field["input_type"] != "select":
            value = str(raw_value or "").strip()
            if not value:
                if field["required"]:
                    errors[field_key] = "Введите целое число."
                values[column_name] = None
                continue
            try:
                values[column_name] = int(value)
            except ValueError:
                errors[field_key] = "Нужно целое число."
            continue

        if field["data_type"] == "decimal":
            value = str(raw_value or "").strip().replace(",", ".")
            if not value:
                if field["required"]:
                    errors[field_key] = "Введите число."
                values[column_name] = None
                continue
            try:
                parsed = Decimal(value)
            except InvalidOperation:
                errors[field_key] = "Нужно число с фиксированной запятой."
                continue

            decimal_places = field["decimal_places"] or 2
            quantum = Decimal("1").scaleb(-decimal_places)
            values[column_name] = str(parsed.quantize(quantum))
            continue

        if field["input_type"] == "select":
            value = str(raw_value or "").strip()
            if not value:
                values[column_name] = None
                if field["required"]:
                    errors[field_key] = "Выберите значение из списка."
                continue
            try:
                option_id = int(value)
            except ValueError:
                errors[field_key] = "Выберите значение из списка."
                continue

            if not select_option_exists(connection, field, option_id):
                errors[field_key] = "Выбранное значение больше недоступно."
                continue

            values[column_name] = option_id
            continue

    if errors:
        raise ValidationError(errors)
    return values


def select_option_exists(
    connection: sqlite3.Connection, field: dict[str, Any], option_id: int
) -> bool:
    related_slug = field["reference_dictionary_slug"]
    if not related_slug:
        return False
    related_dictionary = load_dictionary(connection, related_slug, include_options=False)
    row = connection.execute(
        f"""
        SELECT id
        FROM {quote_identifier(related_dictionary["table_name"])}
        WHERE id = ? AND is_deleted = 0
        """,
        (option_id,),
    ).fetchone()
    return row is not None


def insert_record(
    connection: sqlite3.Connection, dictionary: dict[str, Any], payload: dict[str, Any]
) -> dict[str, Any]:
    values = validate_payload(connection, dictionary, payload)
    timestamp = current_timestamp()

    columns = list(values.keys()) + ["created_at", "updated_at"]
    parameters = list(values.values()) + [timestamp, timestamp]
    placeholders = ", ".join("?" for _ in columns)
    quoted_columns = ", ".join(quote_identifier(column) for column in columns)

    cursor = connection.execute(
        f"""
        INSERT INTO {quote_identifier(dictionary["table_name"])} ({quoted_columns})
        VALUES ({placeholders})
        """,
        parameters,
    )
    record_id = cursor.lastrowid
    row = fetch_record_row(connection, dictionary, record_id)
    if row is None:
        raise NotFoundError("Не удалось создать запись.")

    log_change(
        connection,
        dictionary["slug"],
        record_id,
        action="create",
        before_payload=None,
        after_payload=make_snapshot(dictionary, row),
    )
    option_maps = build_option_maps(connection, dictionary)
    return serialize_record(dictionary, row, option_maps)


def update_record(
    connection: sqlite3.Connection,
    dictionary: dict[str, Any],
    record_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    before_row = fetch_record_row(connection, dictionary, record_id)
    if before_row is None:
        raise NotFoundError("Запись не найдена.")

    values = validate_payload(connection, dictionary, payload)
    timestamp = current_timestamp()
    assignments = ", ".join(
        f"{quote_identifier(column)} = ?" for column in values.keys()
    )
    parameters = list(values.values()) + [timestamp, record_id]

    connection.execute(
        f"""
        UPDATE {quote_identifier(dictionary["table_name"])}
        SET {assignments},
            updated_at = ?
        WHERE id = ? AND is_deleted = 0
        """,
        parameters,
    )

    after_row = fetch_record_row(connection, dictionary, record_id)
    if after_row is None:
        raise NotFoundError("Не удалось обновить запись.")

    log_change(
        connection,
        dictionary["slug"],
        record_id,
        action="update",
        before_payload=make_snapshot(dictionary, before_row),
        after_payload=make_snapshot(dictionary, after_row),
    )
    option_maps = build_option_maps(connection, dictionary)
    return serialize_record(dictionary, after_row, option_maps)


def soft_delete_record(
    connection: sqlite3.Connection, dictionary: dict[str, Any], record_id: int
) -> None:
    row = fetch_record_row(connection, dictionary, record_id)
    if row is None:
        raise NotFoundError("Запись не найдена.")

    timestamp = current_timestamp()
    nullify_dependents(connection, dictionary["slug"], record_id, timestamp)
    connection.execute(
        f"""
        UPDATE {quote_identifier(dictionary["table_name"])}
        SET is_deleted = 1,
            deleted_at = ?,
            updated_at = ?
        WHERE id = ? AND is_deleted = 0
        """,
        (timestamp, timestamp, record_id),
    )
    log_change(
        connection,
        dictionary["slug"],
        record_id,
        action="delete",
        before_payload=make_snapshot(dictionary, row),
        after_payload={"id": record_id, "deleted_at": timestamp},
    )


def nullify_dependents(
    connection: sqlite3.Connection,
    deleted_dictionary_slug: str,
    record_id: int,
    timestamp: str,
) -> None:
    dependent_fields = connection.execute(
        """
        SELECT dictionaries.table_name, dictionary_fields.column_name
        FROM dictionary_fields
        JOIN dictionaries ON dictionaries.id = dictionary_fields.dictionary_id
        WHERE dictionary_fields.reference_dictionary_slug = ?
        """,
        (deleted_dictionary_slug,),
    ).fetchall()

    for row in dependent_fields:
        connection.execute(
            f"""
            UPDATE {quote_identifier(row["table_name"])}
            SET {quote_identifier(row["column_name"])} = NULL,
                updated_at = ?
            WHERE {quote_identifier(row["column_name"])} = ?
              AND is_deleted = 0
            """,
            (timestamp, record_id),
        )


def log_change(
    connection: sqlite3.Connection,
    dictionary_slug: str,
    record_id: int,
    *,
    action: str,
    before_payload: dict[str, Any] | None,
    after_payload: dict[str, Any] | None,
) -> None:
    connection.execute(
        """
        INSERT INTO dictionary_record_history (
            dictionary_slug,
            record_id,
            action,
            before_payload,
            after_payload
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            dictionary_slug,
            record_id,
            action,
            json.dumps(before_payload, ensure_ascii=False) if before_payload else None,
            json.dumps(after_payload, ensure_ascii=False) if after_payload else None,
        ),
    )


class DirectoryRequestHandler(BaseHTTPRequestHandler):
    server_version = "Lab8DirectoryModule/1.0"

    def do_GET(self) -> None:
        self.handle_request("GET")

    def do_POST(self) -> None:
        self.handle_request("POST")

    def do_PUT(self) -> None:
        self.handle_request("PUT")

    def do_DELETE(self) -> None:
        self.handle_request("DELETE")

    def log_message(self, format: str, *args: Any) -> None:
        return

    def handle_request(self, method: str) -> None:
        try:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/"):
                self.handle_api(method, parsed.path, parse_qs(parsed.query))
                return

            if method != "GET":
                self.send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED,
                    {"message": "Метод доступен только для API."},
                )
                return

            self.serve_static_asset(parsed.path)
        except NotFoundError as error:
            self.send_json(HTTPStatus.NOT_FOUND, {"message": str(error)})
        except ValidationError as error:
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"message": "Проверьте введённые данные.", "errors": error.errors},
            )
        except json.JSONDecodeError:
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"message": "Тело запроса должно быть корректным JSON."},
            )
        except Exception:
            traceback.print_exc()
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"message": "Внутренняя ошибка сервера."},
            )

    def handle_api(
        self, method: str, path: str, query: dict[str, list[str]]
    ) -> None:
        parts = [part for part in path.split("/") if part]

        if method == "GET" and parts == ["api", "bootstrap"]:
            with get_connection() as connection:
                payload = {
                    "profile": load_profile(),
                    "dictionaries": fetch_dictionary_list(connection),
                }
            self.send_json(HTTPStatus.OK, payload)
            return

        if len(parts) < 3 or parts[1] != "dictionaries":
            raise NotFoundError("API-метод не найден.")

        slug = parts[2]

        if method == "GET" and len(parts) == 3:
            with get_connection() as connection:
                dictionary = load_dictionary(connection, slug, include_options=True)
            self.send_json(
                HTTPStatus.OK, {"dictionary": public_dictionary_payload(dictionary)}
            )
            return

        if len(parts) >= 4 and parts[3] == "records":
            if method == "GET" and len(parts) == 4:
                with get_connection() as connection:
                    dictionary = load_dictionary(connection, slug, include_options=False)
                    records, sort_field, direction = fetch_records(
                        connection,
                        dictionary,
                        sort_field=first_query_value(query, "sort"),
                        direction=first_query_value(query, "direction"),
                    )
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "records": records,
                        "sort": {"field": sort_field, "direction": direction},
                    },
                )
                return

            if method == "POST" and len(parts) == 4:
                payload = self.read_json_body()
                with get_connection() as connection:
                    dictionary = load_dictionary(connection, slug, include_options=False)
                    record = insert_record(connection, dictionary, payload)
                    connection.commit()
                self.send_json(
                    HTTPStatus.CREATED,
                    {"message": "Запись добавлена.", "record": record},
                )
                return

            if len(parts) == 5:
                record_id = parse_record_id(parts[4])
                if method == "GET":
                    with get_connection() as connection:
                        dictionary = load_dictionary(
                            connection, slug, include_options=False
                        )
                        row = fetch_record_row(connection, dictionary, record_id)
                        if row is None:
                            raise NotFoundError("Запись не найдена.")
                        option_maps = build_option_maps(connection, dictionary)
                        record = serialize_record(dictionary, row, option_maps)
                    self.send_json(HTTPStatus.OK, {"record": record})
                    return

                if method == "PUT":
                    payload = self.read_json_body()
                    with get_connection() as connection:
                        dictionary = load_dictionary(
                            connection, slug, include_options=False
                        )
                        record = update_record(connection, dictionary, record_id, payload)
                        connection.commit()
                    self.send_json(
                        HTTPStatus.OK,
                        {"message": "Запись обновлена.", "record": record},
                    )
                    return

                if method == "DELETE":
                    with get_connection() as connection:
                        dictionary = load_dictionary(
                            connection, slug, include_options=False
                        )
                        soft_delete_record(connection, dictionary, record_id)
                        connection.commit()
                    self.send_json(
                        HTTPStatus.OK, {"message": "Запись помечена как удалённая."}
                    )
                    return

        raise NotFoundError("API-метод не найден.")

    def read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        payload = self.rfile.read(content_length).decode("utf-8") if content_length else "{}"
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValidationError({"form": "Тело запроса должно быть JSON-объектом."})
        return data

    def send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_static_asset(self, path: str) -> None:
        relative_path = "index.html" if path in {"", "/", "/index.html"} else path.removeprefix("/")
        asset_path = (STATIC_DIR / relative_path.replace("static/", "", 1)).resolve()
        if not asset_path.exists() or STATIC_DIR.resolve() not in asset_path.parents and asset_path != STATIC_DIR.resolve():
            raise NotFoundError("Файл не найден.")

        content_type, _ = mimetypes.guess_type(asset_path.name)
        body = asset_path.read_bytes()
        self.send_response(HTTPStatus.OK.value)
        self.send_header(
            "Content-Type", f"{content_type or 'application/octet-stream'}; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def first_query_value(query: dict[str, list[str]], key: str) -> str | None:
    values = query.get(key)
    return values[0] if values else None


def parse_record_id(raw_value: str) -> int:
    try:
        return int(raw_value)
    except ValueError as error:
        raise ValidationError({"id": "Идентификатор записи должен быть числом."}) from error


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Лабораторная работа 8: модуль справочников."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Хост для HTTP-сервера.")
    parser.add_argument(
        "--port", type=int, default=8000, help="Порт для HTTP-сервера."
    )
    args = parser.parse_args()

    ensure_database()
    server = ThreadingHTTPServer((args.host, args.port), DirectoryRequestHandler)

    print(f"Приложение запущено: http://{args.host}:{args.port}")
    print("Для остановки нажмите Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
