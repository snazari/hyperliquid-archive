#!/usr/bin/env python3
"""
Analyze Hyperliquid orderbook snapshots:

- Load parsed_df.csv (long L2 snapshot data)
- Add gap-based cluster labels on raw levels (per snapshot, per side)
- Build a uniform price ladder for every snapshot
- Compute band/cluster-level features (volume per band, imbalance, etc.)
- Visualize depth over time (heatmap & 3D surface) with Plotly

Assumes parsed_df.csv has columns:
    coin, side, level, px, sz, n, event_time_ms, event_time, recv_time

And event_time / recv_time are ISO timestamps.
"""

import argparse
import math
import os
import sys
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objs as go
import yaml


# ----------------------------------------------------------------------
# Config loading
# ----------------------------------------------------------------------

def load_config(path: str) -> dict:
    """
    Load asset_config.yaml or similar.
    Only non-sensitive fields should live here.
    """
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)

    # Defaults
    cfg.setdefault("snapshot_dir", "./data")
    cfg.setdefault("parsed_file", "parsed_df_optimized.parquet")  # Support Parquet
    cfg.setdefault("parsed_csv", os.path.join(cfg["snapshot_dir"], "parsed_df.csv"))
    cfg.setdefault("tick_size", 1.0)
    cfg.setdefault("n_levels_each_side", 30)
    cfg.setdefault("band_width", 5.0)
    cfg.setdefault("gap_threshold", 2.0)   # for gap-based clustering

    # WARN if secrets accidentally in YAML
    for key in ("access_key", "secret_key"):
        if key in cfg:
            print(f"WARNING: remove '{key}' from your YAML; rotate that AWS credential.", file=sys.stderr)

    return cfg


# ----------------------------------------------------------------------
# Gap-based clustering (vectorized)
# ----------------------------------------------------------------------

def cluster_by_price_gaps_vectorized(df_side: pd.DataFrame, gap_threshold: float, is_bid: bool) -> pd.DataFrame:
    """
    Vectorized clustering of a single side (bid or ask) by price gaps for ONE snapshot.

    - Bids: sort by price descending (best bid first)
    - Asks: sort by price ascending (best ask first)
    - Whenever |Δprice| > gap_threshold, start a new cluster.

    Adds column:
        gap_cluster : int cluster id, starting at 0
    """
    # bids: highest price first; asks: lowest price first
    df_side = df_side.sort_values("px", ascending=not is_bid).copy()

    if df_side.empty:
        df_side["gap_cluster"] = np.nan
        return df_side

    prices = df_side["px"].to_numpy()
    gaps = np.abs(np.diff(prices))

    # Cluster id increments whenever gap > threshold
    cluster_id = np.zeros_like(prices, dtype=int)
    cluster_id[1:] = np.cumsum(gaps > gap_threshold)

    df_side["gap_cluster"] = cluster_id
    return df_side


def apply_gap_clustering(df_book: pd.DataFrame, gap_threshold: float = 2.0) -> pd.DataFrame:
    """
    Apply gap-based clustering to EVERY snapshot and side in df_book.

    For each event_time_ms:
        - cluster bids by price gaps
        - cluster asks by price gaps

    Returns:
        df_book with an extra column 'gap_cluster' per row.
    """
    out = []

    # Ensure time ordering for reproducibility
    grouped = df_book.sort_values("event_time_ms").groupby("event_time_ms")

    for t, snap in grouped:
        bids = snap[snap.side == "bid"]
        asks = snap[snap.side == "ask"]

        if not bids.empty:
            bids = cluster_by_price_gaps_vectorized(bids, gap_threshold, is_bid=True)
        if not asks.empty:
            asks = cluster_by_price_gaps_vectorized(asks, gap_threshold, is_bid=False)

        out.append(pd.concat([bids, asks], axis=0))

    df_clustered = pd.concat(out, ignore_index=True)

    # Keep original column order + gap_cluster at the end
    cols = [c for c in df_clustered.columns if c != "gap_cluster"] + ["gap_cluster"]
    return df_clustered[cols]


# ----------------------------------------------------------------------
# Ladder construction
# ----------------------------------------------------------------------

