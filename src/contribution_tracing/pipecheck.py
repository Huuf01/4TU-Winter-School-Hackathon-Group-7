"""Check: is Toronto's sewer-gravity-mains file usable as a one-way graph? Prints counts only.
Usage: python pipecheck.py <raw>"""
import sys
from pathlib import Path
import numpy as np, pandas as pd, pyogrio

raw = Path(sys.argv[1])
df = pyogrio.read_dataframe(raw / "sewer-gravity-mains/sewer-gravity-main-2952.gpkg", read_geometry=False)
df.columns = [c.replace("Sewer Gravity ", "") for c in df.columns]
df = df.rename(columns={"Upstream Maintenance Hole": "us", "Downstream Maintenance Hole": "ds", "Flow Type": "ft", "Structure Type": "st",
                        "Diameter": "d", "Upstream Elevation": "ue", "Downstream Elevation": "de", "Measured Length": "len"})
for c in ("ue", "de"):
    df[c] = pd.to_numeric(df[c], errors="coerce")
n = len(df)
print("pipes", n)
print("us missing/None:", (df.us.isna() | df.us.isin(["None", ""])).sum(), " ds missing/None:", (df.ds.isna() | df.ds.isin(["None", ""])).sum(), " us==ds:", (df.us == df.ds).sum())
print("id prefixes us:", df.us.str[:2].value_counts().head(8).to_dict())
print("id prefixes ds:", df.ds.str[:2].value_counts().head(8).to_dict())
both = df.ue.notna() & df.de.notna()
print("both inverts:", round(both.mean(), 3), " of those us>ds:", round((df.ue[both] > df.de[both]).mean(), 3), " equal:", round((df.ue[both] == df.de[both]).mean(), 3),
      " us<ds:", round((df.ue[both] < df.de[both]).mean(), 3), " inverts<=30 m:", int(((df.ue <= 30) | (df.de <= 30)).sum()))
print("diameter missing or 0:", int((df.d.isna() | (df.d <= 0)).sum()), " length<=0:", int((df.len <= 0).sum()))
print(pd.crosstab(df.ft, df.st).to_string())
# what leaves each downstream manhole, by flow type of the incoming pipe
out_by_mh = df.groupby("us").ft.agg(lambda s: tuple(sorted(set(s))))
df["out_types"] = df.ds.map(out_by_mh)
for ft in ("Storm", "Combined", "SAN", "CSO", "SCSO"):
    x = df[df.ft == ft]
    vc = x.out_types.map(lambda t: "END" if not isinstance(t, tuple) else "+".join(t)).value_counts()
    print(f"\n{ft} ({len(x)}): what starts at its downstream manhole:", vc.head(8).to_dict())
ends = df[(df.ft.isin(["Storm", "Combined"])) & df.out_types.isna()]
print("\nends of Storm/Combined: ds id prefix", ends.ds.str[:2].value_counts().head(8).to_dict())
print("out-degree of manholes (all types):", df.groupby("us").size().value_counts().head(6).to_dict())
