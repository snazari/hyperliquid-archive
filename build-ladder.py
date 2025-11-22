import pandas as pd
import numpy as np
import plotly.graph_objs as go

def build_uniform_ladder_for_snapshot(
    df_snapshot: pd.DataFrame,
    tick_size: float = 1.0,
    n_levels_each_side: int = 30,
) -> pd.DataFrame:
    """
    Build a uniform price ladder for a single order book snapshot.

    df_snapshot columns: ['coin','side','level','px','sz','n','event_time_ms','event_time',...]
    Returns:
        DataFrame with:
            event_time, event_time_ms, price,
            bid_sz, ask_sz, bid_n, ask_n, dist_from_mid
    """
    df = df_snapshot.copy()
    df = df[df["side"].isin(["bid", "ask"])]

    if df.empty:
        raise ValueError("Snapshot is empty or missing bid/ask rows.")

    # best bid / best ask from snapshot
    best_bid = df.loc[df["side"] == "bid", "px"].max()
    best_ask = df.loc[df["side"] == "ask", "px"].min()

    if pd.isna(best_bid) or pd.isna(best_ask):
        raise ValueError("Snapshot must contain both bid and ask sides.")

    mid = (best_bid + best_ask) / 2.0

    event_time = df["event_time"].iloc[0]
    event_time_ms = df["event_time_ms"].iloc[0]

    # price grid bounds around mid
    lower_bound = mid - n_levels_each_side * tick_size
    upper_bound = mid + n_levels_each_side * tick_size

    lower_bound = tick_size * np.floor(lower_bound / tick_size)
    upper_bound = tick_size * np.floor(upper_bound / tick_size)

    prices = np.arange(lower_bound, upper_bound + tick_size, tick_size)

    # aggregate snapshot by (side, price)
    agg = (
        df.groupby(["side", "px"])
        .agg(
            sz_sum=("sz", "sum"),
            n_sum=("n", "sum"),
        )
        .reset_index()
    )

    bid_sz_map, bid_n_map = {}, {}
    ask_sz_map, ask_n_map = {}, {}

    for _, row in agg.iterrows():
        side = row["side"]
        px = float(row["px"])
        sz_sum = float(row["sz_sum"])
        n_sum = int(row["n_sum"])

        if side == "bid":
            bid_sz_map[px] = bid_sz_map.get(px, 0.0) + sz_sum
            bid_n_map[px] = bid_n_map.get(px, 0) + n_sum
        else:
            ask_sz_map[px] = ask_sz_map.get(px, 0.0) + sz_sum
            ask_n_map[px] = ask_n_map.get(px, 0) + n_sum

    rows = []
    for p in prices:
        rows.append(
            {
                "event_time": event_time,
                "event_time_ms": event_time_ms,
                "price": p,
                "bid_sz": bid_sz_map.get(p, 0.0),
                "ask_sz": ask_sz_map.get(p, 0.0),
                "bid_n": bid_n_map.get(p, 0),
                "ask_n": ask_n_map.get(p, 0),
                "dist_from_mid": p - mid,
            }
        )

    ladder = pd.DataFrame(rows)
    return ladder

def build_uniform_ladders_for_all(
    df_book: pd.DataFrame,
    tick_size: float = 1.0,
    n_levels_each_side: int = 30,
) -> pd.DataFrame:
    """
    For each snapshot (event_time_ms), build a uniform price ladder
    and stack them into a single DataFrame.
    """
    ladders = []

    for t, snap in df_book.groupby("event_time_ms"):
        ladder = build_uniform_ladder_for_snapshot(
            snap,
            tick_size=tick_size,
            n_levels_each_side=n_levels_each_side,
        )
        ladders.append(ladder)

    df_all = pd.concat(ladders, ignore_index=True)
    return df_all