def build_uniform_ladder_for_snapshot(
    df_snapshot: pd.DataFrame,
    tick_size: float = 1.0,
    n_levels_each_side: int = 30,
) -> pd.DataFrame:
    """
    Build a uniform price ladder for a single order book snapshot.

    df_snapshot columns (at least):
        ['coin','side','level','px','sz','n','event_time_ms','event_time',...]

    Returns:
        DataFrame with:
            event_time, event_time_ms, price,
            bid_sz, ask_sz, bid_n, ask_n, dist_from_mid
    """
    df = df_snapshot.copy()
    df = df[df["side"].isin(["bid", "ask"])]

    if df.empty:
        raise ValueError("Snapshot is empty or missing bid/ask rows.")

    # best bid / best ask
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

    lower_bound = tick_size * math.floor(lower_bound / tick_size)
    upper_bound = tick_size * math.floor(upper_bound / tick_size)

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
    max_snapshots: Optional[int] = None,
) -> pd.DataFrame:
    """
    Build uniform ladders for every snapshot in df_book.

    Parameters
    ----------
    df_book : long format L2 data (parsed_df, optionally with gap_cluster)
    tick_size : grid tick size
    n_levels_each_side : ticks below/above mid
    max_snapshots : optional cap on number of snapshots for speed/visualization

    Returns
    -------
    df_ladders : stacked ladders for all snapshots
    """
    ladders = []

    # ensure ordered by time
    grouped = df_book.sort_values("event_time_ms").groupby("event_time_ms")

    for i, (t, snap) in enumerate(grouped):
        if (max_snapshots is not None) and (i >= max_snapshots):
            break

        ladders.append(
            build_uniform_ladder_for_snapshot(
                snap,
                tick_size=tick_size,
                n_levels_each_side=n_levels_each_side,
            )
        )

    df_all = pd.concat(ladders, ignore_index=True)
    return df_all


# ----------------------------------------------------------------------
# Band / cluster-level features
# ----------------------------------------------------------------------

