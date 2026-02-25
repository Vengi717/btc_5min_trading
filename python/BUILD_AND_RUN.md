# Run BTC 5min bot on any system

Three ways to run the bot anywhere.

---

## 1. Run with Python (any OS with Python 3.10+)

**One-time setup (any system):**

```bash
cd python
pip install -r requirements.txt
cp .env.example .env   # then edit .env and set PRIVATE_KEY if using live trading
```

**Run:**

| System    | Command |
|----------|---------|
| Windows  | Double-click `run_btc_5min.bat` or in cmd: `run_btc_5min.bat` |
| Linux/Mac | `chmod +x run_btc_5min.sh` then `./run_btc_5min.sh`, or `python main_btc_5min.py` |

Or from the `python` folder:

```bash
python main_btc_5min.py
```

The run scripts (`run_btc_5min.sh` / `run_btc_5min.bat`) change into the correct directory for you, so you can copy the whole project anywhere and run.

---

## 2. Run with Docker (same on Windows, Mac, Linux)

No need to install Python on the machine; only Docker is required.

**From the project root (parent of `python/`):**

```bash
docker build -t btc5min .
docker run --env-file python/.env -it btc5min
```

To pass env vars manually instead of a file:

```bash
docker run -e PRIVATE_KEY=your_key_here -it btc5min
```

---

## 3. Build a standalone executable (optional)

Use PyInstaller so the target machine does not need Python. The exe must run from the `python` folder so it can load `config.py`, `btc_data.py`, and `.env`.

**One-time install:**

```bash
pip install pyinstaller
```

**From the `python` folder:**

```bash
cd python
pyinstaller --onefile --name btc5min main_btc_5min.py
```

**Run on any machine:**

1. Copy the whole `python` folder to the target (with `config.py`, `btc_data.py`, `.env`).
2. Copy `dist/btc5min.exe` (Windows) or `dist/btc5min` (Mac/Linux) into that `python` folder.
3. From that folder run `btc5min.exe` or `./btc5min`.

The executable will find `config.py` and `btc_data.py` in the same directory.

---

## Summary

| Goal              | Use |
|-------------------|-----|
| Same machine, have Python | 1. Run with Python + run script |
| Any machine, have Docker | 2. Docker build + run |
| No Python on target     | 3. PyInstaller executable or 2. Docker |