def plot_depth_heatmap(df_ladders: pd.DataFrame, title="Orderbook depth over time", max_timestamps=1000):
    """
    Memory-efficient heatmap plotting that avoids creating massive pivot tables.
    
    Args:
        df_ladders: DataFrame with ladder data
        title: Plot title
        max_timestamps: Maximum number of timestamps to include (prevents memory overflow)
    """
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]
    
    # Limit number of timestamps to prevent memory issues
    unique_times = sorted(df["event_time"].unique())
    if len(unique_times) > max_timestamps:
        # Sample timestamps evenly
        step = len(unique_times) // max_timestamps
        selected_times = unique_times[::step][:max_timestamps]
        df = df[df["event_time"].isin(selected_times)]
        print(f"Reduced from {len(unique_times)} to {len(selected_times)} timestamps to prevent memory issues")
    
    # Create smaller pivot table
    pivot = df.pivot_table(
        index="price",          # rows: price
        columns="event_time",   # columns: time
        values="depth",
        aggfunc="sum",
    ).sort_index()
    
    print(f"Pivot table size: {pivot.shape[0]} prices x {pivot.shape[1]} timestamps = {pivot.size} cells")
    
    x = pivot.columns  # times
    y = pivot.index    # prices
    z = pivot.values   # depth

    fig = go.Figure(
        data=go.Heatmap(
            x=x,
            y=y,
            z=z,
            colorbar=dict(title="Depth"),
        )
    )
    fig.update_layout(
        title=title,
        xaxis_title="Time",
        yaxis_title="Price",
        width=1200,
        height=800,
    )

    fig.write_html("depth_heatmap.html")
    print("Heatmap saved as depth_heatmap.html")

def plot_depth_heatmap_chunked(df_ladders: pd.DataFrame, chunk_hours=2, title="Orderbook depth over time (chunked)"):
    """
    Process data in time chunks to preserve full temporal resolution within each chunk.
    Creates separate heatmaps for each time chunk.
    
    Args:
        df_ladders: DataFrame with ladder data
        chunk_hours: Size of each time chunk in hours
        title: Base plot title
    """
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]
    
    # Use existing event_time column directly for chunking
    # Sort by time
    df = df.sort_values("event_time")
    
    # Get time range
    start_time = df["event_time"].min()
    end_time = df["event_time"].max()
    total_duration = end_time - start_time
    
    print(f"Processing {total_duration} of data in {chunk_hours}-hour chunks...")
    
    chunk_num = 0
    current_time = start_time
    
    while current_time < end_time:
        chunk_end = current_time + pd.Timedelta(hours=chunk_hours)
        
        # Get data for this chunk
        chunk_data = df[
            (df["event_time"] >= current_time) & 
            (df["event_time"] < chunk_end)
        ]
        
        if chunk_data.empty:
            current_time = chunk_end
            continue
        
        # Get unique timestamps in this chunk
        unique_times = sorted(chunk_data["event_time"].unique())
        print(f"Chunk {chunk_num + 1}: {len(unique_times)} timestamps from {current_time.strftime('%Y-%m-%d %H:%M')} to {chunk_end.strftime('%Y-%m-%d %H:%M')}")
        
        # Create pivot for this chunk
        pivot = chunk_data.pivot_table(
            index="price",
            columns="event_time",
            values="depth",
            aggfunc="sum",
        ).sort_index()
        
        print(f"  Pivot size: {pivot.shape[0]} prices x {pivot.shape[1]} timestamps = {pivot.size} cells")
        
        # Create heatmap for this chunk
        x = pivot.columns
        y = pivot.index
        z = pivot.values
        
        fig = go.Figure(
            data=go.Heatmap(
                x=x,
                y=y,
                z=z,
                colorbar=dict(title="Depth"),
            )
        )
        fig.update_layout(
            title=f"{title} - Chunk {chunk_num + 1}",
            xaxis_title="Time",
            yaxis_title="Price",
            width=1200,
            height=800,
        )
        
        # Save chunk heatmap
        filename = f"depth_heatmap_chunk_{chunk_num + 1:03d}.html"
        fig.write_html(filename)
        print(f"  Saved {filename}")
        
        current_time = chunk_end
        chunk_num += 1
    
    print(f"Created {chunk_num} chunked heatmaps - full temporal resolution preserved within each chunk")

def plot_depth_surface_chunked(df_ladders: pd.DataFrame, chunk_hours=2, title="Orderbook depth surface (chunked)"):
    """
    Create chunked surface plots to preserve information while managing memory.
    """
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]
    
    # Use existing event_time column directly for chunking
    df = df.sort_values("event_time")
    
    start_time = df["event_time"].min()
    end_time = df["event_time"].max()
    current_time = start_time
    
    chunk_num = 0
    while current_time < end_time:
        chunk_end = current_time + pd.Timedelta(hours=chunk_hours)
        
        chunk_data = df[
            (df["event_time"] >= current_time) & 
            (df["event_time"] < chunk_end)
        ]
        
        if chunk_data.empty:
            current_time = chunk_end
            continue
        
        # Create pivot
        pivot = chunk_data.pivot_table(
            index="price",
            columns="event_time", 
            values="depth",
            aggfunc="sum",
        ).sort_index()
        
        # Convert time to indices for surface plotting
        time_vals = pivot.columns
        x = np.arange(len(time_vals))
        y = pivot.index.values
        z = pivot.values
        
        # Create meshgrid
        X, Y = np.meshgrid(x, y)
        
        fig = go.Figure(
            data=[go.Surface(
                x=X,
                y=Y,
                z=z,
                colorbar=dict(title="Depth"),
            )]
        )
        fig.update_layout(
            title=f"{title} - Chunk {chunk_num + 1}",
            scene=dict(
                xaxis_title="Time index",
                yaxis_title="Price",
                zaxis_title="Depth",
            ),
        )
        
        filename = f"depth_surface_chunk_{chunk_num + 1:03d}.html"
        fig.write_html(filename)
        print(f"Created surface plot: {filename}")
        
        current_time = chunk_end
        chunk_num += 1

