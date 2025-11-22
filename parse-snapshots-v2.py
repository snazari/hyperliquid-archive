try:
    import orjson as json
    JSON_LOADS = lambda x: json.loads(x)
except ImportError:
    import json
    JSON_LOADS = json.loads
    print("Warning: orjson not found, using standard json (install orjson for 2-3x faster parsing)")

import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
import yaml
import plotly.express as px
import multiprocessing as mp
from typing import List, Tuple


def load_hl_l2_file(path: str | Path) -> pd.DataFrame:
    """
    Parse a Hyperliquid l2Book historical file (one hour) into a tidy dataframe.

    Output columns:
        coin         : str
        side         : 'bid' or 'ask'
        level        : int (0 = best, 1 = next, ...)
        px           : float
        sz           : float
        n            : int  (order count)
        event_time_ms: int  (raw.data.time)
        event_time   : datetime64[ns, UTC] (from event_time_ms)
        recv_time    : datetime64[ns, UTC] (outer 'time' field)
    
    Performance optimizations:
        - Uses orjson for 2-3x faster JSON parsing
        - Uses dict-of-lists pattern for 30-50% faster DataFrame construction
    """
    path = Path(path)
    
    # Use dict-of-lists pattern for much faster DataFrame construction
    data = {
        'coin': [],
        'side': [],
        'level': [],
        'px': [],
        'sz': [],
        'n': [],
        'event_time_ms': [],
        'event_time': [],
        'recv_time': []
    }

    with path.open("r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            msg = JSON_LOADS(line)

            recv_time_iso = msg.get("time")                     # "2025-01-01T00:00:02.238437296"
            raw = msg.get("raw", {})
            data_msg = raw.get("data", {})

            coin = data_msg.get("coin")
            event_time_ms = data_msg.get("time")                    # 1735689599877
            levels = data_msg.get("levels", [])

            if not levels or len(levels) != 2:
                # skip malformed messages
                continue

            bids, asks = levels

            # convert outer + inner times to datetime
            recv_time = pd.to_datetime(recv_time_iso, utc=True) if recv_time_iso else None
            event_time = (
                pd.to_datetime(event_time_ms, unit="ms", utc=True)
                if event_time_ms is not None
                else None
            )

            # bids - append to lists directly
            for lvl_idx, lvl in enumerate(bids):
                data['coin'].append(coin)
                data['side'].append("bid")
                data['level'].append(lvl_idx)
                data['px'].append(float(lvl["px"]))
                data['sz'].append(float(lvl["sz"]))
                data['n'].append(int(lvl["n"]))
                data['event_time_ms'].append(event_time_ms)
                data['event_time'].append(event_time)
                data['recv_time'].append(recv_time)

            # asks - append to lists directly
            for lvl_idx, lvl in enumerate(asks):
                data['coin'].append(coin)
                data['side'].append("ask")
                data['level'].append(lvl_idx)
                data['px'].append(float(lvl["px"]))
                data['sz'].append(float(lvl["sz"]))
                data['n'].append(int(lvl["n"]))
                data['event_time_ms'].append(event_time_ms)
                data['event_time'].append(event_time)
                data['recv_time'].append(recv_time)

    # Create DataFrame from dict of lists (much faster than list of dicts)
    df = pd.DataFrame(data)
    return df


def load_config(config_path: str | Path = "asset_config.yaml") -> dict:
    """
    Load configuration from YAML file.
    
    Returns:
        dict: Configuration dictionary
    """
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def load_directory_files(
    directory: str | Path,
    asset: str = None,
    pattern: str = "*"
) -> list[Path]:
    """
    Get all files from a directory, optionally filtering by asset.
    
    Args:
        directory: Directory path containing snapshot files
        asset: Optional asset name to filter files (e.g., 'BTC')
        pattern: Glob pattern for file matching (default: '*')
    
    Returns:
        List of Path objects for matching files
    """
    directory = Path(directory)
    
    if not directory.exists():
        raise ValueError(f"Directory does not exist: {directory}")
    
    if not directory.is_dir():
        raise ValueError(f"Path is not a directory: {directory}")
    
    # Get all files matching pattern
    files = [f for f in directory.glob(pattern) if f.is_file()]
    
    # Filter by asset if specified
    if asset:
        files = [f for f in files if f.name.endswith(f"_{asset}")]
    
    return sorted(files)


def _load_single_file_wrapper(args):
    """Wrapper function for multiprocessing file loading."""
    file_path, progress_callback = args
    try:
        df = load_hl_l2_file(file_path)
        if progress_callback:
            progress_callback(f"Loaded {file_path.name}")
        return df
    except Exception as e:
        if progress_callback:
            progress_callback(f"Error loading {file_path.name}: {e}")
        raise


def _load_single_file_wrapper_simple(file_path):
    """Simplified wrapper function for multiprocessing file loading."""
    try:
        df = load_hl_l2_file(file_path)
        return df
    except Exception as e:
        print(f"Error loading {file_path.name}: {e}")
        raise


def load_multiple_files_parallel(
    file_paths: list[Path], 
    max_workers: int = None,
    use_processes: bool = True,
    show_progress: bool = True
) -> pd.DataFrame:
    """
    Load and combine multiple Hyperliquid l2Book files into a single dataframe using parallel processing.
    
    Args:
        file_paths: List of file paths to load
        max_workers: Number of parallel workers (None = auto-detect)
        use_processes: Use ProcessPoolExecutor (True) or ThreadPoolExecutor (False)
        show_progress: Show progress messages
    
    Returns:
        Combined DataFrame from all files
    """
    if not file_paths:
        return pd.DataFrame()
    
    # Auto-detect number of workers if not specified
    if max_workers is None:
        max_workers = min(len(file_paths), mp.cpu_count())
    
    dfs = []
    ExecutorClass = ProcessPoolExecutor if use_processes else ThreadPoolExecutor
    
    with ExecutorClass(max_workers=max_workers) as executor:
        # Submit all tasks - use simpler approach without progress callback
        future_to_file = {
            executor.submit(_load_single_file_wrapper_simple, file_path): file_path
            for file_path in file_paths
        }
        
        # Collect results
        for future in as_completed(future_to_file):
            file_path = future_to_file[future]
            try:
                df = future.result()
                if not df.empty:
                    dfs.append(df)
                    if show_progress:
                        print(f"Loaded {file_path.name}")
            except Exception as e:
                print(f"Failed to process {file_path.name}: {e}")
    
    if not dfs:
        return pd.DataFrame()
    
    # Combine all dataframes
    combined_df = pd.concat(dfs, ignore_index=True)
    
    # Sort by event_time to ensure proper ordering
    if "event_time" in combined_df.columns:
        combined_df = combined_df.sort_values("event_time").reset_index(drop=True)
    
    return combined_df


def load_multiple_files(file_paths: list[Path]) -> pd.DataFrame:
    """
    Legacy function - calls the parallel version by default.
    """
    return load_multiple_files_parallel(file_paths, max_workers=None, use_processes=True, show_progress=True)


def best_bid_ask_mid(df: pd.DataFrame) -> pd.DataFrame:
    """
    From the long orderbook dataframe, compute best bid, best ask,
    mid-price and spread per snapshot (event_time_ms).
    """
    # Ensure we only work with proper numeric prices
    df = df.copy()

    # Best bid = max price where side == 'bid'
    best_bid = (
        df[df["side"] == "bid"]
        .groupby("event_time_ms")["px"]
        .max()
        .rename("best_bid")
    )

    # Best ask = min price where side == 'ask'
    best_ask = (
        df[df["side"] == "ask"]
        .groupby("event_time_ms")["px"]
        .min()
        .rename("best_ask")
    )

    out = pd.concat([best_bid, best_ask], axis=1)
    out["mid"] = (out["best_bid"] + out["best_ask"]) / 2.0
    out["spread"] = out["best_ask"] - out["best_bid"]

    # attach event_time as datetime (take from one row per event_time_ms)
    if "event_time" in df.columns:
        times = (
            df[["event_time_ms", "event_time"]]
            .drop_duplicates("event_time_ms")
            .set_index("event_time_ms")
        )
        out = out.join(times)

    # you can also join recv_time similarly if you care
    return out.reset_index()


def cluster_by_price_gaps(df_side, gap_threshold=2.0):
    """
    Cluster a single side (bid or ask) of the order book by detecting price gaps.
    
    Parameters:
        df_side       : DataFrame with columns ['px', 'level', ...] for one side
        gap_threshold : Minimum price jump to trigger a new cluster
        
    Returns:
        df_side with an extra column 'gap_cluster'
    
    Note: This implementation uses vectorized operations for 10-100x speedup
    compared to the previous iterrows() approach.
    """

    df_side = df_side.sort_values("px", ascending=False).copy()
    
    # Vectorized approach: compute price differences between consecutive rows
    # diff() calculates the difference from the previous row
    price_diff = df_side["px"].diff().abs()
    
    # Create Boolean mask where price gap exceeds threshold
    # cumsum() on Boolean creates incrementing cluster IDs at each gap
    df_side["gap_cluster"] = (price_diff > gap_threshold).cumsum()
    
    return df_side


def _process_single_snapshot(args):
    """Process a single timestamp snapshot for clustering."""
    timestamp, df_snap, gap_threshold = args
    
    try:
        # Split by bid/ask
        bids = df_snap[df_snap.side == "bid"]
        asks = df_snap[df_snap.side == "ask"]

        # For bids: sort *descending* (highest price = best)
        bids = bids.sort_values("px", ascending=False)
        bids = cluster_by_price_gaps(bids, gap_threshold=gap_threshold)

        # For asks: sort *ascending* (lowest price = best)
        asks = asks.sort_values("px", ascending=True)
        asks = cluster_by_price_gaps(asks, gap_threshold=gap_threshold)

        # Combine
        df_out = pd.concat([bids, asks], axis=0)
        return df_out
    except Exception as e:
        print(f"Error processing snapshot {timestamp}: {e}")
        return pd.DataFrame()


def apply_gap_clustering_parallel(
    full_df: pd.DataFrame, 
    gap_threshold: float = 2.0, 
    max_workers: int = None,
    show_progress: bool = True
) -> pd.DataFrame:
    """
    Apply gap clustering to order book data using parallel processing.
    
    Args:
        full_df: Input DataFrame with order book data
        gap_threshold: Minimum price jump to trigger a new cluster
        max_workers: Number of parallel workers (None = auto-detect)
        show_progress: Show progress messages
    
    Returns:
        DataFrame with gap clustering applied
    """
    # Auto-detect number of workers
    if max_workers is None:
        max_workers = mp.cpu_count()
    
    # Prepare snapshots for parallel processing
    snapshots = list(full_df.groupby("event_time_ms"))
    
    if show_progress:
        print(f"Processing {len(snapshots)} snapshots with {max_workers} workers...")
    
    # Create arguments for each snapshot
    snapshot_args = [(timestamp, df_snap, gap_threshold) for timestamp, df_snap in snapshots]
    
    clustered_rows = []
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_snapshot = {
            executor.submit(_process_single_snapshot, args): args[0] 
            for args in snapshot_args
        }
        
        # Collect results
        for future in as_completed(future_to_snapshot):
            timestamp = future_to_snapshot[future]
            try:
                df_out = future.result()
                if not df_out.empty:
                    clustered_rows.append(df_out)
                if show_progress:
                    print(f"Completed clustering for timestamp {timestamp}")
            except Exception as e:
                print(f"Error processing snapshot {timestamp}: {e}")
    
    if not clustered_rows:
        return pd.DataFrame()
    
    result = pd.concat(clustered_rows).sort_values(["event_time_ms", "side", "level"])
    return result


def apply_gap_clustering(full_df, gap_threshold=2.0):
    """
    Legacy function - calls the parallel version by default.
    """
    return apply_gap_clustering_parallel(full_df, gap_threshold, max_workers=None, show_progress=True)


def plot_clusters(df_side):
    """
    Plot order book clusters using Plotly scatter plot.
    
    Parameters:
        df_side: DataFrame with columns ['px', 'sz', 'gap_cluster', 'side']
    """
    side_name = df_side.side.iloc[0].upper()
    
    fig = px.scatter(
        df_side,
        x="px",
        y="sz",
        color="gap_cluster",
        title=f"{side_name} Clusters by Price Gaps",
        labels={"px": "Price", "sz": "Size", "gap_cluster": "Cluster"},
        color_continuous_scale="Viridis"
    )
    
    fig.write_html(f"{side_name}_clusters.html")


def get_system_info():
    """Get information about the system for optimization."""
    cpu_count = mp.cpu_count()
    return {
        'cpu_count': cpu_count,
        'recommended_file_workers': min(4, cpu_count),
        'recommended_cluster_workers': cpu_count
    }


if __name__ == "__main__":
    # Load configuration
    config = load_config("asset_config.yaml")
    
    snapshot_dir = config.get("snapshot_dir", "./data")
    asset = config.get("asset", "BTC")
    resample_interval = config.get("resample_interval", "1s")
    
    # Get system information
    sys_info = get_system_info()
    print(f"System Info: {sys_info}")
    print()
    
    print(f"Configuration:")
    print(f"  Snapshot directory: {snapshot_dir}")
    print(f"  Asset: {asset}")
    print(f"  Resample interval: {resample_interval}")
    print()
    
    # Get all files for the specified asset
    files = load_directory_files(snapshot_dir, asset=asset)
    print(f"Found {len(files)} files for asset {asset}")
    print()
    
    if not files:
        print(f"No files found in {snapshot_dir} for asset {asset}")
        exit(1)
    
    # Load all files into a single dataframe using parallel processing
    print("Loading files with parallel processing...")
    parsed_df = load_multiple_files_parallel(
        files, 
        max_workers=sys_info['recommended_file_workers'],
        use_processes=True,
        show_progress=True
    )
    print(f"\nLoaded {len(parsed_df)} total rows")
    print(parsed_df.head(n=20))
    print(parsed_df.columns)
    parsed_df.to_csv("parsed_df.csv", index=False)
    
    # Compute best bid/ask/mid
    mid_df = best_bid_ask_mid(parsed_df)
    
    # Resample to uniform intervals using config value
    print(f"\nResampling to {resample_interval} intervals...")
    mid_df = (
        mid_df
        .sort_values("event_time")
        .resample(resample_interval, on="event_time")
        .agg({
            "best_bid": "last",
            "best_ask": "last",
            "mid": "last",
            "spread": "last",
        })
        .ffill()
        .dropna()
    )
    
    print(mid_df.head(n=20))
    print(mid_df.tail(n=20))
    print(f"\nFinal dataframe shape: {mid_df.shape}")
    print(mid_df.columns)
    mid_df.to_csv("mid_df.csv", index=True)

    # Apply clustering with parallel processing
    print("\nApplying clustering with parallel processing...")
    df_clustered = apply_gap_clustering_parallel(
        parsed_df, 
        gap_threshold=2.0,
        max_workers=sys_info['recommended_cluster_workers'],
        show_progress=True
    )
    df_clustered.to_csv("df_clustered.csv", index=True)

    snapshot = df_clustered[df_clustered.event_time_ms == df_clustered.event_time_ms.iloc[0]]
    plot_clusters(snapshot[snapshot.side=="bid"])
    plot_clusters(snapshot[snapshot.side=="ask"])
    
    print("\nProcessing complete! Generated files:")
    print("- parsed_df.csv")
    print("- mid_df.csv") 
    print("- df_clustered.csv")
    print("- BID_clusters.html")
    print("- ASK_clusters.html")