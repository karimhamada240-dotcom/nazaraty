# Nazaraty

Arabic desktop application for frames, orders, receipts, customer records and reports, built with PySide6 and SQLite.

## Getting started

Use an isolated Python environment from the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Run `python app.py`. The demo uses a new Nazaraty-Demo folder under the user profile unless NAZARATY_DATA is set. Set it to a fresh demo location before launching. Contact fields in config.py are blank.

## Project files

- Start with `app.py`.

## Notes

Use sample records only. The package excludes the shop database, invoices and backups.
