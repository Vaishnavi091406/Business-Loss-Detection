import io
from services.data_processor import inspect_csv, process_and_store_csv


def test_csv_upload_and_flexible_mapping(client, tmp_path):
    csv_content = (
        "order_date,item,dept,qty,unit_price,buying_price,opex\n"
        "2026-01-10,Widget A,Gadgets,10,500,300,400\n"
        "2026-02-10,Widget B,Gadgets,5,200,250,300\n"
    )
    resp = client.post(
        "/api/upload/preview",
        data={"file": (io.BytesIO(csv_content.encode("utf-8")), "flexible.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["is_valid"] is True
    assert data["mapping"]["product_name"] == "item"
    assert data["mapping"]["quantity"] == "qty"
    assert data["mapping"]["selling_price"] == "unit_price"
    assert data["mapping"]["unit_cost"] == "buying_price"

    proc_resp = client.post(
        "/api/upload/process",
        json={"temp_token": data["temp_token"], "original_filename": "flexible.csv"},
    )
    assert proc_resp.status_code == 200
    proc_data = proc_resp.get_json()
    assert proc_data["valid_rows"] == 2


def test_invalid_file_handling(client):
    resp = client.post(
        "/api/upload/preview",
        data={"file": (io.BytesIO(b"not a csv"), "bad.txt")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert "Only .csv files" in resp.get_json()["error"]


def test_data_validation_missing_and_invalid_rows(tmp_path):
    bad_csv = tmp_path / "dirty.csv"
    bad_csv.write_text(
        "date,product_name,quantity,selling_price,unit_cost\n"
        "2026-01-01,Item1,10,100,60\n"
        "2026-01-01,Item1,10,100,60\n"
        "bad-date,Item2,-5,100,60\n"
        "2026-01-05,,5,100,60\n",
        encoding="utf-8",
    )
    info = inspect_csv(str(bad_csv))
    assert info["row_count"] == 4
    assert info["duplicate_rows_count"] == 1
    assert info["invalid_rows_count"] == 2
    assert info["valid_rows"] == 2
    assert any("operating expense" in l.lower() for l in info["limitations"])
