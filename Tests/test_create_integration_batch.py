
import csv

from copy import deepcopy
from decimal import Decimal

import pytest

from SRC import create_integration_batch as generator


# ==================================================
# 1. TEMPORARY FILE CONFIGURATION
# ==================================================

@pytest.fixture(autouse=True)
def safe_paths(tmp_path, monkeypatch):

    source = tmp_path / "source.csv"

    output = (
        tmp_path
        / "generated"
        / "integration_batch.csv"
    )

    monkeypatch.setattr(
        generator,
        "SOURCE_CSV",
        source,
    )

    monkeypatch.setattr(
        generator,
        "OUTPUT_CSV",
        output,
    )

    monkeypatch.setattr(
        generator,
        "EXPECTED_SOURCE_ROWS",
        3,
    )

    return source, output


# ==================================================
# 2. SAMPLE SOURCE RECORDS
# ==================================================

@pytest.fixture
def fieldnames():

    return [
        "InvoiceNo",
        "StockCode",
        "Description",
        "Quantity",
        "InvoiceDate",
        "UnitPrice",
        "CustomerID",
        "Country",
        "source_record_id",
        "IsCancellation",
        "HasMissingCustomerID",
        "HasMissingDescription",
        "HasNonPositiveQuantity",
        "HasNonPositiveUnitPrice",
        "LineAmount",
    ]


@pytest.fixture
def selected():

    records = {}

    values = [
        ("SRC000001", 6, "2.5500"),
        ("SRC000002", 6, "3.3900"),
        ("SRC000003", 8, "2.7500"),
    ]

    for source_id, quantity, price in values:

        records[source_id] = {
            "InvoiceNo": "536365",
            "StockCode": "A001",
            "Description": "Test product",
            "Quantity": str(quantity),
            "InvoiceDate": "2010-12-01 08:26:00",
            "UnitPrice": price,
            "CustomerID": "17850",
            "Country": "United Kingdom",
            "source_record_id": source_id,
            "IsCancellation": "False",
            "HasMissingCustomerID": "False",
            "HasMissingDescription": "False",
            "HasNonPositiveQuantity": "False",
            "HasNonPositiveUnitPrice": "False",
            "LineAmount": str(
                (
                    Decimal(quantity)
                    * Decimal(price)
                ).quantize(Decimal("0.0001"))
            ),
        }

    return records


def write_source(path, fieldnames, records):

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(records)


@pytest.fixture
def valid_source(
    safe_paths,
    fieldnames,
    selected,
):

    source, output = safe_paths

    write_source(
        source,
        fieldnames,
        selected.values(),
    )

    return source


@pytest.fixture
def batch(selected):

    return generator.build_batch(selected)


# ==================================================
# 3. SOURCE CSV VALIDATION
# ==================================================

def test_read_valid_source(
    valid_source,
    fieldnames,
    selected,
):

    actual_fields, actual_records = (
        generator.read_source_records()
    )

    assert actual_fields == fieldnames

    assert actual_records == selected


def test_missing_source_file():

    with pytest.raises(
        FileNotFoundError,
        match="Source CSV not found",
    ):

        generator.read_source_records()


def test_empty_source_file(safe_paths):

    source, output = safe_paths

    source.write_text(
        "",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Source CSV has no header",
    ):

        generator.read_source_records()


@pytest.mark.parametrize(
    "schema_error",
    [
        "missing",
        "extra",
        "duplicate",
        "incorrect",
    ],
)
def test_invalid_source_schema(
    safe_paths,
    fieldnames,
    schema_error,
):

    source, output = safe_paths

    headers = fieldnames.copy()

    if schema_error == "missing":

        headers.remove("Quantity")

    elif schema_error == "extra":

        headers.append("UnexpectedColumn")

    elif schema_error == "duplicate":

        headers[-1] = "Quantity"

    else:

        headers[-1] = "IncorrectColumn"

    source.write_text(
        ",".join(headers) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Unexpected source CSV schema",
    ):

        generator.read_source_records()


@pytest.mark.parametrize(
    "source_id",
    [
        "",
        "SRC000002",
        "SRC999999",
        "TEST000001",
        "INVALID",
    ],
)
def test_invalid_source_id_sequence(
    safe_paths,
    fieldnames,
    selected,
    source_id,
):

    source, output = safe_paths

    records = list(selected.values())

    records[0]["source_record_id"] = source_id

    write_source(
        source,
        fieldnames,
        records,
    )

    with pytest.raises(
        ValueError,
        match="Unexpected source ID sequence",
    ):

        generator.read_source_records()


