"""Download the public datasets (all hosted on GitHub, refreshed daily by their owners).

Two independent AMFI-sourced NAV histories are merged because each has holes the other fills.
"""
import pathlib, time, urllib.request
import zstandard

RAW = "https://raw.githubusercontent.com/"
FILES = {f"nav_part_{i}.parquet": RAW + f"aswinv90/indian-market-historical-data/main/data/MF/nav_part_{i}.parquet"
         for i in range(10)}
FILES["schemes.csv"] = RAW + "InertExpert2911/Mutual_Fund_Data/main/mutual_fund_data.csv"
FILES["ter.csv"] = RAW + "captn3m0/india-mutual-fund-ter-tracker/main/data.csv"
FILES["funds.db.zst"] = "https://github.com/captn3m0/historical-mf-data/releases/latest/download/funds.db.zst"

out = pathlib.Path(__file__).resolve().parent.parent / "data"
out.mkdir(exist_ok=True)
for name, url in FILES.items():
    for attempt in range(4):
        try:
            urllib.request.urlretrieve(url, out / name)
            break
        except OSError as err:           # network hiccup: wait and try again
            if attempt == 3:
                raise
            print("retrying", name, err)
            time.sleep(30 * (attempt + 1))
    print("downloaded", name)
with open(out / "funds.db.zst", "rb") as src, open(out / "funds.db", "wb") as dst:
    zstandard.ZstdDecompressor().copy_stream(src, dst)
(out / "funds.db.zst").unlink()
