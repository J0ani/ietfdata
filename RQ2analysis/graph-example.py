import os
import sys
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from pathlib              import Path
from ietfdata.datatracker import *
from ietfdata.rfcindex    import *

ri = RFCIndex(rfc_index="C:/Users/joani/Level-4/IETF_Data/ietfdata/archive/rfc-index.xml")

rfcs_per_year = {}

for rfc in ri.rfcs():
    if rfc.year not in rfcs_per_year:
        rfcs_per_year[rfc.year] = 0
    rfcs_per_year[rfc.year] += 1

print("# year rfcs rfc_cumulative authors")

years = list(range(1969, 2026))
counts = [rfcs_per_year.get(y,0) for y in years]

cumulative, total = [], 0 
for c in counts:
    total += c
    cumulative.append(total)

fig, ax1 = plt.subplots(figsize=(12, 6))

ax1.bar(years, counts, color="steelblue", label="RFCs per year")
ax1.set_xlabel("Year")
ax1.set_ylabel("RFCs published per year")

ax2 = ax1.twinx()
ax2.plot(years, cumulative, color="darkorange", label="Cumulative RFCs")
ax2.set_ylabel("Cumulative RFCs")

fig.legend(loc="upper left", bbox_to_anchor=(0.08, 0.92))
plt.title("RFCs published per year")
plt.tight_layout()
plt.savefig("rfcs_per_year.png", dpi=150)
plt.show()