
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "data" / "test"
OUTPUT_FILE = OUTPUT_DIR / "retail_test.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

data = [

    {
        "InvoiceNo": "TEST004", "StockCode": "P004",
        "Description": "Test Product D", "Quantity": 4,
        "InvoiceDate": "2026-01-04 13:00:00",
        "UnitPrice": 8.00, "CustomerID": 1004, "Country": "India",
        "source_record_id": "TEST000004",
        "IsCancellation": False, "HasMissingCustomerID": False,
        "HasMissingDescription": False, "HasNonPositiveQuantity": False,
        "HasNonPositiveUnitPrice": False, "LineAmount": 32.00
    },
    {
        "InvoiceNo": "TEST001", "StockCode": "P001",
        "Description": "Test Product A", "Quantity": 5,
        "InvoiceDate": "2026-01-01 10:00:00",
        "UnitPrice": 10.00, "CustomerID": 1001, "Country": "United Kingdom",
        "source_record_id": "TEST000001",
        "IsCancellation": False, "HasMissingCustomerID": False,
        "HasMissingDescription": False, "HasNonPositiveQuantity": False,
        "HasNonPositiveUnitPrice": False, "LineAmount": 50.00
    },
    {
        "InvoiceNo": "TEST002", "StockCode": "P002",
        "Description": "Test Product B", "Quantity": 3,
        "InvoiceDate": "2026-01-02 11:00:00",
        "UnitPrice": 5.00, "CustomerID": 1002, "Country": "Germany",
        "source_record_id": "TEST000002",
        "IsCancellation": False, "HasMissingCustomerID": False,
        "HasMissingDescription": False, "HasNonPositiveQuantity": False,
        "HasNonPositiveUnitPrice": False, "LineAmount": 15.00
    },
    {
        "InvoiceNo": "TEST003", "StockCode": "P003",
        "Description": "Test Product C", "Quantity": 1,
        "InvoiceDate": "2026-01-03 12:00:00",
        "UnitPrice": 25.00, "CustomerID": None, "Country": "France",
        "source_record_id": "TEST000003",
        "IsCancellation": False, "HasMissingCustomerID": True,
        "HasMissingDescription": False, "HasNonPositiveQuantity": False,
        "HasNonPositiveUnitPrice": False, "LineAmount": 25.00
    }

]

df = pd.DataFrame(data)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
df.to_csv(OUTPUT_FILE, index=False)

print(f"Created test CSV: {OUTPUT_FILE}")
print(f"Rows: {len(df)}")
print(f"Columns: {len(df.columns)}")
print(df[["source_record_id", "InvoiceNo", "LineAmount"]].to_string(index=False))