def plot_depth_surface(df_ladders: pd.DataFrame, title="Orderbook depth surface"):
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]

    pivot = df.pivot_table(
        index="price",
        columns="event_time",
        values="depth",
        aggfunc="sum",
    ).sort_index()

    # Turn time into an integer index for the x-axis
    time_vals = pivot.columns
    x = np.arange(len(time_vals))          # time index
    y = pivot.index.values                 # prices
    z = pivot.values                       # depth matrix

    # Expand x to match shape of z for surface plotting
    X, Y = np.meshgrid(x, y)

    fig = go.Figure(
        data=[go.Surface(
            x=X,
            y=Y,
            z=z,
            colorbar=dict(title="Depth"),
        )]
    )
    fig.update_layout(
        title=title,
        scene=dict(
            xaxis_title="Time index",
            yaxis_title="Price",
            zaxis_title="Depth",
        ),
    )

    fig.write_html("depth_surface.html")

def compute_band_features(
    df_ladders: pd.DataFrame,
    band_width: float = 5.0,
) -> pd.DataFrame:
    """
    For each (event_time, band_id), compute:
        total_bid_sz, total_ask_sz, total_depth, imbalance

    band_id = floor(dist_from_mid / band_width)
        band_id < 0 -> below mid (bid side regions)
        band_id > 0 -> above mid (ask side regions)
        band_id = 0 -> near-mid region
    """
    df = df_ladders.copy()

    df["band_id"] = np.floor(df["dist_from_mid"] / band_width).astype(int)
    df["bid_sz"] = df["bid_sz"].astype(float)
    df["ask_sz"] = df["ask_sz"].astype(float)

    grouped = (
        df.groupby(["event_time", "band_id"])
        .agg(
            total_bid_sz=("bid_sz", "sum"),
            total_ask_sz=("ask_sz", "sum"),
        )
        .reset_index()
    )

    grouped["total_depth"] = grouped["total_bid_sz"] + grouped["total_ask_sz"]
    grouped["imbalance"] = (
        grouped["total_bid_sz"] - grouped["total_ask_sz"]
    ) / (grouped["total_depth"] + 1e-9)  # avoid div-by-zero

    return grouped

def plot_band_imbalance_heatmap(df_bands: pd.DataFrame, title="Band imbalance over time"):
    pivot = df_bands.pivot_table(
        index="band_id",
        columns="event_time",
        values="imbalance",
        aggfunc="mean",
    ).sort_index()

    x = pivot.columns
    y = pivot.index
    z = pivot.values

    fig = go.Figure(
        data=go.Heatmap(
            x=x,
            y=y,
            z=z,
            colorscale="RdBu",
            zmin=-1,
            zmax=1,
            colorbar=dict(title="Imbalance"),
        )
    )
    fig.update_layout(
        title=title,
        xaxis_title="Time",
        yaxis_title="Band (dist_from_mid / band_width)",
    )
    fig.write_html("band_imbalance_heatmap.html")

if __name__ == "__main__":
    parsed_path = "parsed_df.csv"
    df_book = pd.read_csv(
            parsed_path,
            parse_dates=["event_time", "recv_time"],
        )
    print(df_book.head())
    print(df_book.columns)

    t0 = df_book["event_time_ms"].iloc[0]
    snap0 = df_book[df_book["event_time_ms"] == t0]

    ladder0 = build_uniform_ladder_for_snapshot(snap0, tick_size=1.0, n_levels_each_side=20)
    print(ladder0.head(10))


    df_ladders = build_uniform_ladders_for_all(
        df_book,
        tick_size=1.0,
        n_levels_each_side=30,
    )

    print(df_ladders.head())

    plot_depth_heatmap_chunked(df_ladders, chunk_hours=2)

    plot_depth_surface_chunked(df_ladders, chunk_hours=2)

    df_bands = compute_band_features(df_ladders, band_width=5.0)
    print(df_bands.head())

    plot_band_imbalance_heatmap(df_bands)