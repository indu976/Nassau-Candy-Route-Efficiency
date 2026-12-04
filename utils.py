import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler

FACTORY_COORDS = {
    "Lot's O' Nuts":     (32.881893, -111.768036),
    "Wicked Choccy's":   (32.076176,  -81.088371),
    "Sugar Shack":       (48.119140,  -96.181150),
    "Secret Factory":    (41.446333,  -90.565487),
    "The Other Factory": (35.117500,  -89.971107),
}

def load_data(path="cleaned.csv"):
    return pd.read_csv(path, parse_dates=["Order Date", "Ship Date"])

def apply_filters(df, start, end, regions, states, modes):
    f = df[(df["Order Date"] >= pd.Timestamp(start)) & (df["Order Date"] <= pd.Timestamp(end))]
    if regions: f = f[f["Region"].isin(regions)]
    if states:  f = f[f["State/Province"].isin(states)]
    if modes:   f = f[f["Ship Mode"].isin(modes)]
    return f

def route_summary(data, route_col, threshold, min_ship=0):
    g = data.groupby(route_col).agg(
        Total_Shipments=("Order ID", "nunique"),
        Avg_Lead_Time=("Lead Time", "mean"),
        Median_Lead_Time=("Lead Time", "median"),
        P90_Lead_Time=("Lead Time", lambda x: x.quantile(0.90)),
        Std_Lead_Time=("Lead Time", "std"),
        Total_Sales=("Sales", "sum"),
        Total_GP=("Gross Profit", "sum"),
    ).reset_index()
    delayed = (data.assign(D=data["Lead Time"] > threshold).groupby(route_col)["D"].mean().mul(100).rename("Delay_Frequency_%").reset_index())
    g = g.merge(delayed, on=route_col)
    g["CV_Lead_Time"] = g["Std_Lead_Time"] / g["Avg_Lead_Time"]
    if len(g) > 1:
        inv = 1 - MinMaxScaler().fit_transform(g["Avg_Lead_Time"].values.reshape(-1, 1)).flatten()
        g["Efficiency_Score"] = (inv * 100).round(2)
    else:
        g["Efficiency_Score"] = 100.0
    g = g.round(3)
    if min_ship > 0: g = g[g["Total_Shipments"] >= min_ship]
    return g

def mode_summary(data):
    return (data.groupby("Ship Mode").agg(
        Shipments=("Order ID", "nunique"),
        Avg_Lead_Time=("Lead Time", "mean"),
        Median_Lead_Time=("Lead Time", "median"),
        P90_Lead_Time=("Lead Time", lambda x: x.quantile(0.90)),
        Avg_Sales=("Sales", "mean"),
        Avg_Cost=("Cost", "mean")
    ).reset_index().round(3))

def state_delay_map(data, threshold):
    return (data.assign(D=data["Lead Time"] > threshold).groupby("State/Province").agg(
        Avg_Lead_Time=("Lead Time", "mean"),
        Delay_Frequency=("D", "mean"),
        Shipments=("Order ID", "nunique")
    ).reset_index().assign(Delay_Frequency=lambda x: (x["Delay_Frequency"]*100).round(1)).round(2))