def test_duplicate_source_ids(
    safe_paths,
    fieldnames,
    selected,
):

    source, output = safe_paths

    records = list(selected.values())

    records[1]["source_record_id"] = "SRC000001"

    write_source(
        source,
        fieldnames,
        records,
    )

    with pytest.raises(
        ValueError,
        match="Unexpected source ID sequence",
    ):

        generator.read_source_records()


@pytest.mark.parametrize(
    "expected_count",
    [2, 4, 536641],
)
def test_unexpected_source_count(
    valid_source,
    monkeypatch,
    expected_count,
):

    monkeypatch.setattr(
        generator,
        "EXPECTED_SOURCE_ROWS",
        expected_count,
    )

    with pytest.raises(
        ValueError,
        match="Unexpected source count",
    ):

        generator.read_source_records()


def test_header_only_source(
    safe_paths,
    fieldnames,
):

    source, output = safe_paths

    write_source(
        source,
        fieldnames,
        [],
    )

    with pytest.raises(
        ValueError,
        match="Unexpected source count",
    ):

        generator.read_source_records()


def test_required_source_records_missing(
    safe_paths,
    fieldnames,
    selected,
    monkeypatch,
):

    source, output = safe_paths

    records = [
        selected["SRC000001"],
        selected["SRC000002"],
    ]

    monkeypatch.setattr(
        generator,
        "EXPECTED_SOURCE_ROWS",
        2,
    )

    write_source(
        source,
        fieldnames,
        records,
    )

    with pytest.raises(
        ValueError,
        match="Required source records were not found",
    ):

        generator.read_source_records()


def test_only_required_records_selected(
    safe_paths,
    fieldnames,
    selected,
    monkeypatch,
):

    source, output = safe_paths

    fourth = selected["SRC000003"].copy()

    fourth["source_record_id"] = "SRC000004"

    records = [
        *selected.values(),
        fourth,
    ]

    monkeypatch.setattr(
        generator,
        "EXPECTED_SOURCE_ROWS",
        4,
    )

    write_source(
        source,
        fieldnames,
        records,
    )

    actual_fields, actual_records = (
        generator.read_source_records()
    )

    assert len(actual_records) == 3

    assert "SRC000004" not in actual_records


# ==================================================
# 4. QUANTITY AND DERIVED AMOUNT VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "quantity, expected_amount",
    [
        (1, "2.5500"),
        (5, "12.7500"),
        (10, "25.5000"),
        (100, "255.0000"),
    ],
)
def test_set_quantity(
    selected,
    quantity,
    expected_amount,
):

    row = selected["SRC000001"].copy()

    result = generator.set_quantity(
        row,
        quantity,
    )

    assert result["Quantity"] == str(quantity)

    assert result["LineAmount"] == expected_amount

    assert result["HasNonPositiveQuantity"] == "False"


@pytest.mark.parametrize(
    "quantity",
    [0, -1, -100],
)
def test_invalid_fixture_quantity(
    selected,
    quantity,
):

    row = selected["SRC000001"].copy()

    with pytest.raises(
        ValueError,
        match="Fixture quantity must be positive",
    ):

        generator.set_quantity(
            row,
            quantity,
        )


def test_quantity_flag_corrected(selected):

    row = selected["SRC000001"].copy()

    row["HasNonPositiveQuantity"] = "True"

    result = generator.set_quantity(
        row,
        10,
    )

    assert result["HasNonPositiveQuantity"] == "False"


def test_quantity_preserves_other_fields(selected):

    original = selected["SRC000001"].copy()

    updated = generator.set_quantity(
        original.copy(),
        10,
    )

    changed_fields = {
        "Quantity",
        "LineAmount",
        "HasNonPositiveQuantity",
    }

    for column in original:

        if column not in changed_fields:

            assert updated[column] == original[column]


# ==================================================
# 5. SYNTHETIC RECORD GENERATION
# ==================================================

@pytest.fixture
def new_record():

    return generator.create_new_record(
        source_id="SRC536642",
        invoice_no="990001",
        stock_code="INT001",
        description="Integration Test Product A",
        quantity=5,
        unit_price="20.0000",
        customer_id=99991,
    )


def test_new_record_schema(new_record):

    assert len(new_record) == 15

    assert set(new_record) == generator.REQUIRED_COLUMNS


def test_new_record_identity(new_record):

    assert new_record["source_record_id"] == "SRC536642"

    assert new_record["InvoiceNo"] == "990001"

    assert new_record["StockCode"] == "INT001"

    assert new_record["CustomerID"] == "99991"


