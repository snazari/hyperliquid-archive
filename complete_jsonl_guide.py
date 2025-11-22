"""
JSON Lines (NDJSON) to Pandas DataFrame - Complete Guide

Your data format is JSON Lines (Newline Delimited JSON), where each line is a separate JSON object.
This is a common format for large datasets because it's easy to process line by line.

Data Structure Analysis:
- Each line: {"local_time": "...", "block_time": "...", "block_number": N, "events": [...]}
- "events": Array of [wallet_address, trade_data] pairs
- Each trade_data: {"coin": "...", "px": "...", "sz": "...", "side": "...", ...}

Four main approaches to load this data:
"""

import json
import pandas as pd
from pathlib import Path
import time

def approach_1_simple_block_level(file_path):
    """Approach 1: Simple block-level summary (fewest rows)"""
    print("Approach 1: Block-Level Summary")
    print("-" * 35)
    
    records = []
    with open(file_path, 'r') as f:
        for line in f:
            data = json.loads(line.strip())
            records.append({
                'local_time': data['local_time'],
                'block_time': data['block_time'],
                'block_number': data['block_number'],
                'num_events': len(data['events']),
                'has_events': len(data['events']) > 0
            })
    
    df = pd.DataFrame(records)
    print(f"Shape: {df.shape}")
    print(df.head())
    return df


def approach_2_efficient_block_level(file_path):
    """Approach 2: Efficient dict-of-lists (faster, lower memory)"""
    print("\\nApproach 2: Efficient Block-Level")
    print("-" * 35)
    
    data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'num_events': [],
        'has_events': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            msg = json.loads(line.strip())
            data['local_time'].append(msg['local_time'])
            data['block_time'].append(msg['block_time'])
            data['block_number'].append(msg['block_number'])
            data['num_events'].append(len(msg['events']))
            data['has_events'].append(len(msg['events']) > 0)
    
    df = pd.DataFrame(data)
    print(f"Shape: {df.shape}")
    print(df.head())
    return df