def compute_band_features(
    df_ladders: pd.DataFrame,
    band_width: float = 5.0,
) -> pd.DataFrame:
    """
    For each (event_time, band_id), compute band-level features:
        total_bid_sz, total_ask_sz, total_depth, imbalance

    band_id = floor(dist_from_mid / band_width)
        band_id < 0 -> below mid (bid zones)
        band_id > 0 -> above mid (ask zones)
        band_id = 0 -> near-mid band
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


# ----------------------------------------------------------------------
# Plotly visualizations
# ----------------------------------------------------------------------

def plot_depth_heatmap(df_ladders: pd.DataFrame, title="Orderbook depth over time", max_timestamps: int = 200):
    """
    2D heatmap: x = time, y = price, color = depth (bid_sz + ask_sz).

    max_timestamps controls how many timestamps we include (downsampling for speed).
    """
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]

    # downsample timestamps if too many
    unique_times = sorted(df["event_time"].unique())
    if len(unique_times) > max_timestamps:
        step = max(1, len(unique_times) // max_timestamps)
        keep = set(unique_times[::step])
        df = df[df["event_time"].isin(keep)]

    pivot = df.pivot_table(
        index="price",          # rows = price
        columns="event_time",   # cols = time
        values="depth",
        aggfunc="sum",
    ).sort_index()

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
    )

    fig.write_html("depth_heatmap.html")


def plot_depth_surface(df_ladders: pd.DataFrame, title="Orderbook depth surface", max_timestamps: int = 100):
    """
    3D surface: x = time index, y = price, z = depth.

    max_timestamps = max number of timestamps included (downsample for performance).
    """
    df = df_ladders.copy()
    df["depth"] = df["bid_sz"] + df["ask_sz"]

    unique_times = sorted(df["event_time"].unique())
    if len(unique_times) > max_timestamps:
        step = max(1, len(unique_times) // max_timestamps)
        keep = np.array(unique_times[::step])
    else:
        keep = np.array(unique_times)

    df = df[df["event_time"].isin(keep)]

    pivot = df.pivot_table(
        index="price",
        columns="event_time",
        values="depth",
        aggfunc="sum",
    ).sort_index()

    time_vals = pivot.columns
    x_idx = np.arange(len(time_vals))        # integer time index for x-axis
    y = pivot.index.values                   # prices
    z = pivot.values                         # depth matrix

    X, Y = np.meshgrid(x_idx, y)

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


def plot_band_imbalance_heatmap(df_bands: pd.DataFrame, title="Band imbalance over time", max_timestamps: int = 200):
    """
    Visualize band imbalance as heatmap: x = time, y = band_id, color = imbalance.
    """
    df = df_bands.copy()

    # downsample timestamps
    unique_times = sorted(df["event_time"].unique())
    if len(unique_times) > max_timestamps:
        step = max(1, len(unique_times) // max_timestamps)
        keep = set(unique_times[::step])
        df = df[df["event_time"].isin(keep)]

    pivot = df.pivot_table(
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

    fig.write_html("band_imbalance.html")


# ----------------------------------------------------------------------
# Main driver
# ----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Analyze Hyperliquid orderbook (ladders + clusters + plots).")
    parser.add_argument(
        "--config",
        "-c",
        type=str,
        default="asset_config.yaml",
        help="Path to YAML config (with snapshot_dir, parsed_file, tick_size, etc.)",
    )
    parser.add_argument(
        "--parsed-file",
        type=str,
        default=None,
        help="Explicit path to parsed data file (Parquet or CSV). Overrides config if given.",
    )
    parser.add_argument(
        "--max-snapshots",
        type=int,
        default=2000,
        help="Max number of snapshots to process (for speed).",
    )
    parser.add_argument(
        "--no-plots",
        action="store_true",
        help="If set, do not generate plots; only build ladders and band features.",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)

    # Support both new --parsed-file and legacy --parsed-csv
    if hasattr(args, 'parsed_csv') and args.parsed_csv:
        parsed_file = args.parsed_csv
    else:
        parsed_file = args.parsed_file or cfg.get("parsed_file", "parsed_df_optimized.parquet")
    
    # Try optimized parquet first, then fallback to CSV
    possible_files = [
        parsed_file,
        "parsed_df_optimized.parquet",
        "parsed_df.parquet",
        "parsed_df_optimized.csv",
        "parsed_df.csv",
        cfg.get("parsed_csv", "parsed_df.csv")
    ]
    
    parsed_file = None
    for f in possible_files:
        if os.path.exists(f):
            parsed_file = f
            break
    
    if not parsed_file:
        print(f"No parsed data file found. Tried: {possible_files}", file=sys.stderr)
        sys.exit(1)

    tick_size = float(cfg.get("tick_size", 1.0))
    n_levels_each_side = int(cfg.get("n_levels_each_side", 30))
    band_width = float(cfg.get("band_width", 5.0))
    gap_threshold = float(cfg.get("gap_threshold", 2.0))

    print(f"Loading parsed data from {parsed_file} ...")
    
    # Load Parquet or CSV based on extension
    if parsed_file.endswith('.parquet'):
        try:
            df_book = pd.read_parquet(parsed_file, engine='pyarrow')
            print(f"✓ Loaded Parquet file (fast!)")
        except ImportError:
            print("PyArrow not available, trying fastparquet...")
            df_book = pd.read_parquet(parsed_file, engine='fastparquet')
    else:
        df_book = pd.read_csv(parsed_file)
        print(f"✓ Loaded CSV file")
    
    print(f"Total rows in parsed_df: {len(df_book):,}")
    
    # Handle lazy datetime: create event_time and recv_time from _ms columns if needed
    if 'event_time' not in df_book.columns and 'event_time_ms' in df_book.columns:
        print("Converting event_time_ms to datetime...")
        df_book['event_time'] = pd.to_datetime(df_book['event_time_ms'], unit='ms', utc=True)
    
    if 'recv_time' not in df_book.columns and 'recv_time_ms' in df_book.columns:
        print("Converting recv_time_ms to datetime...")
        df_book['recv_time'] = pd.to_datetime(df_book['recv_time_ms'], unit='ms', utc=True)
    
    # Ensure datetime columns are proper datetime type
    if 'event_time' in df_book.columns and not pd.api.types.is_datetime64_any_dtype(df_book['event_time']):
        df_book['event_time'] = pd.to_datetime(df_book['event_time'], utc=True)
    if 'recv_time' in df_book.columns and not pd.api.types.is_datetime64_any_dtype(df_book['recv_time']):
        df_book['recv_time'] = pd.to_datetime(df_book['recv_time'], utc=True)

    # 1) Gap-based clustering on raw snapshots
    print(f"Applying gap-based clustering (gap_threshold={gap_threshold}) ...")
    df_book_clustered = apply_gap_clustering(df_book, gap_threshold=gap_threshold)
    
    # Save in same format as input (Parquet or CSV)
    output_dir = os.path.dirname(parsed_file) or "."
    if parsed_file.endswith('.parquet'):
        clustered_out = os.path.join(output_dir, "parsed_with_gap_clusters.parquet")
        try:
            df_book_clustered.to_parquet(clustered_out, compression='snappy', index=False, engine='pyarrow')
            print(f"✓ Saved gap-clustered levels to {clustered_out} (Parquet)")
        except ImportError:
            clustered_out = os.path.join(output_dir, "parsed_with_gap_clusters.csv")
            df_book_clustered.to_csv(clustered_out, index=False)
            print(f"✓ Saved gap-clustered levels to {clustered_out} (CSV fallback)")
    else:
        clustered_out = os.path.join(output_dir, "parsed_with_gap_clusters.csv")
        df_book_clustered.to_csv(clustered_out, index=False)
        print(f"✓ Saved gap-clustered levels to {clustered_out} (CSV)")

    # 2) Build ladders (you can choose to use df_book_clustered or df_book; ladder doesn't use gap_cluster directly)
    print("Building uniform ladders...")
    df_ladders = build_uniform_ladders_for_all(
        df_book_clustered,
        tick_size=tick_size,
        n_levels_each_side=n_levels_each_side,
        max_snapshots=args.max_snapshots,
    )
    print(f"Ladders built: {len(df_ladders):,} rows "
          f"({df_ladders['event_time'].nunique()} snapshots)")

    # Save in same format as input
    if parsed_file.endswith('.parquet'):
        ladders_out = os.path.join(output_dir, "ladders_df.parquet")
        try:
            df_ladders.to_parquet(ladders_out, compression='snappy', index=False, engine='pyarrow')
            print(f"✓ Saved ladders to {ladders_out} (Parquet)")
        except ImportError:
            ladders_out = os.path.join(output_dir, "ladders_df.csv")
            df_ladders.to_csv(ladders_out, index=False)
            print(f"✓ Saved ladders to {ladders_out} (CSV fallback)")
    else:
        ladders_out = os.path.join(output_dir, "ladders_df.csv")
        df_ladders.to_csv(ladders_out, index=False)
        print(f"✓ Saved ladders to {ladders_out} (CSV)")

    # 3) Band features
    print("Computing band features...")
    df_bands = compute_band_features(df_ladders, band_width=band_width)
    
    if parsed_file.endswith('.parquet'):
        bands_out = os.path.join(output_dir, "band_features.parquet")
        try:
            df_bands.to_parquet(bands_out, compression='snappy', index=False, engine='pyarrow')
            print(f"✓ Saved band features to {bands_out} (Parquet)")
        except ImportError:
            bands_out = os.path.join(output_dir, "band_features.csv")
            df_bands.to_csv(bands_out, index=False)
            print(f"✓ Saved band features to {bands_out} (CSV fallback)")
    else:
        bands_out = os.path.join(output_dir, "band_features.csv")
        df_bands.to_csv(bands_out, index=False)
        print(f"✓ Saved band features to {bands_out} (CSV)")

    # 4) Plots
    if not args.no_plots:
        print("Generating depth heatmap...")
        plot_depth_heatmap(df_ladders, max_timestamps=200)

        print("Generating depth surface...")
        plot_depth_surface(df_ladders, max_timestamps=100)

        print("Generating band imbalance heatmap...")
        plot_band_imbalance_heatmap(df_bands, max_timestamps=200)

    print("Done.")


if __name__ == "__main__":
    main()
