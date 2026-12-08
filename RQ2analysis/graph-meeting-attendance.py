#this shows per person the neumber of meeting attended 
import pandas as pd 
import matplotlib.pyplot as plt 

df = pd.read_csv("meeting_attendance.csv")

# Create a bar chart showing the number of meetings attended by each person
# using a log scale in order to mkae it more readable 
cols = df.columns[2]
frequency = (df[cols].value_counts().reindex(range(1,20), fill_value=0))

fig, ax = plt.subplots(figsize=(10, 5))
ax.bar(frequency.index, frequency.values, width=0.8, edgecolor="white")
ax.set_yscale("log")
ax.set_xticks(range(1, 20))
ax.set_xlabel("Number of meetings attended")
ax.set_ylabel("Number of people (log scale)")
ax.set_title("Distribution of meetings attended per person")
ax.grid(True, axis="y", which="both", alpha=.3)

# Label every bar with its count (only 19 bars, so there is room)
for x, y in zip(frequency.index, frequency.values):
    if y > 0:
        ax.text(x, y, str(y), ha="center", va="bottom", fontsize=8)

plt.tight_layout()
plt.savefig("meetings_distribution.png", dpi=200)
plt.show()


