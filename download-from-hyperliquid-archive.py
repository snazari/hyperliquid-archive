import yaml
import subprocess
import os

# Load the configuration from a YAML file
def load_config(config_path):
    with open(config_path, 'r') as file:
        return yaml.safe_load(file)

# Function to download and decompress data
def download_and_decompress(s3_path, local_path):
    # Download using AWS CLI
    subprocess.run(['aws', 's3', 'cp', s3_path, local_path, '--request-payer', 'requester'])
    
    # Decompress using LZ4
    subprocess.run(['lz4', '-d', local_path, local_path.replace('.lz4', '')])

    # Optionally remove the .lz4 file after decompression
    os.remove(local_path)

# Main function to handle the download process
def main():
    # Load configuration
    config = load_config('asset_config.yaml')

    date_range = config['date_range']
    asset = config['asset']
    base_s3_path = 's3://hyperliquid-archive/market_data'

    # Loop through dates and download files
    for date in date_range:
        for hour in range(24):
            s3_file = f'{base_s3_path}/{date}/{hour}/l2Book/{asset}.lz4'
            local_file = f'./data/{date}_{hour}_{asset}.lz4'
            
            # Make sure local directory exists
            os.makedirs(os.path.dirname(local_file), exist_ok=True)
            
            # Download and decompress
            download_and_decompress(s3_file, local_file)

    # You could add similar logic for trade data if needed

if __name__ == '__main__':
    main()
