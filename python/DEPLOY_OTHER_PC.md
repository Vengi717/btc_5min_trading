# Run on another computer (no dev environment)

Build on your development machine, then copy one folder to the other PC. That PC does **not** need Python or any dev tools.

---

## Step 1: Build on your dev machine

**Windows (in `python` folder):**

```bat
build.bat
```

**Linux/Mac (in `python` folder):**

```bash
chmod +x build.sh
./build.sh
```

This creates the folder **`dist/btc5min`** with the executable and everything it needs.

---

## Step 2: Copy to the other computer

Copy the **entire** `dist/btc5min` folder to the other PC (USB, network share, zip, etc.).

Example contents:

- `btc5min.exe` (Windows) or `btc5min` (Mac/Linux)
- `config.py`, `btc_data.py` (so you can change settings without rebuilding)
- Other runtime files (DLLs, Python libs – leave them as-is)
- `.env.example` (template for secrets)

---

## Step 3: Run on the other PC

1. **Optional – live trading:**  
   In the `btc5min` folder, create a file named **`.env`** with:
   ```env
   PRIVATE_KEY=your_polymarket_private_key_here
   ```
   (You can copy `.env.example` and rename it to `.env`, then edit.)

2. **Start the bot:**  
   - **Windows:** Double-click `btc5min.exe` or run it from Command Prompt.  
   - **Mac/Linux:** Open a terminal in that folder and run `./btc5min`.

3. **Optional – change settings:**  
   Edit `config.py` in the same folder (e.g. `BTC_LIVE_TRADING`, `SIM_BUY_PRICE_MIN`) and run the exe again.

No Python or development environment is required on that computer.
