# LoadProof team update (Sat 28 Nov 2026)

Repo: github.com/baltakysvirgis-cmyk/loadproof (`main` is up to date). Start: `.\run_demo.ps1`, then open `http://localhost:8501/?demo=1`.

## Built and working (offline from cache)
- **Real satellite plot LT1** (Kazlų Rūda forest): Sentinel-2 shows **2.83 ha cut**, intact 2025-11-04, cut seen 2026-03-11. **Sentinel-1 radar** narrows the main canopy loss to **18–21 Dec 2025**. Before/after image and radar chart are on the plot page.
- **Verdict engine:** RED / YELLOW / GREEN, with capacity as a range (200–350 m³/ha). RED for over capacity, no cut seen, loads dated before the cut, and reused paperwork (double spend).
- **Wood wallet (innovation):** each plot is a bank account funded by the satellite (deposit = cut ha × 350 m³/ha), and every waybill is a withdrawal. Rules cover overdraft, backdated loads, double spend and low balance. The ledger is SHA-256 hash-chained, and a "Simulate a forgery" toggle shows the chain break live. LT1 balance: **−1,153 m³**.
- **Phone page via QR** (`?waybill=W-1001`): big verdict, reasons, wallet balance, capacity bar, satellite and radar evidence.
- **Country origin tab** (FAOSTAT + Eurostat Comext, free): Kazakhstan's wood balance is RED (it reports more sawnwood + plywood than its logs can make); Georgia exports plywood but produces none. EU plywood imports from Kazakhstan rose from about 0 to 101,555 t in 2023 after the RU/BY ban.
- **Timber flows tab:** animated Europe map from Eurostat Comext monthly data (logs, sawn, fuel/pellets, plywood): price €/t, seasons, busiest routes, net sources and sinks, harvest per country. Routes are modelled between national hubs; volumes and prices are official.
- **Printable QR waybills:** `make_waybills_pdf.py --demo` (8 waybills, one per verdict type). **Regenerate on the venue Wi-Fi**, because the laptop IP changes.

## Data honesty (say this on stage)
- Satellite data is real; **all waybills and plots A–D are synthetic** and labelled so.
- Country trade and production statistics are real but contain estimates: treat a RED as a lead, not proof.

## In progress: our own sensor + satellite link
- Hardware: **Seeed Grove Beginner Kit (Arduino Uno) + Kinéis KIM1 shield** (direct-to-satellite IoT).
- Step 1 sketch is ready (`hardware/loadtag_check`): OLED, button, accelerometer, temperature/humidity, light and sound. It compiles; upload waits on the **CP210x USB driver** (silabs.com).
- Next: talk to the KIM1 module, then send a first message **outdoors** and check it arrives in the Kinéis portal (account must be active). Then: button press → signed load event → Kinéis → **satellite-verified withdrawal** in the wood wallet.

## Pitch framing
- Core: "Banks audit money. We audit wood." The satellite deposits, waybills withdraw, and laundering shows up as an overdraft.
- Customers: EU importers under **EUDR (applies 30 Dec 2026)**, then enforcement (customs, State Forest Service), then biomass buyers.
- Roadmap / ambition: space + stump + truck as three witnesses; harvester data (StanForD); Kinéis sensors on log piles; own CubeSat; thermal (Landsat now, TRISHNA / LSTM later); weather check for radar frost and storm claims; "central bank for wood" across the EU.
