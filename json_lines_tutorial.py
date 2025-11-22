"""
Tutorial: Loading JSON Lines (NDJSON) Data into Pandas DataFrames

This tutorial demonstrates different approaches to load your Hyperliquid exchange data
into pandas DataFrames. The data format is JSON Lines (also called NDJSON) where each 
line is a separate JSON object.
"""

import json
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any
import time

# Sample data that matches your format
SAMPLE_DATA = '''{"local_time":"2025-11-01T00:00:00.041839381","block_time":"2025-10-31T23:59:59.972347211","block_number":781702936,"events":[]}
{"local_time":"2025-11-01T00:00:01.381059031","block_time":"2025-11-01T00:00:00.078617617","block_number":781702937,"events":[["0x9266865bb6afb4c4f618544dd3b8c970f17aa664",{"coin":"PURR/USDC","px":"0.12967","sz":"14.0","side":"B","time":1761955200078,"startPosition":"13836023.4082299992","dir":"Buy","closedPnl":"0.0","hash":"0x0000000000000000000000000000000000000000000000000000000000000000","oid":218761682244,"crossed":false,"fee":"-0.00001815","tid":460005683590811,"cloid":"0x00000000000000001a11502348312c7f","feeToken":"USDC","twapId":null}]]}'''

def save_sample_data():
    """Save sample data to a file for testing"""
    with open("sample_data.jsonl", "w") as f:
        f.write(SAMPLE_DATA)
    return "sample_data.jsonl"


# =============================================================================
# APPROACH 1: Simple Line-by-Line Parsing (Easiest to Understand)
# =============================================================================

def load_jsonl_simple(file_path: str) -> pd.DataFrame:
    """
    Simplest approach: Parse each line and create a list of dictionaries.
    
    Pros:
    - Easy to understand and debug
    - Good for small files
    
    Cons:
    - Creates intermediate list (memory overhead)
    - Slower for large files
    """
    records = []
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            # Parse JSON line
            data = json.loads(line)
            
            # Extract top-level fields
            record = {
                'local_time': data.get('local_time'),
                'block_time': data.get('block_time'),
                'block_number': data.get('block_number'),
                'num_events': len(data.get('events', []))
            }
            records.append(record)
    
    return pd.DataFrame(records)


# =============================================================================
# APPROACH 2: Dict-of-Lists Pattern (More Efficient)
# =============================================================================

def load_jsonl_dict_of_lists(file_path: str) -> pd.DataFrame:
    """
    More efficient approach: Build dictionary of lists directly.
    
    Pros:
    - Faster than list-of-dicts approach
    - Lower memory overhead
    - More pandas-friendly
    
    Cons:
    - Slightly more complex code
    """
    data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'num_events': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            msg = json.loads(line)
            
            # Append directly to lists
            data['local_time'].append(msg.get('local_time'))
            data['block_time'].append(msg.get('block_time'))
            data['block_number'].append(msg.get('block_number'))
            data['num_events'].append(len(msg.get('events', [])))
    
    return pd.DataFrame(data)


# =============================================================================
# APPROACH 3: Flatten Events (Most Comprehensive)
# =============================================================================

def load_jsonl_flatten_events(file_path: str) -> pd.DataFrame:
    """
    Most comprehensive: Flatten the events array into individual rows.
    
    This creates one row per event, making it easier to analyze trades.
    
    Pros:
    - Most flexible for analysis
    - One row per trade/event
    - Easy to filter and group
    
    Cons:
    - More complex processing
    - May create many more rows
    """
    data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'wallet_address': [],
        'coin': [],
        'price': [],
        'size': [],
        'side': [],
        'event_time': [],
        'start_position': [],
        'direction': [],
        'closed_pnl': [],
        'order_id': [],
        'crossed': [],
        'fee': [],
        'transaction_id': [],
        'fee_token': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            msg = json.loads(line)
            
            # Extract top-level info
            local_time = msg.get('local_time')
            block_time = msg.get('block_time')
            block_number = msg.get('block_number')
            
            # Process each event
            for event in msg.get('events', []):
                if len(event) != 2:
                    continue
                
                wallet_address, trade_data = event
                
                # Extract trade information
                data['local_time'].append(local_time)
                data['block_time'].append(block_time)
                data['block_number'].append(block_number)
                data['wallet_address'].append(wallet_address)
                data['coin'].append(trade_data.get('coin'))
                data['price'].append(float(trade_data.get('px', 0)))
                data['size'].append(float(trade_data.get('sz', 0)))
                data['side'].append(trade_data.get('side'))
                data['event_time'].append(trade_data.get('time'))
                data['start_position'].append(float(trade_data.get('startPosition', 0)))
                data['direction'].append(trade_data.get('dir'))
                data['closed_pnl'].append(float(trade_data.get('closedPnl', 0)))
                data['order_id'].append(trade_data.get('oid'))
                data['crossed'].append(trade_data.get('crossed', False))
                data['fee'].append(float(trade_data.get('fee', 0)))
                data['transaction_id'].append(trade_data.get('tid'))
                data['fee_token'].append(trade_data.get('feeToken'))
    
    return pd.DataFrame(data)


