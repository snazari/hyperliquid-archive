"""
Real-World Example: Processing Large JSON Lines Files

This script shows practical approaches for processing large JSON Lines files,
including memory-efficient techniques and data type optimization.
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
import time
from typing import Iterator, Dict, Any

def load_large_jsonl_efficient(file_path: str, chunk_size: int = 1000) -> Iterator[pd.DataFrame]:
    """
    Process large JSON Lines files in chunks to manage memory usage.
    
    Args:
        file_path: Path to JSON Lines file
        chunk_size: Number of lines to process before yielding DataFrame
        
    Yields:
        DataFrames with processed data
    """
    chunk_data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'num_events': [],
        'total_size': [],
        'buy_ratio': [],
        'avg_price': []
    }
    
    line_count = 0
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            
            # Process the line
            events = msg.get('events', [])
            
            # Calculate metrics
            num_events = len(events)
            total_size = sum(float(event[1].get('sz', 0)) for event in events if len(event) == 2)
            
            # Count buy vs sell
            buy_count = sum(1 for event in events if len(event) == 2 and event[1].get('side') == 'B')
            buy_ratio = buy_count / num_events if num_events > 0 else 0
            
            # Average price
            prices = [float(event[1].get('px', 0)) for event in events if len(event) == 2 and float(event[1].get('px', 0)) > 0]
            avg_price = sum(prices) / len(prices) if prices else 0
            
            # Add to chunk
            chunk_data['local_time'].append(msg.get('local_time'))
            chunk_data['block_time'].append(msg.get('block_time'))
            chunk_data['block_number'].append(msg.get('block_number'))
            chunk_data['num_events'].append(num_events)
            chunk_data['total_size'].append(total_size)
            chunk_data['buy_ratio'].append(buy_ratio)
            chunk_data['avg_price'].append(avg_price)
            
            line_count += 1
            
            # Yield chunk when full
            if line_count >= chunk_size:
                yield pd.DataFrame(chunk_data)
                chunk_data = {
                    'local_time': [],
                    'block_time': [],
                    'block_number': [],
                    'num_events': [],
                    'total_size': [],
                    'buy_ratio': [],
                    'avg_price': []
                }
                line_count = 0
    
    # Yield remaining data
    if line_count > 0:
        yield pd.DataFrame(chunk_data)


def analyze_events_in_detail(file_path: str, max_events: int = 10000) -> pd.DataFrame:
    """
    Detailed event analysis with data type optimization.
    
    Args:
        file_path: Path to JSON Lines file
        max_events: Maximum number of events to process (for memory management)
        
    Returns:
        DataFrame with optimized data types
    """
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
        'order_id': [],
        'is_crossed': []
    }
    
    event_count = 0
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            
            local_time = msg.get('local_time')
            block_number = msg.get('block_number')
            
            for event in msg.get('events', []):
                if len(event) != 2:
                    continue
                
                wallet_address, trade_data = event
                
                data['local_time'].append(local_time)
                data['block_number'].append(block_number)
                data['wallet_address'].append(wallet_address)
                data['coin'].append(trade_data.get('coin'))
                data['price'].append(float(trade_data.get('px', 0)))
                data['size'].append(float(trade_data.get('sz', 0)))
                data['side'].append(trade_data.get('side'))
                data['direction'].append(trade_data.get('dir'))
                data['fee'].append(float(trade_data.get('fee', 0)))
                data['order_id'].append(trade_data.get('oid'))
                data['is_crossed'].append(trade_data.get('crossed', False))
                
                event_count += 1
                
                # Limit processing for demo
                if event_count >= max_events:
                    break
            
            if event_count >= max_events:
                break
    
    # Create DataFrame
    df = pd.DataFrame(data)
    
    # Optimize data types for memory efficiency
    df['block_number'] = pd.to_numeric(df['block_number'], downcast='integer')
    df['price'] = pd.to_numeric(df['price'], downcast='float')
    df['size'] = pd.to_numeric(df['size'], downcast='float')
    df['fee'] = pd.to_numeric(df['fee'], downcast='float')
    df['order_id'] = pd.to_numeric(df['order_id'], downcast='integer')
    
    # Convert to categorical for string columns (saves memory)
    df['coin'] = df['coin'].astype('category')
    df['side'] = df['side'].astype('category')
    df['direction'] = df['direction'].astype('category')
    
    return df


def create_sample_large_file(filename: str = "large_sample.jsonl", num_blocks: int = 100):
    """
    Create a larger sample file for testing chunked processing.
    """
    import random
    
    coins = ["BTC/USDC", "ETH/USDC", "PURR/USDC", "@1", "@2"]
    directions = ["Buy", "Sell", "Spot Dust Conversion"]
    sides = ["A", "B"]
    
    with open(filename, 'w') as f:
        for i in range(num_blocks):
            # Create block
            block = {
                "local_time": f"2025-11-01T00:00:{(i%60):02d}.{(i*1000)%1000000000:09d}",
                "block_time": f"2025-10-31T23:59:59.{((i-1)*1000)%1000000000:09d}",
                "block_number": 781702936 + i,
                "events": []
            }
            
            # Add random number of events
            num_events = random.randint(0, 50)
            for j in range(num_events):
                event = [
                    f"0x{''.join(random.choices('0123456789abcdef', k=40))}",
                    {
                        "coin": random.choice(coins),
                        "px": f"{random.uniform(0.001, 100000):.6f}",
                        "sz": f"{random.uniform(0.001, 100):.6f}",
                        "side": random.choice(sides),
                        "time": 1761955200078 + i,
                        "startPosition": f"{random.uniform(0, 1000000):.8f}",
                        "dir": random.choice(directions),
                        "closedPnl": f"{random.uniform(-100, 100):.8f}",
                        "hash": f"0x{''.join(random.choices('0123456789abcdef', k=64))}",
                        "oid": random.randint(100000000, 999999999),
                        "crossed": random.choice([True, False]),
                        "fee": f"{random.uniform(-0.1, 0.1):.8f}",
                        "tid": random.randint(100000000000000, 999999999999999),
                        "cloid": f"0x{''.join(random.choices('0123456789abcdef', k=32))}",
                        "feeToken": "USDC",
                        "twapId": None
                    }
                ]
                block["events"].append(event)
            
            f.write(json.dumps(block) + "\\n")


def demonstrate_chunked_processing(filename: str):
    """Demonstrate processing large files in chunks"""
    print("Demonstrating Chunked Processing")
    print("=" * 40)
    
    start_time = time.time()
    total_blocks = 0
    total_events = 0
    
    # Process file in chunks
    for i, chunk_df in enumerate(load_large_jsonl_efficient(filename, chunk_size=10)):
        total_blocks += len(chunk_df)
        total_events += chunk_df['num_events'].sum()
        
        if i < 3:  # Show first few chunks
            print(f"\\nChunk {i+1}:")
            print(f"  Blocks: {len(chunk_df)}")
            print(f"  Total events: {chunk_df['num_events'].sum()}")
            print(f"  Avg events per block: {chunk_df['num_events'].mean():.1f}")
            print(f"  Avg buy ratio: {chunk_df['buy_ratio'].mean():.2f}")
    
    processing_time = time.time() - start_time
    
    print(f"\\nProcessing Summary:")
    print(f"  Total blocks processed: {total_blocks}")
    print(f"  Total events: {total_events:,}")
    print(f"  Processing time: {processing_time:.2f}s")
    print(f"  Blocks per second: {total_blocks/processing_time:.0f}")


def demonstrate_detailed_analysis(filename: str):
    """Demonstrate detailed event analysis"""
    print("\\n" + "=" * 50)
    print("Detailed Event Analysis")
    print("=" * 50)
    
    start_time = time.time()
    df = analyze_events_in_detail(filename, max_events=5000)
    analysis_time = time.time() - start_time
    
    print(f"\\nAnalysis completed in {analysis_time:.2f}s")
    print(f"Events processed: {len(df):,}")
    print(f"Memory usage: {df.memory_usage(deep=True).sum() / 1024**2:.2f} MB")
    
    # Show basic statistics
    print(f"\\nBasic Statistics:")
    print(f"  Unique coins: {df['coin'].nunique()}")
    print(f"  Unique wallets: {df['wallet_address'].nunique()}")
    print(f"  Price range: ${df['price'].min():.6f} - ${df['price'].max():.6f}")
    print(f"  Size range: {df['size'].min():.6f} - {df['size'].max():.6f}")
    
    # Show top coins by volume
    print(f"\\nTop coins by total size:")
    coin_volumes = df.groupby('coin')['size'].sum().sort_values(ascending=False).head()
    for coin, volume in coin_volumes.items():
        print(f"  {coin}: {volume:.2f}")
    
    # Show side distribution
    print(f"\\nSide distribution:")
    side_dist = df['side'].value_counts(normalize=True)
    for side, pct in side_dist.items():
        print(f"  Side {side}: {pct:.1%}")
    
    # Show direction distribution
    print(f"\\nDirection distribution:")
    dir_dist = df['direction'].value_counts()
    for direction, count in dir_dist.items():
        print(f"  {direction}: {count:,}")


def main():
    """Main function demonstrating real-world usage"""
    print("Real-World JSON Lines Processing")
    print("=" * 40)
    
    # Create sample large file
    print("Creating large sample file...")
    create_sample_large_file("large_sample.jsonl", 1000)
    print("✓ Created large_sample.jsonl")
    
    # Demonstrate chunked processing
    demonstrate_chunked_processing("large_sample.jsonl")
    
    # Demonstrate detailed analysis
    demonstrate_detailed_analysis("large_sample.jsonl")
    
    print(f"\\n✓ Real-world processing demo complete!")
    
    # Cleanup
    import os
    for filename in ["sample_data.jsonl", "large_sample.jsonl"]:
        if os.path.exists(filename):
            os.remove(filename)


if __name__ == "__main__":
    main()