def approach_3_flatten_all_events(file_path):
    """Approach 3: Flatten events (one row per trade/event)"""
    print("\\nApproach 3: Flatten All Events")
    print("-" * 35)
    
    data = {
        'local_time': [],
        'block_number': [],
        'wallet_address': [],
        'coin': [],
        'price': [],
        'size': [],
        'side': [],
        'direction': [],
        'fee': [],
        'is_buy': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            msg = json.loads(line.strip())
            local_time = msg['local_time']
            block_number = msg['block_number']
            
            for event in msg['events']:
                if len(event) != 2:
                    continue
                    
                wallet, trade = event
                
                data['local_time'].append(local_time)
                data['block_number'].append(block_number)
                data['wallet_address'].append(wallet)
                data['coin'].append(trade['coin'])
                data['price'].append(float(trade['px']))
                data['size'].append(float(trade['sz']))
                data['side'].append(trade['side'])
                data['direction'].append(trade['dir'])
                data['fee'].append(float(trade['fee']))
                data['is_buy'].append(trade['side'] == 'B')  # B = Buy, A = Ask/Sell
    
    df = pd.DataFrame(data)
    
    # Optimize data types
    df['block_number'] = pd.to_numeric(df['block_number'], downcast='integer')
    df['price'] = pd.to_numeric(df['price'], downcast='float')
    df['size'] = pd.to_numeric(df['size'], downcast='float')
    df['fee'] = pd.to_numeric(df['fee'], downcast='float')
    df['coin'] = df['coin'].astype('category')
    df['side'] = df['side'].astype('category')
    df['direction'] = df['direction'].astype('category')
    
    print(f"Shape: {df.shape}")
    if len(df) > 0:
        print(df.head())
        print(f"\\nEvent breakdown by coin:")
        print(df['coin'].value_counts())
    return df


def approach_4_chunked_processing(file_path, chunk_size=100):
    """Approach 4: Process in chunks (for very large files)"""
    print("\\nApproach 4: Chunked Processing")
    print("-" * 35)
    
    def process_chunk(chunk_data):
        """Process a chunk of lines"""
        records = []
        for line in chunk_data:
            data = json.loads(line)
            records.append({
                'local_time': data['local_time'],
                'block_number': data['block_number'],
                'num_events': len(data['events'])
            })
        return pd.DataFrame(records)
    
    # Read file in chunks
    chunks = []
    current_chunk = []
    
    with open(file_path, 'r') as f:
        for line in f:
            current_chunk.append(line.strip())
            
            if len(current_chunk) >= chunk_size:
                chunks.append(process_chunk(current_chunk))
                current_chunk = []
        
        # Process remaining lines
        if current_chunk:
            chunks.append(process_chunk(current_chunk))
    
    # Combine all chunks
    df = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()
    print(f"Processed in {len(chunks)} chunks")
    print(f"Shape: {df.shape}")
    if len(df) > 0:
        print(df.head())
    return df


def create_sample_data():
    """Create sample data for demonstration"""
    sample_lines = [
        '{"local_time":"2025-11-01T00:00:00.041839381","block_time":"2025-10-31T23:59:59.972347211","block_number":781702936,"events":[]}',
        '{"local_time":"2025-11-01T00:00:01.381059031","block_time":"2025-11-01T00:00:00.078617617","block_number":781702937,"events":[["0x9266865bb6afb4c4f618544dd3b8c970f17aa664",{"coin":"BTC/USDC","px":"45000.50","sz":"0.1","side":"B","time":1761955200078,"dir":"Buy","fee":"-0.001","tid":123}]]}',
        '{"local_time":"2025-11-01T00:00:02.123456789","block_time":"2025-11-01T00:00:01.078617617","block_number":781702938,"events":[["0x123",{"coin":"ETH/USDC","px":"2800.25","sz":"2.5","side":"A","time":1761955201000,"dir":"Sell","fee":"0.005","tid":124}],["0x456",{"coin":"BTC/USDC","px":"45001.00","sz":"0.05","side":"B","time":1761955201001,"dir":"Buy","fee":"-0.0005","tid":125}]]}'
    ]
    
    with open('demo_data.jsonl', 'w') as f:
        for line in sample_lines:
            f.write(line + '\n')
    
    return 'demo_data.jsonl'


def main():
    """Demonstrate all approaches"""
    print("JSON Lines to DataFrame - Complete Guide")
    print("=" * 50)
    
    # Create sample data
    demo_file = create_sample_data()
    print(f"Created demo data: {demo_file}")
    
    # Show raw data format
    print("\\nRaw data format:")
    with open(demo_file, 'r') as f:
        for i, line in enumerate(f, 1):
            data = json.loads(line)
            print(f"  Line {i}: {list(data.keys())} -> {len(data['events'])} events")
    
    # Demonstrate each approach
    print("\\n" + "=" * 60)
    
    # Approach 1: Simple
    start_time = time.time()
    df1 = approach_1_simple_block_level(demo_file)
    time1 = time.time() - start_time
    
    # Approach 2: Efficient
    start_time = time.time()
    df2 = approach_2_efficient_block_level(demo_file)
    time2 = time.time() - start_time
    
    # Approach 3: Flatten events
    start_time = time.time()
    df3 = approach_3_flatten_all_events(demo_file)
    time3 = time.time() - start_time
    
    # Approach 4: Chunked
    start_time = time.time()
    df4 = approach_4_chunked_processing(demo_file, chunk_size=2)
    time4 = time.time() - start_time
    
    # Performance comparison
    print("\\n" + "=" * 60)
    print("PERFORMANCE COMPARISON")
    print("=" * 60)
    
    approaches = [
        ("Simple Block-Level", df1, time1),
        ("Efficient Block-Level", df2, time2),
        ("Flatten Events", df3, time3),
        ("Chunked Processing", df4, time4)
    ]
    
    for name, df, t in approaches:
        memory_mb = df.memory_usage(deep=True).sum() / 1024**2
        print(f"{name}:")
        print(f"  Time: {t:.4f}s")
        print(f"  Rows: {len(df):,}")
        print(f"  Memory: {memory_mb:.2f} MB")
        print(f"  Columns: {len(df.columns)}")
        print()
    
    # Clean up
    import os
    os.remove(demo_file)
    
    print("✓ Demo complete! Choose the approach that fits your needs:")
    print("  • Approach 1-2: For block-level analysis")
    print("  • Approach 3: For event-level analysis (most detailed)")
    print("  • Approach 4: For very large files (memory efficient)")


if __name__ == "__main__":
    main()