#!/usr/bin/env python3
"""
Guardian Dataset Exploration Script

Loads and analyzes the Guardian social graph dataset, providing:
- Summary statistics (total accounts, relationships, platforms)
- Schema inspection (column names, data types, required fields)
- Sample records display
- Dataset validation against requirements
"""

import sys
import csv
import json
import logging
from pathlib import Path
from collections import defaultdict, Counter

# Configure logging with ISO 8601 timestamps
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)


def load_csv_dataset(filepath):
    """
    Load CSV dataset into list of dictionaries.

    Args:
        filepath: Path to CSV file

    Returns:
        List of dictionaries, each representing a row

    Raises:
        FileNotFoundError: If file doesn't exist
        csv.Error: If file is malformed
    """
    data = []
    with open(filepath, 'r', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            data.append(row)
    return data


def load_json_dataset(filepath):
    """
    Load JSON dataset into list of dictionaries.

    Args:
        filepath: Path to JSON file

    Returns:
        List of dictionaries

    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file is malformed
    """
    with open(filepath, 'r', encoding='utf-8') as jsonfile:
        data = json.load(jsonfile)
        # Handle both array and object formats
        if isinstance(data, dict):
            return [data]
        return data


def detect_and_load_dataset(base_path, filename_prefix):
    """
    Auto-detect dataset format and load appropriately.

    Tries common extensions: .csv, .json, .jsonld

    Args:
        base_path: Directory containing dataset
        filename_prefix: Filename without extension (e.g., 'accounts')

    Returns:
        Tuple of (data, format_type)

    Raises:
        FileNotFoundError: If no matching file found
    """
    extensions = ['.csv', '.json', '.jsonld']

    for ext in extensions:
        filepath = base_path / f"{filename_prefix}{ext}"
        if filepath.exists():
            logging.info(f"Loading dataset from {filepath}")
            try:
                if ext == '.csv':
                    return load_csv_dataset(filepath), 'CSV'
                else:
                    return load_json_dataset(filepath), 'JSON'
            except Exception as e:
                logging.error(f"Failed to load {filepath}: {e}")
                raise

    raise FileNotFoundError(
        f"No dataset file found with prefix '{filename_prefix}' in {base_path}"
    )


def analyze_schema(data, dataset_name):
    """
    Analyze dataset schema: fields, types, required/optional.

    Args:
        data: List of dictionaries
        dataset_name: Name for display purposes

    Returns:
        Dictionary with schema information
    """
    if not data:
        return {'fields': {}, 'sample_count': 0}

    schema = {
        'fields': {},
        'sample_count': len(data)
    }

    # Analyze each field
    first_row = data[0]
    for field_name in first_row.keys():
        field_values = [row.get(field_name) for row in data]

        # Count non-empty values
        non_empty = [v for v in field_values if v and str(v).strip()]
        empty_count = len(field_values) - len(non_empty)

        # Infer type from non-empty values
        types = set()
        for value in non_empty[:100]:  # Sample first 100 to infer type
            if str(value).lower() in ['true', 'false']:
                types.add('boolean')
            elif str(value).replace('.', '').replace('-', '').isdigit():
                types.add('number')
            else:
                types.add('string')

        # Determine if required (all values present)
        is_required = empty_count == 0

        schema['fields'][field_name] = {
            'type': list(types)[0] if types else 'unknown',
            'required': is_required,
            'missing_count': empty_count,
            'sample_values': non_empty[:3] if non_empty else []
        }

    return schema


def calculate_summary_statistics(accounts, relationships):
    """
    Calculate summary statistics for the dataset.

    Args:
        accounts: List of account dictionaries
        relationships: List of relationship dictionaries

    Returns:
        Dictionary with summary statistics
    """
    stats = {
        'total_accounts': len(accounts),
        'total_relationships': len(relationships),
        'platforms': set(),
        'platform_counts': Counter(),
        'verified_count': 0,
        'avg_relationships_per_account': 0
    }

    # Analyze accounts
    for account in accounts:
        platform = account.get('platform', '').lower()
        if platform:
            stats['platforms'].add(platform)
            stats['platform_counts'][platform] += 1

        verified = account.get('verified', 'False')
        if str(verified).lower() == 'true':
            stats['verified_count'] += 1

    # Calculate average relationships
    if stats['total_accounts'] > 0:
        stats['avg_relationships_per_account'] = (
            stats['total_relationships'] / stats['total_accounts']
        )

    return stats


def validate_requirements(stats):
    """
    Validate dataset against FR1 and FR10 requirements.

    Args:
        stats: Summary statistics dictionary

    Returns:
        Dictionary with validation results
    """
    validation = {
        'min_accounts': {
            'required': 1000,
            'actual': stats['total_accounts'],
            'passed': stats['total_accounts'] >= 1000
        },
        'min_platforms': {
            'required': 2,
            'actual': len(stats['platforms']),
            'passed': len(stats['platforms']) >= 2
        },
        'ideal_platforms': {
            'required': 4,
            'actual': len(stats['platforms']),
            'passed': len(stats['platforms']) >= 4
        }
    }

    validation['all_passed'] = (
        validation['min_accounts']['passed'] and
        validation['min_platforms']['passed']
    )

    return validation


def print_summary(stats, accounts_schema, relationships_schema):
    """Print formatted summary of dataset."""
    print("\n" + "=" * 60)
    print("GUARDIAN DATASET SUMMARY")
    print("=" * 60)

    print(f"\nTotal Accounts: {stats['total_accounts']:,}")
    print(f"Total Relationships: {stats['total_relationships']:,}")
    print(f"Platforms Represented: {len(stats['platforms'])} ({', '.join(sorted(stats['platforms']))})")

    print("\nPlatform Distribution:")
    for platform, count in sorted(stats['platform_counts'].items()):
        percentage = (count / stats['total_accounts']) * 100
        print(f"  - {platform}: {count:,} accounts ({percentage:.1f}%)")

    print(f"\nAverage Relationships per Account: {stats['avg_relationships_per_account']:.2f}")
    print(f"Verified Accounts: {stats['verified_count']:,}")

    # Schema information
    print("\n" + "=" * 60)
    print("ACCOUNT SCHEMA")
    print("=" * 60)
    for field_name, field_info in accounts_schema['fields'].items():
        required_str = "required" if field_info['required'] else "optional"
        missing_str = f" ({field_info['missing_count']} missing)" if field_info['missing_count'] > 0 else ""
        print(f"  - {field_name} ({field_info['type']}, {required_str}){missing_str}")

    print("\n" + "=" * 60)
    print("RELATIONSHIP SCHEMA")
    print("=" * 60)
    for field_name, field_info in relationships_schema['fields'].items():
        required_str = "required" if field_info['required'] else "optional"
        missing_str = f" ({field_info['missing_count']} missing)" if field_info['missing_count'] > 0 else ""
        print(f"  - {field_name} ({field_info['type']}, {required_str}){missing_str}")


def print_sample_records(accounts, relationships, num_samples=10):
    """Print sample records from datasets."""
    print("\n" + "=" * 60)
    print(f"FIRST {num_samples} SAMPLE ACCOUNTS")
    print("=" * 60)

    for i, account in enumerate(accounts[:num_samples], 1):
        account_id = account.get('account_id', 'N/A')
        platform = account.get('platform', 'N/A')
        username = account.get('username', 'N/A')
        followers = account.get('followers_count', 'N/A')
        verified = account.get('verified', 'False')

        verified_icon = "✓" if str(verified).lower() == 'true' else ""
        print(f"{i:2d}. {account_id:35s} | {platform:10s} | followers: {str(followers):>10s} {verified_icon}")

    print("\n" + "=" * 60)
    print(f"FIRST {num_samples} SAMPLE RELATIONSHIPS")
    print("=" * 60)

    for i, rel in enumerate(relationships[:num_samples], 1):
        from_id = rel.get('from_account_id', 'N/A')
        to_id = rel.get('to_account_id', 'N/A')
        rel_type = rel.get('relationship_type', 'N/A')
        print(f"{i:2d}. {from_id:30s} --[{rel_type:10s}]--> {to_id:30s}")


def print_validation_results(validation):
    """Print validation results against requirements."""
    print("\n" + "=" * 60)
    print("VALIDATION RESULTS")
    print("=" * 60)

    # FR1: Minimum 1,000 accounts
    min_accounts = validation['min_accounts']
    status = "✅ PASS" if min_accounts['passed'] else "❌ FAIL"
    print(f"\nFR1 - Minimum {min_accounts['required']:,} accounts: {status}")
    print(f"  Actual: {min_accounts['actual']:,} accounts")

    # FR10: Minimum 2 platforms
    min_platforms = validation['min_platforms']
    status = "✅ PASS" if min_platforms['passed'] else "❌ FAIL"
    print(f"\nFR10 - Minimum {min_platforms['required']} platforms: {status}")
    print(f"  Actual: {min_platforms['actual']} platforms")

    # Ideal: 4 platforms
    ideal_platforms = validation['ideal_platforms']
    if ideal_platforms['passed']:
        print(f"\n✅ IDEAL - All 4 platforms present")
    else:
        print(f"\n⚠️  WARNING - Only {ideal_platforms['actual']} platforms (ideal: {ideal_platforms['required']})")

    # Overall result
    print("\n" + "=" * 60)
    if validation['all_passed']:
        print("✅ ALL VALIDATIONS PASSED - Dataset meets requirements")
    else:
        print("❌ VALIDATION FAILED - Dataset does not meet requirements")
    print("=" * 60 + "\n")


def main():
    """Main execution function."""
    try:
        # Determine dataset path
        script_dir = Path(__file__).parent
        project_root = script_dir.parent
        dataset_path = project_root / 'mock-data' / 'guardian-dataset'

        if not dataset_path.exists():
            logging.error(f"Dataset directory not found: {dataset_path}")
            logging.error("Please ensure Guardian dataset is in /mock-data/guardian-dataset/")
            sys.exit(1)

        # Load accounts dataset
        logging.info("Loading accounts dataset...")
        accounts, accounts_format = detect_and_load_dataset(dataset_path, 'accounts')
        logging.info(f"Loaded {len(accounts):,} accounts ({accounts_format} format)")

        # Load relationships dataset
        logging.info("Loading relationships dataset...")
        relationships, relationships_format = detect_and_load_dataset(dataset_path, 'relationships')
        logging.info(f"Loaded {len(relationships):,} relationships ({relationships_format} format)")

        # Analyze schemas
        logging.info("Analyzing dataset schemas...")
        accounts_schema = analyze_schema(accounts, 'accounts')
        relationships_schema = analyze_schema(relationships, 'relationships')

        # Calculate summary statistics
        logging.info("Calculating summary statistics...")
        stats = calculate_summary_statistics(accounts, relationships)

        # Validate requirements
        logging.info("Validating dataset requirements...")
        validation = validate_requirements(stats)

        # Print results
        print_summary(stats, accounts_schema, relationships_schema)
        print_sample_records(accounts, relationships)
        print_validation_results(validation)

        # Exit with appropriate code
        if not validation['all_passed']:
            logging.error("Dataset validation failed")
            sys.exit(1)

        logging.info("Dataset exploration complete")
        sys.exit(0)

    except FileNotFoundError as e:
        logging.error(f"Dataset file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
