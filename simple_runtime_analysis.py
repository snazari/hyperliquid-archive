#!/usr/bin/env python3
"""
Simple Runtime Analysis Script for Hyperliquid Snapshot Parsers

This script performs a basic runtime comparison between:
- parse-snapshots.py (sequential version)
- parse-snapshots-v2.py (parallel version)
"""

import time
import subprocess
import sys
import json
import os
from datetime import datetime
from pathlib import Path

def run_script_timing(script_path, script_name, num_runs=3):
    """
    Run a script multiple times and measure execution time.
    
    Args:
        script_path (str): Path to the script to run
        script_name (str): Name of the script for reporting
        num_runs (int): Number of times to run the script
    
    Returns:
        dict: Results containing timing information
    """
    print(f"\n{'='*60}")
    print(f"Testing {script_name}")
    print(f"Script: {script_path}")
    print(f"Number of runs: {num_runs}")
    print(f"{'='*60}")
    
    execution_times = []
    results = []
    
    for run in range(num_runs):
        print(f"\nRun {run + 1}/{num_runs}")
        print(f"Starting at {datetime.now().strftime('%H:%M:%S')}")
        
        start_time = time.time()
        
        try:
            # Run the script
            result = subprocess.run(
                [sys.executable, script_path],
                capture_output=True,
                text=True,
                timeout=600  # 10 minute timeout
            )
            
            end_time = time.time()
            execution_time = end_time - start_time
            execution_times.append(execution_time)
            
            # Analyze output for key metrics
            stdout_lines = result.stdout.split('\n') if result.stdout else []
            
            # Extract parsed rows count
            parsed_rows = 0
            files_found = 0
            
            for line in stdout_lines:
                if "Loaded" in line and "total rows" in line:
                    try:
                        parts = line.split()
                        for i, part in enumerate(parts):
                            if part == "total" and i > 0:
                                parsed_rows = int(parts[i-1].replace(',', ''))
                                break
                    except:
                        pass
                
                if "Found" in line and "files for asset" in line:
                    try:
                        parts = line.split()
                        for i, part in enumerate(parts):
                            if part == "files" and i > 0:
                                files_found = int(parts[i-1])
                                break
                    except:
                        pass
            
            run_result = {
                'run': run + 1,
                'execution_time': execution_time,
                'success': result.returncode == 0,
                'exit_code': result.returncode,
                'parsed_rows': parsed_rows,
                'files_found': files_found,
                'timestamp': datetime.now().isoformat(),
                'stdout_snippet': '\\n'.join(stdout_lines[-10:])  # Last 10 lines
            }
            
            results.append(run_result)
            
            status = "✓ SUCCESS" if result.returncode == 0 else f"✗ FAILED (code: {result.returncode})"
            print(f"  Status: {status}")
            print(f"  Time: {execution_time:.2f} seconds")
            print(f"  Rows processed: {parsed_rows:,}")
            print(f"  Files found: {files_found}")
            
            if not result.success:
                stderr_lines = result.stderr.split('\\n') if result.stderr else []
                if stderr_lines:
                    print(f"  stderr (last 3 lines):")
                    for line in stderr_lines[-3:]:
                        if line.strip():
                            print(f"    {line}")
            
            # Clean up output files between runs
            cleanup_output_files()
            
        except subprocess.TimeoutExpired:
            print(f"  ✗ TIMEOUT (>180 seconds)")
            results.append({
                'run': run + 1,
                'execution_time': 180,
                'success': False,
                'exit_code': -1,
                'parsed_rows': 0,
                'files_found': 0,
                'timeout': True,
                'timestamp': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"  ✗ ERROR: {e}")
            results.append({
                'run': run + 1,
                'execution_time': 0,
                'success': False,
                'exit_code': -2,
                'error': str(e),
                'parsed_rows': 0,
                'files_found': 0,
                'timestamp': datetime.now().isoformat()
            })
    
    return {
        'script_name': script_name,
        'script_path': script_path,
        'num_runs': num_runs,
        'execution_times': execution_times,
        'results': results,
        'statistics': calculate_statistics(execution_times, results)
    }

def cleanup_output_files():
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
        except Exception as e:
            pass  # Silent cleanup

def calculate_statistics(execution_times, results):
    """Calculate statistics from execution times."""
    if not execution_times:
        return {}
    
    successful_runs = [r for r in results if r['success']]
    
    stats = {
        'total_runs': len(results),
        'successful_runs': len(successful_runs),
        'failed_runs': len(results) - len(successful_runs),
        'min_time': min(execution_times) if execution_times else 0,
        'max_time': max(execution_times) if execution_times else 0,
        'avg_time': sum(execution_times) / len(execution_times) if execution_times else 0,
        'total_time': sum(execution_times)
    }
    
    if len(execution_times) > 1:
        variance = sum((t - stats['avg_time']) ** 2 for t in execution_times) / (len(execution_times) - 1)
        stats['std_dev'] = variance ** 0.5
    else:
        stats['std_dev'] = 0
    
    return stats

def generate_report(results_dict):
    """Generate a comprehensive analysis report."""
    report_lines = []
    report_lines.append("HYPERLIQUID SNAPSHOT PARSER RUNTIME ANALYSIS REPORT")
    report_lines.append("=" * 70)
    report_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append("")
    
    # Summary for each script
    for script_name, result_data in results_dict.items():
        stats = result_data['statistics']
        report_lines.append(f"SUMMARY FOR {script_name.upper()}")
        report_lines.append("-" * 40)
        report_lines.append(f"Total runs: {stats['total_runs']}")
        report_lines.append(f"Successful runs: {stats['successful_runs']}")
        report_lines.append(f"Failed runs: {stats['failed_runs']}")
        
        if stats['successful_runs'] > 0:
            report_lines.append(f"Average execution time: {stats['avg_time']:.2f} seconds")
            report_lines.append(f"Minimum execution time: {stats['min_time']:.2f} seconds")
            report_lines.append(f"Maximum execution time: {stats['max_time']:.2f} seconds")
            
            if stats['std_dev'] > 0:
                report_lines.append(f"Standard deviation: {stats['std_dev']:.2f} seconds")
            
            report_lines.append(f"Total time for all runs: {stats['total_time']:.2f} seconds")
        else:
            report_lines.append("No successful runs completed.")
        
        report_lines.append("")
    
    # Performance comparison
    report_lines.append("PERFORMANCE COMPARISON")
    report_lines.append("-" * 40)
    
    seq_stats = results_dict.get('sequential', {}).get('statistics', {})
    par_stats = results_dict.get('parallel', {}).get('statistics', {})
    
    if seq_stats.get('successful_runs', 0) > 0 and par_stats.get('successful_runs', 0) > 0:
        seq_avg = seq_stats['avg_time']
        par_avg = par_stats['avg_time']
        
        speedup = seq_avg / par_avg if par_avg > 0 else 0
        time_saved = seq_avg - par_avg
        percent_improvement = (time_saved / seq_avg) * 100 if seq_avg > 0 else 0
        
        report_lines.append(f"Sequential version average: {seq_avg:.2f} seconds")
        report_lines.append(f"Parallel version average: {par_avg:.2f} seconds")
        report_lines.append(f"Speedup factor: {speedup:.2f}x")
        report_lines.append(f"Time saved: {time_saved:.2f} seconds")
        report_lines.append(f"Percentage improvement: {percent_improvement:.1f}%")
        report_lines.append("")
        
        if speedup > 1.1:  # More than 10% improvement
            report_lines.append("✓ RECOMMENDATION: Use the parallel version for better performance")
        elif speedup < 0.9:  # More than 10% slower
            report_lines.append("⚠ RECOMMENDATION: The parallel version has overhead - consider sequential")
        else:
            report_lines.append("≈ RECOMMENDATION: Performance is similar - choose based on other factors")
    
    report_lines.append("")
    
    # Detailed run information
    report_lines.append("DETAILED RUN INFORMATION")
    report_lines.append("-" * 40)
    
    for script_name, result_data in results_dict.items():
        report_lines.append(f"\n{script_name.upper()}:")
        
        for run_result in result_data['results']:
            status = "✓ SUCCESS" if run_result['success'] else "✗ FAILED"
            report_lines.append(f"  Run {run_result['run']}: {status}")
            report_lines.append(f"    Execution time: {run_result['execution_time']:.2f} seconds")
            report_lines.append(f"    Rows processed: {run_result['parsed_rows']:,}")
            report_lines.append(f"    Files found: {run_result['files_found']}")
            report_lines.append(f"    Exit code: {run_result['exit_code']}")
            
            if not run_result['success'] and 'error' in run_result:
                report_lines.append(f"    Error: {run_result['error']}")
    
    # Write report to file
    report_content = '\\n'.join(report_lines)
    
    with open('simple_runtime_analysis_report.txt', 'w') as f:
        f.write(report_content)
    
    # Also save detailed results to JSON
    with open('simple_runtime_analysis_data.json', 'w') as f:
        json.dump(results_dict, f, indent=2)
    
    return report_content

def main():
    """Main function to run the simple runtime analysis."""
    print("Simple Runtime Analysis for Hyperliquid Snapshot Parsers")
    print("=" * 60)
    
    # Check if scripts exist
    scripts = [
        ('parse-snapshots.py', 'sequential'),
        ('parse-snapshots-v2.py', 'parallel')
    ]
    
    for script_path, script_name in scripts:
        if not os.path.exists(script_path):
            print(f"Error: Script {script_path} not found!")
            return 1
    
    # Run analysis
    results = {}
    
    for script_path, script_name in scripts:
        result_data = run_script_timing(script_path, script_name, num_runs=3)
        results[script_name] = result_data
        
        # Small delay between different scripts
        if script_name != 'parallel':
            print("\\nWaiting 5 seconds before next script...")
            time.sleep(5)
    
    # Generate and display report
    print("\\n" + "="*70)
    print("GENERATING ANALYSIS REPORT")
    print("="*70)
    
    report = generate_report(results)
    print(report)
    
    print("\\n\\nAnalysis complete!")
    print("Generated files:")
    print("- simple_runtime_analysis_report.txt")
    print("- simple_runtime_analysis_data.json")
    
    return 0

if __name__ == "__main__":
    exit(main())