# Forest OS: static front-end prototype

One platform for the whole forest lifecycle (plan & health → harvest → transport/supply (LoadProof) → market & compliance → replanting), plus an Authority (B2G) view. Pure HTML/CSS/JS, no build step.

    python site/build_data.py          # refresh site/data.json + data.js + assets/ from the Python modules
    python -m http.server 8600 -d site # then open http://localhost:8600/

* `#alert/W-1001` opens the phone-friendly detail for the QR code. `?still=1` skips the live replay.
* Every number comes from data.js (exported from ledger/wallet/harvest/beetle/kineis/real_cases). Alerts tagged "demo" have no real data behind them yet.
* The evidence-chain toggle re-computes a SHA-256 chain in the browser (crypto.subtle).
* Real Sentinel data · synthetic waybills · demo.
