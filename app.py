import streamlit as st
import plotly.express as px
import pandas as pd
from utils import (load_data, apply_filters, route_summary,
                   mode_summary, state_delay_map, FACTORY_COORDS)

st.set_page_config(page_title="Nassau Candy - Route Efficiency", layout="wide")

@st.cache_data
def get_data():
    df = pd.read_csv("cleaned.csv")
    
    # Fix dates and calculate Lead Time dynamically
    df["Order Date"] = pd.to_datetime(df["Order Date"])
    df["Ship Date"] = pd.to_datetime(df["Ship Date"])
    
    raw_gap = (df["Ship Date"] - df["Order Date"]).dt.days
    years_off = ((raw_gap - 7) // 365).clip(lower=0)
    df["Lead Time"] = raw_gap - (years_off * 365)
    
    # Map Factories dynamically
    factory_map = {
        "Wonka Bar - Nutty Crunch Surprise": "Lot's O' Nuts",
        "Wonka Bar - Fudge Mallows":         "Lot's O' Nuts",
        "Wonka Bar -Scrumdiddlyumptious":    "Lot's O' Nuts",
        "Wonka Bar - Milk Chocolate":        "Wicked Choccy's",
        "Wonka Bar - Triple Dazzle Caramel": "Wicked Choccy's",
        "Laffy Taffy":                       "Sugar Shack",
        "SweeTARTS":                         "Sugar Shack",
        "Nerds":                             "Sugar Shack",
        "Fun Dip":                           "Sugar Shack",
        "Fizzy Lifting Drinks":              "Sugar Shack",
        "Everlasting Gobstopper":            "Secret Factory",
        "Hair Toffee":                       "The Other Factory",
        "Lickable Wallpaper":                "Secret Factory",
        "Wonka Gum":                         "Secret Factory",
        "Kazookles":                         "The Other Factory",
    }
    df["Product Name"] = df["Product Name"].str.strip()
    df["Factory"] = df["Product Name"].map(factory_map).fillna("Unknown")
    
    # Create route columns dynamically
    df["Route_Region"] = df["Factory"] + " -> " + df["Region"]
    df["Route_State"] = df["Factory"] + " -> " + df["State/Province"]
    
    return df

df = get_data()

# ---------------- Sidebar Filters ----------------
with st.sidebar:
    st.header("Filters")
    
    if "reset" not in st.session_state:
        st.session_state.reset = False
        
    def reset_filters():
        st.session_state.reset = True

    st.button("🔄 Reset all filters", on_click=reset_filters, use_container_width=True)

    if st.session_state.reset:
        st.session_state.region_sel = []
        st.session_state.state_sel = []
        st.session_state.mode_sel = []
        st.session_state.reset = False

    regions = st.multiselect("Region", sorted(df["Region"].dropna().unique()), key="region_sel")
    states  = st.multiselect("State",  sorted(df["State/Province"].dropna().unique()), key="state_sel")
    modes   = st.multiselect("Ship Mode", sorted(df["Ship Mode"].unique()), key="mode_sel")
    
    st.divider()
    
    threshold = st.slider("Delay threshold (days)", 174, 185, 179)
    min_ship = st.slider("Min shipments per route", 0, 50, 10)

# Apply logic
date_range = [df["Order Date"].min(), df["Order Date"].max()]
f = apply_filters(df, date_range[0], date_range[1], regions, states, modes)

# ---------------- Main Dashboard ----------------
st.title("Factory -> Customer Shipping Route Efficiency")
st.caption(f"{len(f):,} shipments | {f['Order ID'].nunique():,} orders | threshold = {threshold} days")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avg Lead Time", f"{f['Lead Time'].mean():.1f} d")
c2.metric("Median Lead Time", f"{f['Lead Time'].median():.0f} d")
c3.metric("Delay Frequency", f"{(f['Lead Time'] > threshold).mean()*100:.1f}%")
c4.metric("Active Routes", f"{f['Route_Region'].nunique()}")

tab1, tab2, tab3, tab4 = st.tabs(["Route Efficiency", "Geographic Map", "Ship Mode", "Drill-Down"])

# ---------------- Tab 1 ----------------
with tab1:
    rr = route_summary(f, "Route_Region", threshold, min_ship)
    
    col_head, col_btn = st.columns([3, 1])
    col_head.subheader("Route Leaderboard (ranked by delay frequency)")
    
    csv = rr.to_csv(index=False).encode('utf-8')
    col_btn.download_button(
        label="📥 Download table (CSV)",
        data=csv,
        file_name='route_efficiency.csv',
        mime='text/csv',
    )
    
    st.dataframe(rr.sort_values("Delay_Frequency_%", ascending=False)
                   [["Route_Region","Total_Shipments","Avg_Lead_Time","Delay_Frequency_%","Efficiency_Score"]]
                   .style.background_gradient(subset=["Delay_Frequency_%"], cmap="Reds")
                   .background_gradient(subset=["Avg_Lead_Time"], cmap="RdYlGn_r"),
                 use_container_width=True, height=300, hide_index=True)
                 
    st.subheader("Top 5 Fastest vs Bottom 5 Slowest Routes")
    
    top5 = rr.nsmallest(5, "Avg_Lead_Time").assign(Type="Top 5 (Fastest)")
    bot5 = rr.nlargest(5, "Avg_Lead_Time").assign(Type="Bottom 5 (Slowest)")
    compare_df = pd.concat([top5, bot5])
    
    fig = px.bar(compare_df, x="Avg_Lead_Time", y="Route_Region",
                 orientation="h", color="Type",
                 color_discrete_map={"Top 5 (Fastest)": "#2ecc71", "Bottom 5 (Slowest)": "#e74c3c"},
                 text_auto='.1f')
    fig.update_layout(yaxis={'categoryorder':'total ascending'})
    st.plotly_chart(fig, use_container_width=True)

# ---------------- Tab 2 ----------------
with tab2:
    sm = state_delay_map(f, threshold)
    st.subheader("US Heatmap - Delay Frequency (%)")
    
    if len(sm) == 0:
        st.warning("No data available for current filters.")
    else:
        fig = px.choropleth(sm, locations="State/Province", locationmode="USA-states",
                            color="Delay_Frequency", scope="usa", color_continuous_scale="RdYlGn_r",
                            hover_data=["Shipments","Avg_Lead_Time"])
        fac = pd.DataFrame([{"Factory": k, "lat": v[0], "lon": v[1]} for k, v in FACTORY_COORDS.items()])
        fig.add_scattergeo(locationmode="USA-states", lon=fac["lon"], lat=fac["lat"],
                           text=fac["Factory"], mode="markers+text",
                           marker=dict(size=12, color="black", symbol="star"), 
                           textposition="top center", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(sm.sort_values("Delay_Frequency", ascending=False), use_container_width=True, hide_index=True)

# ---------------- Tab 3 ----------------
with tab3:
    ms = mode_summary(f)
    st.subheader("Ship Mode Comparison")
    if len(ms) == 0:
         st.warning("No data available for current filters.")
    else:
        c1, c2 = st.columns(2)
        c1.plotly_chart(px.bar(ms, x="Ship Mode", y="Avg_Lead_Time", color="Ship Mode", text_auto='.1f'), use_container_width=True)
        c2.plotly_chart(px.box(f, x="Ship Mode", y="Lead Time", color="Ship Mode"), use_container_width=True)
        
        st.subheader("Overall Lead Time Distribution")
        st.caption("Notice how tightly clustered all shipments are between 174 and 185 days.")
        st.plotly_chart(px.histogram(f, x="Lead Time", nbins=50, color_discrete_sequence=['#3498db']), use_container_width=True)
        
        st.dataframe(ms, use_container_width=True, hide_index=True)

# ---------------- Tab 4 ----------------
with tab4:
    if len(f) == 0:
        st.warning("No data available for current filters.")
    else:
        sel_state = st.selectbox("State", sorted(f["State/Province"].unique()))
        sub = f[f["State/Province"] == sel_state]
        st.write(f"**{sel_state}** - {len(sub):,} shipments, avg lead time {sub['Lead Time'].mean():.1f} d, delay {(sub['Lead Time'] > threshold).mean()*100:.1f}%")
        st.plotly_chart(px.histogram(sub, x="Lead Time", color="Ship Mode", barmode="overlay"), use_container_width=True)