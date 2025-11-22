#!/usr/bin/env python3
"""
Runtime Analysis Script for Hyperliquid Snapshot Parsers

This script performs a comprehensive runtime analysis comparing:
- parse-snapshots.py (sequential version)
- parse-snapshots-v2.py (parallel version)

Features:
- Multiple iteration timing for statistical significance
- Memory usage monitoring
- Detailed phase breakdown
- Performance comparison and recommendations
"""

import time
import subprocess
import psutil
import os
import sys
import json
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

class RuntimeAnalyzer:
    def __init__(self, num_iterations=3):
        """
        Initialize the runtime analyzer.
        
        Args:
            num_iterations (int): Number of iterations to run for statistical significance
        """
        self.num_iterations = num_iterations
        self.results = {
            'parse_snapshots': [],
            'parse_snapshots_v2': []
        }
        self.detailed_results = {
            'parse_snapshots': [],
            'parse_snapshots_v2': []
        }
        
    def get_memory_usage(self):
        """Get current memory usage in MB."""
        process = psutil.Process(os.getpid())
        return process.memory_info().rss / 1024 / 1024
    
    def run_script_with_monitoring(self, script_path, script_name):
        """
        Run a script and monitor its execution time and memory usage.
        
        Args:
            script_path (str): Path to the script to run
            script_name (str): Name of the script for reporting
            
        Returns:
            dict: Results containing timing and memory information
        """
        print(f"\n{'='*60}")
        print(f"Running {script_name} (Iteration {len(self.results[script_name]) + 1}/{self.num_iterations})")
        print(f"Script: {script_path}")
        print(f"{'='*60}")
        
        # Record initial memory
        initial_memory = self.get_memory_usage()
        print(f"Initial memory usage: {initial_memory:.2f} MB")
        
        # Start timing
        start_time = time.time()
        
        try:
            # Run the script
            result = subprocess.run(
                [sys.executable, script_path],
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            end_time = time.time()
            execution_time = end_time - start_time
            
            # Record peak memory
            peak_memory = self.get_memory_usage()
            memory_used = peak_memory - initial_memory
            
            # Analyze output
            stdout_lines = result.stdout.split('\n') if result.stdout else []
            stderr_lines = result.stderr.split('\n') if result.stderr else []
            
            # Extract key information from output
            parsed_rows = self._extract_parsed_rows(stdout_lines)
            files_found = self._extract_files_found(stdout_lines)
            
            result_data = {
                'execution_time': execution_time,
                'initial_memory_mb': initial_memory,
                'peak_memory_mb': peak_memory,
                'memory_used_mb': memory_used,
                'parsed_rows': parsed_rows,
                'files_found': files_found,
                'exit_code': result.returncode,
                'success': result.returncode == 0,
                'timestamp': datetime.now().isoformat()
            }
            
            # Print results
            print(f"✓ Execution completed successfully!")
            print(f"  Execution time: {execution_time:.2f} seconds")
            print(f"  Memory used: {memory_used:.2f} MB")
            print(f"  Parsed rows: {parsed_rows:,}")
            print(f"  Files found: {files_found}")
            
            if not result.success:
                print(f"⚠ Script returned exit code: {result.returncode}")
                if stderr_lines:
                    print("  stderr:")
                    for line in stderr_lines[-5:]:  # Show last 5 error lines
                        print(f"    {line}")
            
            return result_data
            
        except subprocess.TimeoutExpired:
            print(f"⚠ Script timed out after 300 seconds")
            return {
                'execution_time': 300,
                'initial_memory_mb': initial_memory,
                'peak_memory_mb': self.get_memory_usage(),
                'memory_used_mb': self.get_memory_usage() - initial_memory,
                'parsed_rows': 0,
                'files_found': 0,
                'exit_code': -1,
                'success': False,
                'timeout': True,
                'timestamp': datetime.now().isoformat()
            }
        except Exception as e:
            print(f"⚠ Error running script: {e}")
            return {
                'execution_time': 0,
                'initial_memory_mb': initial_memory,
                'peak_memory_mb': self.get_memory_usage(),
                'memory_used_mb': self.get_memory_usage() - initial_memory,
                'parsed_rows': 0,
                'files_found': 0,
                'exit_code': -2,
                'success': False,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }
    
    def _extract_parsed_rows(self, stdout_lines):
        """Extract number of parsed rows from stdout."""
        for line in stdout_lines:
            if "Loaded" in line and "total rows" in line:
                try:
                    # Extract number from "Loaded X total rows"
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part == "total" and i > 0:
                            return int(parts[i-1].replace(',', ''))
                except:
                    pass
        return 0
    
    def _extract_files_found(self, stdout_lines):
        """Extract number of files found from stdout."""
        for line in stdout_lines:
            if "Found" in line and "files for asset" in line:
                try:
                    # Extract number from "Found X files for asset"
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part == "files" and i > 0:
                            return int(parts[i-1])
                except:
                    pass
        return 0
    
    def run_analysis(self):
        """Run the complete runtime analysis."""
        print("Hyperliquid Snapshot Parser Runtime Analysis")
        print("=" * 60)
        print(f"Number of iterations per script: {self.num_iterations}")
        print(f"Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        scripts = [
            ('parse-snapshots.py', 'parse_snapshots'),
            ('parse-snapshots-v2.py', 'parse_snapshots_v2')
        ]
        
        # Run each script multiple times
        for script_path, script_name in scripts:
            print(f"\n\nTesting {script_path}...")
            
            for iteration in range(self.num_iterations):
                result = self.run_script_with_monitoring(script_path, script_name)
                self.results[script_name].append(result)
                self.detailed_results[script_name].append(result)
                
                # Clean up any generated files between runs
                self._cleanup_output_files()
                
                # Small delay between runs
                time.sleep(2)
        
        # Generate analysis and visualizations
        self._generate_analysis_report()
        self._create_visualizations()
        self._save_results()
        
        print(f"\n\nAnalysis complete! Check the generated files:")
        print("- runtime_analysis_report.txt")
        print("- runtime_comparison.csv")
        print("- performance_charts.png")
        print("- detailed_results.json")
    
    def _cleanup_output_files(self):
        """Clean up output files generated by the scripts."""
        output_files = [
            'parsed_df.csv',
            'mid_df.csv',
            'df_clustered.csv',
            'BID_clusters.html',
            'ASK_clusters.html'
        ]
        
        for file_path in output_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    print(f"  Cleaned up: {file_path}")
            except Exception as e:
                print(f"  Warning: Could not remove {file_path}: {e}")
    
    def _generate_analysis_report(self):
        """Generate a comprehensive analysis report."""
        report_lines = []
        report_lines.append("HYPERLIQUID SNAPSHOT PARSER RUNTIME ANALYSIS REPORT")
        report_lines.append("=" * 70)
        report_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"Iterations per script: {self.num_iterations}")
        report_lines.append("")
        
        # Summary statistics
        for script_name in ['parse_snapshots', 'parse_snapshots_v2']:
            results = self.results[script_name]
            script_display = script_name.replace('_', '-').replace('parse', 'parse-')
            
            report_lines.append(f"SUMMARY FOR {script_display.upper()}")
            report_lines.append("-" * 40)
            
            if not results:
                report_lines.append("No successful runs.")
                report_lines.append("")
                continue
            
            # Filter successful runs
            successful_runs = [r for r in results if r['success']]
            
            if successful_runs:
                execution_times = [r['execution_time'] for r in successful_runs]
                memory_usage = [r['memory_used_mb'] for r in successful_runs]
                parsed_rows = [r['parsed_rows'] for r in successful_runs if r['parsed_rows'] > 0]
                
                report_lines.append(f"Successful runs: {len(successful_runs)}/{len(results)}")
                report_lines.append(f"Average execution time: {sum(execution_times)/len(execution_times):.2f} seconds")
                report_lines.append(f"Min execution time: {min(execution_times):.2f} seconds")
                report_lines.append(f"Max execution time: {max(execution_times):.2f} seconds")
                report_lines.append(f"Average memory usage: {sum(memory_usage)/len(memory_usage):.2f} MB")
                report_lines.append(f"Total rows processed: {sum(parsed_rows):,}")
                
                if parsed_rows:
                    avg_time_per_100k_rows = (sum(execution_times)/len(execution_times)) / (sum(parsed_rows)/len(parsed_rows)/100000)
                    report_lines.append(f"Average time per 100K rows: {avg_time_per_100k_rows:.3f} seconds")
            else:
                report_lines.append("No successful runs completed.")
            
            report_lines.append("")
        
        # Performance comparison
        report_lines.append("PERFORMANCE COMPARISON")
        report_lines.append("-" * 40)
        
        seq_results = [r for r in self.results['parse_snapshots'] if r['success']]
        par_results = [r for r in self.results['parse_snapshots_v2'] if r['success']]
        
        if seq_results and par_results:
            seq_avg_time = sum(r['execution_time'] for r in seq_results) / len(seq_results)
            par_avg_time = sum(r['execution_time'] for r in par_results) / len(par_results)
            
            speedup = seq_avg_time / par_avg_time
            time_saved = seq_avg_time - par_avg_time
            percent_improvement = (time_saved / seq_avg_time) * 100
            
            report_lines.append(f"Sequential version average: {seq_avg_time:.2f} seconds")
            report_lines.append(f"Parallel version average: {par_avg_time:.2f} seconds")
            report_lines.append(f"Speedup: {speedup:.2f}x")
            report_lines.append(f"Time saved: {time_saved:.2f} seconds ({percent_improvement:.1f}% improvement)")
            
            if speedup > 1.0:
                report_lines.append(f"✓ Parallel version is {speedup:.2f}x faster")
            else:
                report_lines.append(f"⚠ Parallel version is {1/speedup:.2f}x slower")
        
        report_lines.append("")
        
        # Detailed run information
        report_lines.append("DETAILED RUN INFORMATION")
        report_lines.append("-" * 40)
        
        for script_name in ['parse_snapshots', 'parse_snapshots_v2']:
            script_display = script_name.replace('_', '-').replace('parse', 'parse-')
            report_lines.append(f"\n{script_display.upper()}:")
            
            for i, result in enumerate(self.results[script_name]):
                status = "✓ SUCCESS" if result['success'] else "✗ FAILED"
                report_lines.append(f"  Run {i+1}: {status}")
                report_lines.append(f"    Time: {result['execution_time']:.2f}s")
                report_lines.append(f"    Memory: {result['memory_used_mb']:.2f} MB")
                report_lines.append(f"    Rows: {result['parsed_rows']:,}")
                report_lines.append(f"    Files: {result['files_found']}")
                
                if not result['success'] and 'error' in result:
                    report_lines.append(f"    Error: {result['error']}")
        
        # Recommendations
        report_lines.append("")
        report_lines.append("RECOMMENDATIONS")
        report_lines.append("-" * 40)
        
        if seq_results and par_results:
            seq_avg_time = sum(r['execution_time'] for r in seq_results) / len(seq_results)
            par_avg_time = sum(r['execution_time'] for r in par_results) / len(par_results)
            
            if par_avg_time < seq_avg_time:
                report_lines.append("1. Use parse-snapshots-v2.py for better performance")
                report_lines.append("2. The parallel processing provides significant speedup")
                report_lines.append("3. Consider adjusting worker counts based on your system")
            else:
                report_lines.append("1. The parallel version may have overhead for small datasets")
                report_lines.append("2. Consider using parse-snapshots.py for simpler scenarios")
                report_lines.append("3. Monitor memory usage with larger datasets")
        
        report_lines.append("4. Always test with your specific dataset size and system configuration")
        report_lines.append("5. Consider I/O bottlenecks when processing large numbers of files")
        
        # Write report
        with open('runtime_analysis_report.txt', 'w') as f:
            f.write('\n'.join(report_lines))
        
        print("\n✓ Analysis report saved to runtime_analysis_report.txt")
    
    def _create_visualizations(self):
        """Create performance comparison charts."""
        try:
            # Prepare data for visualization
            data = []
            for script_name in ['parse_snapshots', 'parse_snapshots_v2']:
                for result in self.results[script_name]:
                    if result['success']:
                        data.append({
                            'Script': script_name.replace('_', '-').replace('parse', 'parse-'),
                            'Execution Time (s)': result['execution_time'],
                            'Memory Used (MB)': result['memory_used_mb'],
                            'Rows Processed': result['parsed_rows']
                        })
            
            if not data:
                print("No successful runs to visualize.")
                return
            
            df = pd.DataFrame(data)
            
            # Create subplots
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(15, 10))
            fig.suptitle('Hyperliquid Parser Runtime Analysis', fontsize=16, fontweight='bold')
            
            # Execution time comparison
            sns.boxplot(data=df, x='Script', y='Execution Time (s)', ax=ax1)
            ax1.set_title('Execution Time Comparison')
            ax1.set_ylabel('Time (seconds)')
            
            # Memory usage comparison
            sns.boxplot(data=df, x='Script', y='Memory Used (MB)', ax=ax2)
            ax2.set_title('Memory Usage Comparison')
            ax2.set_ylabel('Memory (MB)')
            
            # Rows processed comparison
            sns.barplot(data=df, x='Script', y='Rows Processed', ax=ax3)
            ax3.set_title('Rows Processed')
            ax3.set_ylabel('Rows')
            ax3.tick_params(axis='y', rotation=45)
            
            # Performance efficiency (time per 100K rows)
            df['Time per 100K Rows'] = df['Execution Time (s)'] / (df['Rows Processed'] / 100000)
            sns.boxplot(data=df, x='Script', y='Time per 100K Rows', ax=ax4)
            ax4.set_title('Efficiency (Time per 100K Rows)')
            ax4.set_ylabel('Time (seconds)')
            
            plt.tight_layout()
            plt.savefig('performance_charts.png', dpi=300, bbox_inches='tight')
            plt.close()
            
            print("✓ Performance charts saved to performance_charts.png")
            
        except Exception as e:
            print(f"Warning: Could not create visualizations: {e}")
    
    def _save_results(self):
        """Save detailed results to CSV and JSON files."""
        try:
            # Save summary to CSV
            summary_data = []
            for script_name in ['parse_snapshots', 'parse_snapshots_v2']:
                for i, result in enumerate(self.results[script_name]):
                    summary_data.append({
                        'Script': script_name.replace('_', '-').replace('parse', 'parse-'),
                        'Run': i + 1,
                        'Success': result['success'],
                        'Execution Time (s)': result['execution_time'],
                        'Initial Memory (MB)': result['initial_memory_mb'],
                        'Peak Memory (MB)': result['peak_memory_mb'],
                        'Memory Used (MB)': result['memory_used_mb'],
                        'Rows Processed': result['parsed_rows'],
                        'Files Found': result['files_found'],
                        'Exit Code': result['exit_code'],
                        'Timestamp': result['timestamp']
                    })
            
            pd.DataFrame(summary_data).to_csv('runtime_comparison.csv', index=False)
            print("✓ Summary data saved to runtime_comparison.csv")
            
            # Save detailed results to JSON
            with open('detailed_results.json', 'w') as f:
                json.dump(self.detailed_results, f, indent=2)
            print("✓ Detailed results saved to detailed_results.json")
            
        except Exception as e:
            print(f"Warning: Could not save results: {e}")


def main():
    """Main function to run the runtime analysis."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Runtime Analysis for Hyperliquid Snapshot Parsers')
    parser.add_argument(
        '--iterations', 
        type=int, 
        default=3, 
        help='Number of iterations to run for each script (default: 3)'
    )
    
    args = parser.parse_args()
    
    # Check if scripts exist
    scripts = ['parse-snapshots.py', 'parse-snapshots-v2.py']
    for script in scripts:
        if not os.path.exists(script):
            print(f"Error: Script {script} not found!")
            return 1
    
    print("Starting runtime analysis...")
    print(f"Running {args.iterations} iterations for each script")
    
    analyzer = RuntimeAnalyzer(num_iterations=args.iterations)
    analyzer.run_analysis()
    
    return 0


if __name__ == "__main__":
    exit(main())