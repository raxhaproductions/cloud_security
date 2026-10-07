"""Writes customers and messages into an Excel workbook.

* Works with an existing, hand-made sheet: columns are found by header name
  (e.g. "Name", "Mobile", "CNIC No"), missing columns are added at the end.
* A customer is matched by phone number, so the same person is updated, not
  duplicated - even if staff typed the number as 0300-1234567.
* If the file is open in Excel (Windows locks it), changes are queued in a
  ".pending.jsonl" file and written on the next successful save.
"""
import json
import logging
import os
import re
import threading
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from .validators import normalize_phone

log = logging.getLogger(__name__)

# field key -> (column header we create, other header names we recognise)
CUSTOMER_FIELDS = {
    "name": ("Customer Name", ["name", "customer", "full name", "client name"]),
    "phone": ("Phone", ["phone number", "mobile", "mobile number", "contact", "contact no",
                        "whatsapp", "whatsapp number", "cell", "number", "phone no"]),
    "cnic": ("CNIC", ["cnic no", "cnic number", "id card", "nic", "cnic #"]),
    "city": ("City", ["address", "area", "location"]),
    "interest": ("Interest", ["inquiry type", "purpose", "type"]),
    "details": ("Vehicle / Query", ["vehicle", "query", "details", "requirement", "remarks"]),
    "status": ("Status", []),
    "last_message": ("Last Message", []),
    "first_contact": ("First Contact", ["date", "created"]),
    "last_updated": ("Last Updated", ["updated"]),
}

MESSAGE_HEADERS = ["Timestamp", "Phone", "Name", "Direction", "Message"]

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def _norm(header) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", str(header or "").lower()).strip()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class ExcelStore:
    def __init__(self, path: Path, customer_sheet="Customers", messages_sheet="Messages"):
        self.path = Path(path)
        self.customer_sheet = customer_sheet
        self.messages_sheet = messages_sheet
        self.pending_path = self.path.with_name(self.path.name + ".pending.jsonl")
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    # ---------- public API ----------
    def upsert_customer(self, phone: str, **fields) -> bool:
        """Create or update the customer row. Returns True if saved to disk now."""
        return self._submit({"op": "customer", "phone": phone, "fields": fields, "at": _now()})

    def log_message(self, phone: str, name: str, direction: str, text: str) -> bool:
        return self._submit({"op": "message", "phone": phone, "name": name or "",
                             "direction": direction, "text": text, "at": _now()})

    def find_customer(self, phone: str):
        """Return a dict of the customer's row (keyed by field) or None."""
        with self._lock:
            if not self.path.exists():
                return None
            wb = load_workbook(self.path)
            ws = self._customer_ws(wb)
            cols = self._customer_columns(ws)
            row = self._find_row(ws, cols, phone)
            if row is None:
                return None
            return {key: ws.cell(row=row, column=col).value for key, col in cols.items()}

    def flush_pending(self) -> bool:
        with self._lock:
            return self._apply(self._read_pending())

    # ---------- internals ----------
    def _submit(self, op: dict) -> bool:
        with self._lock:
            ops = self._read_pending() + [op]
            if self._apply(ops):
                return True
            with open(self.pending_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(op, ensure_ascii=False) + "\n")
            return False

    def _read_pending(self) -> list:
        if not self.pending_path.exists():
            return []
        ops = []
        with open(self.pending_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    ops.append(json.loads(line))
        return ops

    def _apply(self, ops: list) -> bool:
        if not ops:
            return True
        try:
            wb = load_workbook(self.path) if self.path.exists() else Workbook()
            if not self.path.exists():
                wb.active.title = self.customer_sheet
            ws_c = self._customer_ws(wb)
            ws_m = self._messages_ws(wb)
            cols = self._customer_columns(ws_c)
            for op in ops:
                if op["op"] == "customer":
                    self._write_customer(ws_c, cols, op)
                else:
                    ws_m.append([op["at"], normalize_phone(op["phone"]), op["name"],
                                 op["direction"], op["text"]])
            tmp = self.path.with_name("~tmp_" + self.path.name)
            wb.save(tmp)
            os.replace(tmp, self.path)
        except PermissionError:
            log.warning("Excel file is locked (open in Excel?). Queued %d change(s).", len(ops))
            return False
        except OSError as exc:
            log.error("Could not save Excel file: %s", exc)
            return False
        if self.pending_path.exists():
            self.pending_path.unlink()
        return True

    def _customer_ws(self, wb):
        if self.customer_sheet in wb.sheetnames:
            return wb[self.customer_sheet]
        return wb.create_sheet(self.customer_sheet, 0)

    def _messages_ws(self, wb):
        if self.messages_sheet in wb.sheetnames:
            return wb[self.messages_sheet]
        ws = wb.create_sheet(self.messages_sheet)
        ws.append(MESSAGE_HEADERS)
        self._style_header(ws, [18, 16, 22, 10, 80])
        return ws

    def _customer_columns(self, ws) -> dict:
        """Map field key -> column number, adding any missing headers."""
        headers = {}
        if ws.max_row >= 1:
            for cell in ws[1]:
                if cell.value not in (None, ""):
                    headers[_norm(cell.value)] = cell.column
        empty = not headers
        cols = {}
        for key, (title, aliases) in CUSTOMER_FIELDS.items():
            for candidate in [title] + aliases:
                col = headers.get(_norm(candidate))
                if col and col not in cols.values():
                    cols[key] = col
                    break
        next_col = (max(headers.values()) if headers else 0) + 1
        for key, (title, _) in CUSTOMER_FIELDS.items():
            if key not in cols:
                ws.cell(row=1, column=next_col, value=title)
                cols[key] = next_col
                next_col += 1
        if empty:
            self._style_header(ws, [22, 16, 17, 14, 18, 40, 18, 40, 17, 17])
        return cols

    @staticmethod
    def _style_header(ws, widths):
        from openpyxl.utils import get_column_letter
        for i, cell in enumerate(ws[1]):
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            if i < len(widths):
                ws.column_dimensions[get_column_letter(i + 1)].width = widths[i]
        ws.freeze_panes = "A2"

    @staticmethod
    def _find_row(ws, cols, phone):
        target = normalize_phone(phone)
        col = cols["phone"]
        for row in range(2, ws.max_row + 1):
            value = ws.cell(row=row, column=col).value
            if value is not None and normalize_phone(value) == target:
                return row
        return None

    def _write_customer(self, ws, cols, op):
        row = self._find_row(ws, cols, op["phone"])
        fields = {k: v for k, v in op["fields"].items() if k in cols and v not in (None, "")}
        if row is None:
            row = ws.max_row + 1
            # Skip trailing blank rows left by staff edits.
            while row > 2 and all(c.value in (None, "") for c in ws[row - 1]):
                row -= 1
            fields.setdefault("first_contact", op["at"])
        fields["phone"] = normalize_phone(op["phone"])
        fields["last_updated"] = op["at"]
        for key, value in fields.items():
            cell = ws.cell(row=row, column=cols[key], value=value)
            if key in ("phone", "cnic"):
                cell.number_format = "@"  # keep as text, no 9.23E+11