def test_new_record_business_values(new_record):

    assert new_record["Quantity"] == "5"

    assert new_record["UnitPrice"] == "20.0000"

    assert new_record["LineAmount"] == "100.0000"

    assert new_record["Country"] == "United Kingdom"

    assert (
        new_record["InvoiceDate"]
        == "2011-12-10 10:00:00"
    )


def test_new_record_quality_flags(new_record):

    flags = [
        "IsCancellation",
        "HasMissingCustomerID",
        "HasMissingDescription",
        "HasNonPositiveQuantity",
        "HasNonPositiveUnitPrice",
    ]

    for flag in flags:

        assert new_record[flag] == "False"


@pytest.mark.parametrize(
    "quantity, price, expected",
    [
        (3, "15.0000", "45.0000"),
        (2, "0.1250", "0.2500"),
        (7, "2.5500", "17.8500"),
        (10, "0.1000", "1.0000"),
    ],
)
def test_new_record_amount_calculation(
    quantity,
    price,
    expected,
):

    record = generator.create_new_record(
        source_id="SRC536642",
        invoice_no="990001",
        stock_code="INT001",
        description="Test product",
        quantity=quantity,
        unit_price=price,
        customer_id=99991,
    )

    assert record["LineAmount"] == expected


# ==================================================
# 6. MIXED BATCH GENERATION
# ==================================================

def test_batch_record_count(batch):

    assert len(batch) == 5


def test_batch_source_ids(batch):

    assert [
        row["source_record_id"]
        for row in batch
    ] == [
        "SRC000001",
        "SRC000002",
        "SRC000003",
        "SRC536642",
        "SRC536643",
    ]


def test_batch_unique_ids(batch):

    ids = {
        row["source_record_id"]
        for row in batch
    }

    assert len(ids) == 5


def test_first_updated_record(batch):

    assert batch[0]["Quantity"] == "10"

    assert batch[0]["LineAmount"] == "25.5000"


def test_second_updated_record(batch):

    assert batch[1]["Quantity"] == "12"

    assert batch[1]["LineAmount"] == "40.6800"


def test_unchanged_record(batch, selected):

    assert batch[2] == selected["SRC000003"]


def test_first_inserted_record(batch):

    assert batch[3]["source_record_id"] == "SRC536642"

    assert batch[3]["Quantity"] == "5"

    assert batch[3]["LineAmount"] == "100.0000"


def test_second_inserted_record(batch):

    assert batch[4]["source_record_id"] == "SRC536643"

    assert batch[4]["Quantity"] == "3"

    assert batch[4]["LineAmount"] == "45.0000"


def test_batch_does_not_modify_original(selected):

    before = deepcopy(selected)

    generator.build_batch(selected)

    assert selected == before


def test_batch_deterministic(selected):

    first = generator.build_batch(selected)

    second = generator.build_batch(selected)

    assert first == second


def test_batch_records_are_independent(
    batch,
    selected,
):

    batch[2]["Description"] = "Modified"

    assert (
        selected["SRC000003"]["Description"]
        == "Test product"
    )


# ==================================================
# 7. GENERATED BATCH VALIDATION
# ==================================================

def test_valid_batch(batch, selected):

    generator.validate_batch(
        batch,
        selected,
    )