# =============================================================================
# APPROACH 4: Hybrid - Block Level with Event Summary
# =============================================================================

def load_jsonl_block_summary(file_path: str) -> pd.DataFrame:
    """
    Hybrid approach: Keep block-level data but add summary stats about events.
    
    Good for when you want to analyze both block-level patterns and 
    get a sense of event activity without exploding the number of rows.
    """
    data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'num_events': [],
        'total_size': [],
        'avg_price': [],
        'buy_count': [],
        'sell_count': [],
        'total_fees': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            msg = json.loads(line)
            
            # Extract basic info
            local_time = msg.get('local_time')
            block_time = msg.get('block_time')
            block_number = msg.get('block_number')
            events = msg.get('events', [])
            
            # Calculate event summary
            num_events = len(events)
            total_size = 0
            total_fees = 0
            buy_count = 0
            sell_count = 0
            prices = []
            
            for event in events:
                if len(event) != 2:
                    continue
                
                _, trade_data = event
                total_size += float(trade_data.get('sz', 0))
                total_fees += float(trade_data.get('fee', 0))
                
                side = trade_data.get('side')
                if side == 'B':
                    buy_count += 1
                elif side == 'A':
                    sell_count += 1
                
                price = float(trade_data.get('px', 0))
                if price > 0:
                    prices.append(price)
            
            avg_price = sum(prices) / len(prices) if prices else 0
            
            # Append to data
            data['local_time'].append(local_time)
            data['block_time'].append(block_time)
            data['block_number'].append(block_number)
            data['num_events'].append(num_events)
            data['total_size'].append(total_size)
            data['avg_price'].append(avg_price)
            data['buy_count'].append(buy_count)
            data['sell_count'].append(sell_count)
            data['total_fees'].append(total_fees)
    
    return pd.DataFrame(data)


# =============================================================================
# PERFORMANCE COMPARISON
# =============================================================================

def compare_approaches():
    """Compare performance of different approaches"""
    # Save sample data
    sample_file = save_sample_data()
    
    approaches = [
        ("Simple (List of Dicts)", load_jsonl_simple),
        ("Dict of Lists", load_jsonl_dict_of_lists),
        ("Flatten Events", load_jsonl_flatten_events),
        ("Block Summary", load_jsonl_block_summary)
    ]
    
    print("Performance Comparison on Sample Data")
    print("=" * 50)
    
    for name, func in approaches:
        start_time = time.time()
        df = func(sample_file)
        end_time = time.time()
        
        print(f"\n{name}:")
        print(f"  Time: {end_time - start_time:.4f}s")
        print(f"  Rows: {len(df)}")
        print(f"  Columns: {len(df.columns)}")
        print(f"  Memory: {df.memory_usage(deep=True).sum() / 1024:.1f} KB")
        
        # Show sample of data
        if len(df) > 0:
            print(f"  Sample columns: {list(df.columns[:5])}")


# =============================================================================
# USAGE EXAMPLES
# =============================================================================

def main():
    """Main function demonstrating different approaches"""
    
    print("JSON Lines to DataFrame Tutorial")
    print("=" * 40)
    
    # Save sample data
    sample_file = save_sample_data()
    print(f"Created sample file: {sample_file}")
    
    # Show sample data format
    print(f"\nSample data format:")
    with open(sample_file, 'r') as f:
        for i, line in enumerate(f):
            if i < 2:  # Show first 2 lines
                data = json.loads(line)
                print(f"  Line {i+1}: {list(data.keys())}")
                if data['events']:
                    print(f"    First event keys: {list(data['events'][0][1].keys())}")
    
    # Run performance comparison
    print("\n" + "=" * 60)
    compare_approaches()
    
    # Show detailed examples
    print("\n" + "=" * 60)
    print("DETAILED EXAMPLES")
    print("=" * 60)
    
    # Example 1: Simple block-level data
    print("\n1. Simple Block-Level Analysis:")
    df_simple = load_jsonl_dict_of_lists(sample_file)
    print(df_simple)
    
    # Example 2: Event-level analysis
    print("\n2. Event-Level Analysis:")
    df_events = load_jsonl_flatten_events(sample_file)
    print(df_events)
    print(f"\nEvent types: {df_events['direction'].value_counts().to_dict()}")
    
    # Example 3: Block summary with metrics
    print("\n3. Block Summary with Metrics:")
    df_summary = load_jsonl_block_summary(sample_file)
    print(df_summary)
    
    print(f"\n✓ Tutorial complete! Check the generated DataFrames above.")


if __name__ == "__main__":
    main()