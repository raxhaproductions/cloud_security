from openpyxl import Workbook, load_workbook

from autobot.excel_store import ExcelStore


def test_creates_workbook_and_upserts(tmp_path):
    path = tmp_path / "c.xlsx"
    store = ExcelStore(path)
    assert store.upsert_customer("923001234567", name="Ali", status="Registering")
    assert store.upsert_customer("923001234567", cnic="35202-1234567-1")
    assert store.log_message("923001234567", "Ali", "IN", "hello")

    wb = load_workbook(path)
    ws = wb["Customers"]
    assert ws.max_row == 2  # header + one customer, not duplicated
    row = store.find_customer("03001234567")
    assert row["name"] == "Ali"
    assert row["cnic"] == "35202-1234567-1"
    assert row["phone"] == "923001234567"
    assert row["first_contact"]
    assert list(wb["Messages"].iter_rows(values_only=True))[1][1:] == (
        "923001234567", "Ali", "IN", "hello")


def test_uses_existing_staff_sheet(tmp_path):
    path = tmp_path / "staff.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Leads"
    ws.append(["Name", "Mobile", "CNIC No", "Remarks"])
    ws.append(["Usman", "0321-7654321", "35201-1111111-1", "wants Corolla"])
    wb.save(path)

    store = ExcelStore(path, customer_sheet="Leads")
    store.upsert_customer("923217654321", city="Multan", status="New lead")
    store.upsert_customer("923339999999", name="New Person")

    ws = load_workbook(path)["Leads"]
    headers = [c.value for c in ws[1]]
    assert headers[:4] == ["Name", "Mobile", "CNIC No", "Remarks"]
    assert "City" in headers and "Status" in headers
    assert ws.max_row == 3
    usman = store.find_customer("923217654321")
    assert usman["name"] == "Usman" and usman["city"] == "Multan"
    assert usman["details"] == "wants Corolla"


def test_queues_changes_when_file_locked(tmp_path, monkeypatch):
    path = tmp_path / "c.xlsx"
    store = ExcelStore(path)
    store.upsert_customer("923001234567", name="Ali")

    import autobot.excel_store as mod
    real_replace = mod.os.replace

    def locked(*a, **k):
        raise PermissionError("file is open in Excel")

    monkeypatch.setattr(mod.os, "replace", locked)
    assert store.upsert_customer("923001234567", city="Lahore") is False
    assert store.pending_path.exists()

    monkeypatch.setattr(mod.os, "replace", real_replace)
    assert store.flush_pending()
    assert not store.pending_path.exists()
    assert store.find_customer("923001234567")["city"] == "Lahore"