@pytest.mark.parametrize(
    "error_type",
    [
        "wrong_id",
        "duplicate_id",
        "missing_record",
        "extra_record",
        "wrong_order",
    ],
)
def test_invalid_batch_ids(
    batch,
    selected,
    error_type,
):

    if error_type == "wrong_id":

        batch[0]["source_record_id"] = "SRC999999"

    elif error_type == "duplicate_id":

        batch[1]["source_record_id"] = "SRC000001"

    elif error_type == "missing_record":

        batch.pop()

    elif error_type == "extra_record":

        batch.append(batch[0].copy())

    else:

        batch[0], batch[1] = batch[1], batch[0]

    with pytest.raises(
        ValueError,
        match="Unexpected integration batch IDs",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


def test_first_update_has_no_changes(
    batch,
    selected,
):

    batch[0] = selected["SRC000001"].copy()

    with pytest.raises(
        ValueError,
        match="First update contains no changes",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


def test_second_update_has_no_changes(
    batch,
    selected,
):

    batch[1] = selected["SRC000002"].copy()

    with pytest.raises(
        ValueError,
        match="Second update contains no changes",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


def test_unchanged_record_was_modified(
    batch,
    selected,
):

    batch[2]["Description"] = "Modified"

    with pytest.raises(
        ValueError,
        match="Unchanged record was modified",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


@pytest.mark.parametrize(
    "schema_error",
    ["missing", "extra"],
)
def test_invalid_batch_record_schema(
    batch,
    selected,
    schema_error,
):

    if schema_error == "missing":

        del batch[3]["Quantity"]

    else:

        batch[3]["UnexpectedColumn"] = "invalid"

    with pytest.raises(
        ValueError,
        match="Unexpected batch record schema",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


@pytest.mark.parametrize(
    "record_index",
    [0, 1, 3, 4],
)
def test_incorrect_line_amount(
    batch,
    selected,
    record_index,
):

    batch[record_index]["LineAmount"] = "999999.0000"

    with pytest.raises(
        ValueError,
        match="Incorrect line amount",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


def test_line_amount_within_tolerance(
    batch,
    selected,
):

    batch[0]["LineAmount"] = "25.50000001"

    generator.validate_batch(
        batch,
        selected,
    )


def test_line_amount_outside_tolerance(
    batch,
    selected,
):

    batch[0]["LineAmount"] = "25.50000002"

    with pytest.raises(
        ValueError,
        match="Incorrect line amount",
    ):

        generator.validate_batch(
            batch,
            selected,
        )


# ==================================================
# 8. CSV OUTPUT SAFETY
# ==================================================

def test_write_batch(
    safe_paths,
    fieldnames,
    batch,
):

    source, output = safe_paths

    generator.write_batch(
        fieldnames,
        batch,
    )

    assert output.is_file()

    with output.open(
        encoding="utf-8",
        newline="",
    ) as file:

        actual = list(csv.DictReader(file))

    assert actual == batch


def test_output_directory_created(
    safe_paths,
    fieldnames,
    batch,
):

    source, output = safe_paths

    assert not output.parent.exists()

    generator.write_batch(
        fieldnames,
        batch,
    )

    assert output.parent.is_dir()


def test_original_source_not_modified(
    valid_source,
    fieldnames,
    batch,
):

    before = valid_source.read_bytes()

    generator.write_batch(
        fieldnames,
        batch,
    )

    assert valid_source.read_bytes() == before


def test_source_overwrite_rejected(
    valid_source,
    fieldnames,
    batch,
    monkeypatch,
):

    before = valid_source.read_bytes()

    monkeypatch.setattr(
        generator,
        "OUTPUT_CSV",
        valid_source,
    )

    with pytest.raises(
        RuntimeError,
        match="Safety stop",
    ):

        generator.write_batch(
            fieldnames,
            batch,
        )

    assert valid_source.read_bytes() == before


def test_repeat_write_is_deterministic(
    safe_paths,
    fieldnames,
    batch,
):

    source, output = safe_paths

    generator.write_batch(
        fieldnames,
        batch,
    )

    before = output.read_bytes()

    generator.write_batch(
        fieldnames,
        batch,
    )

    assert output.read_bytes() == before


def test_csv_special_characters(
    safe_paths,
    fieldnames,
    batch,
):

    source, output = safe_paths

    batch[3]["Description"] = (
        'Café, "Special Product"\nSecond line'
    )

    generator.write_batch(
        fieldnames,
        batch,
    )

    with output.open(
        encoding="utf-8",
        newline="",
    ) as file:

        actual = list(csv.DictReader(file))

    assert actual == batch


# ==================================================
# 9. COMPLETE FIXTURE GENERATION WORKFLOW
# ==================================================

def test_main_success(
    valid_source,
    safe_paths,
    capsys,
):

    source, output = safe_paths

    before = source.read_bytes()

    generator.main()

    captured = capsys.readouterr().out

    assert output.is_file()

    assert "Total records: 5" in captured

    assert "Expected inserts: 2" in captured

    assert "Expected updates: 2" in captured

    assert "Expected skips: 1" in captured

    assert (
        "INTEGRATION BATCH GENERATION PASSED."
        in captured
    )

    assert source.read_bytes() == before

    with output.open(
        encoding="utf-8",
        newline="",
    ) as file:

        records = list(csv.DictReader(file))

    assert len(records) == 5


def test_main_failure_does_not_create_output(
    safe_paths,
):

    source, output = safe_paths

    with pytest.raises(FileNotFoundError):

        generator.main()

    assert not output.exists()


def test_main_validation_failure(
    valid_source,
    safe_paths,
    monkeypatch,
):

    source, output = safe_paths

    def reject_batch(batch, selected):

        raise ValueError("Batch validation failed")

    monkeypatch.setattr(
        generator,
        "validate_batch",
        reject_batch,
    )

    with pytest.raises(
        ValueError,
        match="Batch validation failed",
    ):

        generator.main()

    assert not output.exists()
