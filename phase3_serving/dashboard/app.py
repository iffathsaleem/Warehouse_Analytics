from pathlib import Path

import streamlit as st
import pandas as pd
import plotly.express as px
from azure.cosmos import CosmosClient

# ---------------------------------------
# CONNECT TO AZURE COSMOS DB
# ---------------------------------------

@st.cache_data(ttl=300)
def load_data():

    client = CosmosClient(
        st.secrets["COSMOS_ENDPOINT"],
        credential=st.secrets["COSMOS_KEY"]
    )

    database = client.get_database_client(
        st.secrets["COSMOS_DATABASE"]
    )

    container = database.get_container_client(
        st.secrets["COSMOS_CONTAINER"]
    )

    query = """
    SELECT
        c.id,
        c.product_id,
        c.category,
        c.primary_metric,
        c.secondary_metric,
        c.target_label
    FROM c
    """

    documents = list(
        container.query_items(
            query=query,
            enable_cross_partition_query=True
        )
    )

    return pd.DataFrame(documents)


GOLD_SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "gold_snapshot.parquet"
OFFLINE = "Offline · Gold Parquet"
COSMOS = "Azure Cosmos DB"


@st.cache_data(ttl=300)
def load_snapshot():
    return pd.read_parquet(GOLD_SNAPSHOT, engine="pyarrow")


