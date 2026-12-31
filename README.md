# Nazaraty · نظاراتي

An Arabic desktop app for optical shops. Track frames, customer orders, stock and receipts in a local SQLite database.

<img src="assets/logo.png" width="120" alt="Nazaraty">

## Try an order from start to finish

Create a demo frame with one unit in stock. Add a sample customer, create an order for the frame and confirm it. Stock drops to zero. Cancel the order and check that the unit returns to inventory. The included test also checks that a second cancellation cannot add another unit.

```mermaid
flowchart LR
    A[Draft order] --> B[Confirm]
    B --> C[Reserve frame]
    C --> D[Mark ready]
    D --> E[Cancel]
    E --> F[Restore stock once]
```

## Run locally

Use Python 3.11 and PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

```powershell
$env:NAZARATY_DATA = Join-Path $HOME "Nazaraty-Demo"
python app.py
```

Choose a fresh folder for the demo. The app writes its database and backups outside the source tree by default. Keep receipts, exports and real customer data out of Git.

## Where to look

| File | Responsibility |
| --- | --- |
| [app.py](app.py) | Arabic interface, order flow and backups |
| [db.py](db.py) | SQLite schema, stock changes and payment rules |
| [invoice.py](invoice.py) | Receipt layout |
| [config.py](config.py) | Currency and blank contact fields |

## Check the order rules

Run `python -m unittest discover -s tests -v` from the project root. It uses a temporary database and requires only the standard library.
