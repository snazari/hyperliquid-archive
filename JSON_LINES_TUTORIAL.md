# JSON Lines Data to Pandas DataFrame - Complete Tutorial

## Your Data Format

Your data is in **JSON Lines (NDJSON)** format, where each line is a separate JSON object:

```json
{"local_time":"2025-11-01T00:00:00.041839381","block_time":"2025-10-31T23:59:59.972347211","block_number":781702936,"events":[]}
{"local_time":"2025-11-01T00:00:01.381059031","block_time":"2025-11-01T00:00:00.078617617","block_number":781702937,"events":[["0x9266865bb6afb4c4f618544dd3b8c970f17aa664",{"coin":"PURR/USDC","px":"0.12967","sz":"14.0","side":"B","time":1761955200078,"startPosition":"13836023.4082299992","dir":"Buy","closedPnl":"0.0","hash":"0x0000000000000000000000000000000000000000000000000000000000000000","oid":218761682244,"crossed":false,"fee":"-0.00001815","tid":460005683590811,"cloid":"0x00000000000000001a11502348312c7f","feeToken":"USDC","twapId":null}]]}
```

### Structure:
- **Top level**: `local_time`, `block_time`, `block_number`, `events`
- **Events array**: Contains `[wallet_address, trade_data]` pairs
- **Trade data**: Contains `coin`, `px`, `sz`, `side`, `time`, etc.

## Four Main Approaches

### Approach 1: Simple Block-Level Analysis
**Best for**: Getting a high-level overview, fewest rows

```python
import json
import pandas as pd

def load_jsonl_simple(file_path):
    records = []
    with open(file_path, 'r') as f:
        for line in f:
            data = json.loads(line.strip())
            records.append({
                'local_time': data['local_time'],
                'block_time': data['block_time'],
                'block_number': data['block_number'],
                'num_events': len(data['events'])
            })
    return pd.DataFrame(records)
```

**Output**: One row per block/timestamp
- Columns: `local_time`, `block_time`, `block_number`, `num_events`

### Approach 2: Efficient Block-Level (Recommended)
**Best for**: Block analysis with better performance

```python
def load_jsonl_efficient(file_path):
    data = {
        'local_time': [],
        'block_time': [],
        'block_number': [],
        'num_events': []
    }
    
    with open(file_path, 'r') as f:
        for line in f:
            msg = json.loads(line.strip())
            data['local_time'].append(msg['local_time'])
            data['block_time'].append(msg['block_time'])
            data['block_number'].append(msg['block_number'])
            data['num_events'].append(len(msg['events']))
    
    return pd.DataFrame(data)
```

**Benefits**: Faster and lower memory usage than Approach 1

### Approach 3: Flatten All Events (Most Detailed)
**Best for**: Detailed trade analysis, one row per event

```python
def load_jsonl_flatten_events(file_path):
    data = {
        'local_time': [],
        'block_number': [],
        'wallet_address': [],
        'coin': [],
        'price': [],
        'size': [],
        'side': [],
        'direction': [],
        'fee': []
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
    
    df = pd.DataFrame(data)
    
    # Optimize data types
    df['block_number'] = pd.to_numeric(df['block_number'], downcast='integer')
    df['price'] = pd.to_numeric(df['price'], downcast='float')
    df['size'] = pd.to_numeric(df['size'], downcast='float')
    df['fee'] = pd.to_numeric(df['fee'], downcast='float')
    df['coin'] = df['coin'].astype('category')
    
    return df
```

**Output**: One row per trade/event
- Columns: `local_time`, `block_number`, `wallet_address`, `coin`, `price`, `size`, `side`, `direction`, `fee`

### Approach 4: Chunked Processing
**Best for**: Very large files, memory efficiency

```python
def load_jsonl_chunked(file_path, chunk_size=1000):
    def process_chunk(chunk_lines):
        records = []
        for line in chunk_lines:
            data = json.loads(line)
            records.append({
                'local_time': data['local_time'],
                'block_number': data['block_number'],
                'num_events': len(data['events'])
            })
        return pd.DataFrame(records)
    
    chunks = []
    current_chunk = []
    
    with open(file_path, 'r') as f:
        for line in f:
            current_chunk.append(line.strip())
            
            if len(current_chunk) >= chunk_size:
                chunks.append(process_chunk(current_chunk))
                current_chunk = []
        
        if current_chunk:
            chunks.append(process_chunk(current_chunk))
    
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()
```

## Quick Start Examples

### Load your data (choose one):

```python
# For basic block analysis
df_blocks = load_jsonl_efficient('your_file.jsonl')

# For detailed trade analysis
df_events = load_jsonl_flatten_events('your_file.jsonl')

# For large files
df_large = load_jsonl_chunked('your_large_file.jsonl', chunk_size=5000)
```

### Analyze the data:

```python
# Block-level analysis
print(f"Total blocks: {len(df_blocks)}")
print(f"Blocks with events: {df_blocks['num_events'].sum()}")

# Event-level analysis
print(f"Total trades: {len(df_events)}")
print(f"Unique coins: {df_events['coin'].nunique()}")
print(f"Buy vs Sell: {df_events['side'].value_counts()}")

# Group by coin
coin_stats = df_events.groupby('coin').agg({
    'price': ['mean', 'min', 'max'],
    'size': 'sum',
    'fee': 'sum'
})
```

## Performance Tips

1. **Use Approach 2** for most block-level analysis
2. **Use Approach 3** when you need event-level details
3. **Optimize data types** for memory efficiency:
   ```python
   df['block_number'] = pd.to_numeric(df['block_number'], downcast='integer')
   df['price'] = pd.to_numeric(df['price'], downcast='float')
   df['coin'] = df['coin'].astype('category')  # For string columns
   ```
4. **Use chunked processing** for files > 1GB
5. **Consider using `orjson`** for 2-3x faster parsing:
   ```python
   try:
       import orjson as json
       JSON_LOADS = lambda x: json.loads(x)
   except ImportError:
       import json
       JSON_LOADS = json.loads
   ```

## Common Use Cases

### 1. Volume Analysis
```python
# Total volume by coin
volume_by_coin = df_events.groupby('coin')['size'].sum().sort_values(ascending=False)

# Volume over time
df_events['hour'] = pd.to_datetime(df_events['local_time']).dt.hour
hourly_volume = df_events.groupby('hour')['size'].sum()
```

### 2. Trade Pattern Analysis
```python
# Buy vs Sell distribution
side_distribution = df_events['side'].value_counts(normalize=True)

# Most active wallets
wallet_activity = df_events['wallet_address'].value_counts().head(10)

# Fee analysis
fee_by_coin = df_events.groupby('coin')['fee'].sum()
```

### 3. Price Analysis
```python
# Price statistics by coin
price_stats = df_events.groupby('coin')['price'].agg(['mean', 'std', 'min', 'max'])

# Price vs Size correlation
correlation = df_events[['price', 'size']].corr()
```

## File Format Notes

- **JSON Lines**: Each line is a complete JSON object
- **No commas** between JSON objects
- **File extension**: `.jsonl` or `.ndjson`
- **Encoding**: UTF-8 (standard)
- **Large file friendly**: Easy to process line by line

## Next Steps

1. **Start with Approach 2** for block-level analysis
2. **Switch to Approach 3** if you need event details
3. **Use chunked processing** if you run out of memory
4. **Optimize data types** for better performance
5. **Consider caching** processed results with `df.to_parquet()`

The examples I've created (`complete_jsonl_guide.py`, `json_lines_tutorial.py`) demonstrate all these approaches with working code you can adapt for your specific needs.