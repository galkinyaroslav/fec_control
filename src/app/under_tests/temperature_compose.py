import numpy as np
import pandas as pd
from matplotlib import pyplot as plt

pd.set_option("display.max_rows", None)
pd.set_option("display.max_columns", None)
pd.set_option("display.width", None)
pd.set_option("display.max_colwidth", None)
def process_file(
    filename,
    link_offset=0,
    suffix=""
):
    df = pd.read_excel(filename)

    df = df[["T", "Tsam", "link"]]

    df_avg = (
        df
        .groupby("link", as_index=False)
        .agg({
            "T": ["mean","std"],
            "Tsam": ["mean","std"]

        })
    )

    # смещение link (для 2-го основного файла)
    if link_offset:
        df_avg["link"] = (
            df_avg["link"]
            .str.replace("link", "", regex=False)
            .astype(int)
            .add(link_offset)
            .astype(str)
            .radd("link")
        )

    # суффиксы для spacers
    if suffix:
        df_avg = df_avg.rename(columns={
            "T": f"T{suffix}",
            "Tsam": f"Tsam{suffix}",
        })

    return df_avg

df_main_1 = process_file("/home/yaroslav/Documents/spacers/before_spacers/2025-12-03_19-09-37_N.xlsx")
df_main_2 = process_file("/home/yaroslav/Documents/spacers/before_spacers/2025-12-03_18-52-50_W.xlsx", link_offset=31)

df_main = pd.concat([df_main_1, df_main_2], ignore_index=True)
print(df_main)
df_spacer_1 = process_file("/home/yaroslav/Documents/spacers/with_spacers/2025-12-19_18-20-40_N.xlsx", suffix="_spacers")
df_spacer_2 = process_file("/home/yaroslav/Documents/spacers/with_spacers/2025-12-19_18-36-04_W.xlsx", suffix="_spacers",link_offset=31)
df_spacers = pd.concat([df_spacer_1, df_spacer_2], ignore_index=True)
print(df_spacers)
df_final = (
    df_main
    .merge(df_spacers, on="link")
)

df_final['diff_T'] = df_final['T_spacers']['mean'] - df_final['T']['mean']
df_final['diff_Tsam'] = df_final['Tsam_spacers']['mean'] - df_final['Tsam']['mean']
print(df_final)


df_plot = df_final.copy()

df_plot["link_num"] = (
    df_plot["link"]
    .str.replace("link", "", regex=False)
    .astype(int)
)

df_plot = df_plot.sort_values("link_num")

df_plot.loc[df_plot["link"] == 'link39', "Tsam"] = np.nan
df_plot.loc[df_plot["link"] == 'link39', "Tsam_spacers"] = np.nan

plt.figure()
plt.plot(df_plot["link_num"], df_plot["T"]['mean'], marker="o", label="T")
plt.plot(df_plot["link_num"], df_plot["T_spacers"]['mean'], marker="o", label="T_spacers")
plt.xlabel("link")
plt.ylabel("T, \u00b0C")
plt.title("T vs T_spacers")
plt.ylim(20, 40)
plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/T_vs_T_spacers.png", dpi=300, bbox_inches="tight")
plt.show()

plt.figure()
plt.plot(df_plot["link_num"], df_plot["Tsam"]['mean'], marker="o", label="Tsam")
plt.plot(df_plot["link_num"], df_plot["Tsam_spacers"]['mean'], marker="o", label="Tsam_spacers")
plt.xlabel("link")
plt.ylabel("Tsam, \u00b0C")
plt.title("Tsam vs Tsam_spacers")
plt.ylim(20, 40)
plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/Tsam_vs_Tsam_spacers.png", dpi=300, bbox_inches="tight")
plt.show()

plt.figure()
plt.bar(df_plot["link_num"], df_plot["diff_T"], label="T")
plt.xlabel("link")
plt.ylabel("T, \u00b0C")
plt.title("Diff T")
plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/diff_T.png", dpi=300, bbox_inches="tight")
plt.show()

plt.figure()
plt.bar(df_plot["link_num"], df_plot["diff_Tsam"], label="Tsam")
plt.xlabel("link")
plt.ylabel("Tsam, \u00b0C")
plt.title("Diff Tsam")
plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/diff_Tsam.png", dpi=300, bbox_inches="tight")
plt.show()

plt.figure()
plt.plot(df_plot["link_num"], df_plot["Tsam"]['std'], marker="o", label="Tsam")
plt.plot(df_plot["link_num"], df_plot["Tsam_spacers"]['std'], marker="o", label="Tsam_spacers")
plt.xlabel("link")
plt.ylabel("Tsam, \u00b0C")
plt.title("Tsam and Tsam_spacers STD()")
plt.ylim(0, 0.1)

plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/Tsam_std.png", dpi=300, bbox_inches="tight")
plt.show()

plt.figure()
plt.plot(df_plot["link_num"], df_plot["T"]['std'], marker="o", label="T")
plt.plot(df_plot["link_num"], df_plot["T_spacers"]['std'], marker="o", label="T_spacers")
plt.xlabel("link")
plt.ylabel("T, \u00b0C")
plt.title("T and T_spacers STD()")
plt.ylim(0, 0.1)

plt.legend()
plt.grid(True)
plt.savefig("/home/yaroslav/Documents/spacers/T_std.png", dpi=300, bbox_inches="tight")
plt.show()