def render_dashboard(*, offline_only=False):
    # ---------------------------------------
    # PAGE CONFIGURATION
    # ---------------------------------------

    st.set_page_config(
        page_title="Warehouse Analytics",
        page_icon="📦",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # ---------------------------------------
    # DASHBOARD STYLING
    # ---------------------------------------

    st.markdown("""
    <style>

    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }

    [data-testid="stMetric"] {
        border: 1px solid #64748b55;
        border-radius: 12px;
        padding: 18px;
    }

    [data-testid="stMetricValue"] {
        color: #14b8a6;
        font-weight: 600;
    }

    </style>
    """, unsafe_allow_html=True)

    # ---------------------------------------
    # SIDEBAR
    # ---------------------------------------

    st.sidebar.title("📦 Warehouse Analytics")

    st.sidebar.caption(
        "Operational monitoring dashboard"
    )

    st.sidebar.divider()

    source = OFFLINE
    if not offline_only:
        source = st.sidebar.radio("Data source", [COSMOS, OFFLINE])

    if st.sidebar.button("Refresh data"):
        if not offline_only:
            load_data.clear()
        load_snapshot.clear()

    if source == COSMOS:
        try:
            df = load_data()
        except Exception as error:
            st.warning(
                f"Cosmos DB unavailable ({type(error).__name__}). "
                "Showing the historical Gold snapshot."
            )
            source = OFFLINE

    if source == OFFLINE:
        try:
            df = load_snapshot()
        except (OSError, ValueError) as error:
            st.error(f"Cannot read the local Gold snapshot ({type(error).__name__}).")
            st.stop()

    if df.empty:
        st.warning("No product documents found.")
        st.stop()

    # ---------------------------------------
    # WAREHOUSE FILTER
    # ---------------------------------------

    warehouses = ["All Warehouses"] + sorted(
        df["category"].dropna().unique().tolist()
    )

    selected_warehouse = st.sidebar.selectbox(
        "Select warehouse",
        warehouses
    )

    if selected_warehouse == "All Warehouses":
        filtered_df = df.copy()
    else:
        filtered_df = df[
            df["category"] == selected_warehouse
        ].copy()

    st.sidebar.divider()

    st.sidebar.write("**Showing**")
    st.sidebar.write(source)
    if source == COSMOS:
        st.sidebar.caption("WarehouseDB / Products")
    else:
        st.sidebar.caption("Historical product snapshot · January 2024")

    st.sidebar.divider()

    st.sidebar.caption(
        "6DATA006W | Big Data Analytics"
    )

    # ---------------------------------------
    # DASHBOARD HEADER
    # ---------------------------------------

    st.title("Warehouse Operations Dashboard")

    st.caption(
        "Historical inventory and fulfilment · January 2024"
        if source == OFFLINE
        else "Inventory monitoring and order fulfilment analysis"
    )

    st.markdown(
        f"**Selected warehouse:** {selected_warehouse}"
    )

    st.divider()

    # ---------------------------------------
    # KPI CALCULATIONS
    # ---------------------------------------

    total_products = filtered_df["product_id"].nunique()

    total_stock = filtered_df["primary_metric"].sum()

    average_stock = filtered_df["primary_metric"].mean()

    average_fulfilment = filtered_df[
        "secondary_metric"
    ].mean()

    # ---------------------------------------
    # KPI CARDS
    # ---------------------------------------

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Total Products",
            f"{total_products:,}"
        )

    with col2:
        st.metric(
            "Total Stock (units)",
            f"{total_stock:,.0f}"
        )

    with col3:
        st.metric(
            "Average Stock",
            f"{average_stock:,.1f} units"
        )

    with col4:
        st.metric(
            "Average Fulfilment",
            f"{average_fulfilment:,.1f} sec"
        )

    st.divider()

    # ---------------------------------------
    # VISUALISATIONS
    # ---------------------------------------

    left, right = st.columns(2)

    # Chart 1: Secondary metric distribution

    with left:

        st.subheader("Order Fulfilment Distribution")

        st.caption(
            "Distribution of fulfilment times across products"
        )

        histogram = px.histogram(
            filtered_df,
            x="secondary_metric",
            nbins=15,
            labels={
                "secondary_metric": "Fulfilment Time (seconds)"
            },
            color_discrete_sequence=["#0D9488"]
        )

        histogram.update_layout(
            xaxis_title="Fulfilment Time (seconds)",
            yaxis_title="Number of Products",
            bargap=0.08,
            height=420,
            margin=dict(l=10, r=10, t=20, b=20),
            showlegend=False
        )

        histogram.update_traces(
            marker_line_width=1,
            marker_line_color="#0F766E"
        )

        st.plotly_chart(
            histogram,
            width="stretch"
        )

    # Chart 2: Ten lowest-stock products

    with right:

        st.subheader("10 Lowest-Stock Products")

        st.caption(
            "Products with the lowest current stock levels"
        )

        lowest_stock = (
            filtered_df
            .sort_values(
                ["primary_metric", "product_id"]
            )
            .head(10)
            .copy()
        )

        lowest_stock["Product"] = (
            lowest_stock["product_id"]
            + " | "
            + lowest_stock["category"]
        )

        stock_chart = px.bar(
            lowest_stock,
            x="primary_metric",
            y="Product",
            orientation="h",
            text="primary_metric",
            color_discrete_sequence=["#F59E0B"],
            labels={
                "primary_metric": "Current Stock (units)",
                "Product": "Product ID | Warehouse"
            }
        )

        stock_chart.update_layout(
            height=420,
            xaxis_title="Current Stock (units)",
            yaxis_title="Product ID | Warehouse",
            margin=dict(l=10, r=30, t=20, b=20),
            showlegend=False
        )

        stock_chart.update_yaxes(
            autorange="reversed"
        )

        stock_chart.update_traces(
            texttemplate="%{x:.0f}",
            textposition="auto"
        )

        st.plotly_chart(
            stock_chart,
            width="stretch"
        )

    st.divider()

    # ---------------------------------------
    # PRODUCT DETAILS
    # ---------------------------------------

    st.subheader("Product Inventory Details")

    st.caption(
        f"Displaying {len(filtered_df)} product records"
    )

    display_df = filtered_df[
        [
            "product_id",
            "category",
            "primary_metric",
            "secondary_metric",
            "target_label"
        ]
    ].copy()

    display_df.columns = [
        "Product ID",
        "Warehouse",
        "Current Stock (units)",
        "Fulfilment Time (seconds)",
        "Target Label"
    ]

    display_df = display_df.sort_values(
        "Product ID"
    )

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True
    )

    # ---------------------------------------
    # DOWNLOAD FILTERED DATA
    # ---------------------------------------

    csv_data = display_df.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        label="Download filtered inventory",
        data=csv_data,
        file_name="warehouse_inventory.csv",
        mime="text/csv"
    )

    st.divider()

    st.caption(
        f"Warehouse Analytics | {source} | "
        "Latest product snapshot | Big Data Analytics"
    )

if __name__ == "__main__":
    render_dashboard()
