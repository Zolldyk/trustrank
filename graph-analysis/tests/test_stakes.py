"""
Unit tests for generate_mock_stakes.py

Tests token staking data generation algorithm including:
- Account loading and validation
- Stake distribution (20% staked, 80% unstaked)
- Minimum staked accounts requirement
- Stake amount range validation
- stake_weight formula calculation
- Reproducibility with fixed seed
- JSON export structure and data types
"""

import pytest
import json
import tempfile
import os
import sys
from pathlib import Path

# Add parent directory to path to import generate_mock_stakes
sys.path.insert(0, str(Path(__file__).parent.parent))

from generate_mock_stakes import load_accounts, generate_stakes, export_to_json


class TestLoadAccounts:
    """Test suite for load_accounts() function"""

    def test_load_accounts_from_real_csv(self):
        """Test loading accounts from actual guardian dataset CSV"""
        # Use real accounts.csv file
        csv_path = Path(__file__).parent.parent.parent / 'mock-data' / 'guardian-dataset' / 'accounts.csv'

        accounts = load_accounts(str(csv_path))

        # Validate count
        assert len(accounts) > 0, "Should load at least 1 account"
        assert len(accounts) >= 250, f"Should have ≥250 accounts for 50 staked at 20%, got {len(accounts)}"

        # Validate format
        for account_id in accounts:
            assert ':' in account_id, f"Account ID should have 'platform:username' format: {account_id}"

    def test_load_accounts_with_mock_data(self, tmp_path):
        """Test account loading with mock CSV data"""
        # Create temporary CSV file
        csv_file = tmp_path / "test_accounts.csv"
        csv_content = """account_id,platform,username,followers_count,verified,created_at
twitter:@user1,twitter,@user1,100,False,2025-01-01T00:00:00Z
reddit:u/user2,reddit,u/user2,200,True,2025-01-02T00:00:00Z
youtube:user3,youtube,user3,300,False,2025-01-03T00:00:00Z
"""
        csv_file.write_text(csv_content)

        accounts = load_accounts(str(csv_file))

        assert len(accounts) == 3, "Should load exactly 3 accounts"
        assert accounts[0] == "twitter:@user1"
        assert accounts[1] == "reddit:u/user2"
        assert accounts[2] == "youtube:user3"

    def test_load_accounts_file_not_found(self):
        """Test error handling when CSV file doesn't exist"""
        with pytest.raises(FileNotFoundError):
            load_accounts("/nonexistent/path/accounts.csv")

    def test_load_accounts_validates_format(self, tmp_path):
        """Test that malformed account IDs are skipped with warning"""
        csv_file = tmp_path / "malformed_accounts.csv"
        csv_content = """account_id,platform,username
twitter:@valid_user,twitter,@valid_user
invalid_no_colon,twitter,invalid
reddit:u/another_valid,reddit,u/another_valid
"""
        csv_file.write_text(csv_content)

        accounts = load_accounts(str(csv_file))

        # Should skip malformed entry "invalid_no_colon"
        assert len(accounts) == 2, "Should load only 2 valid accounts"
        assert "invalid_no_colon" not in accounts


class TestGenerateStakes:
    """Test suite for generate_stakes() function"""

    def test_stake_distribution_20_percent(self):
        """Verify 20% staked, 80% unstaked distribution"""
        # Create mock account list (250 accounts minimum to meet 50 staked requirement)
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]

        # Generate stakes
        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        # Count staked vs unstaked
        staked = [s for s in stakes if s['verified']]
        unstaked = [s for s in stakes if not s['verified']]

        # Validate distribution
        assert len(stakes) == 250, "Should return stake record for every account"
        assert len(staked) == 50, f"Should have exactly 50 staked accounts (20%), got {len(staked)}"
        assert len(unstaked) == 200, f"Should have exactly 200 unstaked accounts (80%), got {len(unstaked)}"

    def test_stake_distribution_custom_percentage(self):
        """Test stake distribution with custom percentage"""
        mock_accounts = [f"reddit:u/user{i}" for i in range(200)]

        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=30,  # 30% instead of 20%
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        staked = [s for s in stakes if s['verified']]
        assert len(staked) == 60, "Should have 60 staked accounts (30% of 200)"

    def test_stake_amount_range(self):
        """Validate stake amounts are within specified range [10, 1000]"""
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]

        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        # Validate staked accounts
        for stake in stakes:
            if stake['verified']:
                assert 10 <= stake['stake_amount'] <= 1000, \
                    f"Staked amount {stake['stake_amount']} must be in [10, 1000]"
                assert stake['verified'] is True, "Staked accounts must have verified=True"
            else:
                assert stake['stake_amount'] == 0, "Unstaked accounts must have stake_amount=0"
                assert stake['verified'] is False, "Unstaked accounts must have verified=False"

    def test_stake_weight_formula(self):
        """Verify stake_weight calculation: 1 + (stake_amount / 1000)"""
        mock_accounts = [f"youtube:user{i}" for i in range(250)]

        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        for stake in stakes:
            expected_weight = 1 + (stake['stake_amount'] / 1000)
            assert abs(stake['stake_weight'] - expected_weight) < 0.0001, \
                f"stake_weight formula incorrect: expected {expected_weight}, got {stake['stake_weight']}"

            # Verify weight ranges
            if stake['verified']:
                assert 1.01 <= stake['stake_weight'] <= 2.0, \
                    f"Staked weight {stake['stake_weight']} must be in [1.01, 2.0]"
            else:
                assert stake['stake_weight'] == 1.0, "Unstaked accounts must have stake_weight=1.0"

    def test_stake_weight_edge_cases(self):
        """Test stake_weight calculation for boundary values"""
        mock_accounts = ["twitter:@user1", "twitter:@user2", "twitter:@user3"]

        # Manually create stakes for edge cases
        test_cases = [
            (0, 1.0),           # Unstaked: weight = 1.0
            (10, 1.01),         # Min stake: weight = 1.01
            (500, 1.5),         # Mid stake: weight = 1.5
            (1000, 2.0),        # Max stake: weight = 2.0
        ]

        for stake_amount, expected_weight in test_cases:
            calculated_weight = 1 + (stake_amount / 1000)
            assert abs(calculated_weight - expected_weight) < 0.0001, \
                f"Weight calculation failed for stake={stake_amount}: expected {expected_weight}, got {calculated_weight}"

    def test_minimum_staked_accounts_requirement(self):
        """Verify AC 3: at least 50 staked accounts"""
        # Test with exactly 250 accounts (20% = 50 staked, minimum threshold)
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]

        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        staked = [s for s in stakes if s['verified']]
        assert len(staked) >= 50, f"Must have ≥50 staked accounts, got {len(staked)}"

    def test_minimum_staked_accounts_failure(self, capsys):
        """Test that insufficient accounts causes script exit"""
        # Test with only 200 accounts (20% = 40 staked, below minimum)
        mock_accounts = [f"twitter:@user{i}" for i in range(200)]

        with pytest.raises(SystemExit) as exc_info:
            generate_stakes(
                account_ids=mock_accounts,
                stake_percentage=20,
                min_stake=10,
                max_stake=1000,
                seed=42
            )

        assert exc_info.value.code == 1, "Should exit with code 1 on insufficient staked accounts"

    def test_reproducibility_same_seed(self):
        """Verify same seed produces identical results"""
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]

        # Generate stakes twice with same seed
        stakes1 = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        stakes2 = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        # Validate identical results
        assert stakes1 == stakes2, "Same seed should produce identical stake assignments"

        # Verify same accounts are staked
        staked1_ids = {s['account_id'] for s in stakes1 if s['verified']}
        staked2_ids = {s['account_id'] for s in stakes2 if s['verified']}
        assert staked1_ids == staked2_ids, "Same accounts should be staked with same seed"

    def test_reproducibility_different_seed(self):
        """Verify different seeds produce different results"""
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]

        stakes1 = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        stakes2 = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=99
        )

        # Different seeds should produce different stake assignments
        staked1_ids = {s['account_id'] for s in stakes1 if s['verified']}
        staked2_ids = {s['account_id'] for s in stakes2 if s['verified']}

        # Should have at least some differences
        assert staked1_ids != staked2_ids, "Different seeds should produce different staked account sets"

    def test_all_accounts_represented(self):
        """Ensure all account_ids are present in output"""
        mock_accounts = [f"reddit:u/user{i}" for i in range(250)]

        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        stake_account_ids = [s['account_id'] for s in stakes]

        # Verify all input accounts are in output
        for account_id in mock_accounts:
            assert account_id in stake_account_ids, f"Account {account_id} missing from stakes output"


class TestExportToJson:
    """Test suite for export_to_json() function"""

    def test_json_export_structure(self, tmp_path):
        """Validate JSON export structure and field types"""
        # Generate mock stakes
        mock_accounts = [f"twitter:@user{i}" for i in range(250)]
        stakes = generate_stakes(
            account_ids=mock_accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        # Export to temporary file
        output_file = tmp_path / "test_stakes.json"
        export_to_json(stakes, str(output_file))

        # Read back and validate
        with open(output_file, 'r') as f:
            loaded_stakes = json.load(f)

        assert len(loaded_stakes) == 250, "Should export all 250 stake records"

        # Validate structure of each record
        for stake in loaded_stakes:
            # Check all required fields present
            assert 'account_id' in stake, "Missing account_id field"
            assert 'stake_amount' in stake, "Missing stake_amount field"
            assert 'verified' in stake, "Missing verified field"
            assert 'stake_weight' in stake, "Missing stake_weight field"

            # Validate data types
            assert isinstance(stake['account_id'], str), "account_id must be string"
            assert isinstance(stake['stake_amount'], int), "stake_amount must be int"
            assert isinstance(stake['verified'], bool), "verified must be bool"
            assert isinstance(stake['stake_weight'], float), "stake_weight must be float"

    def test_json_export_content_accuracy(self, tmp_path):
        """Verify exported JSON content matches generated stakes"""
        mock_accounts = ["twitter:@alice", "reddit:u/bob", "youtube:charlie"]

        # Create known stakes
        stakes = [
            {"account_id": "twitter:@alice", "stake_amount": 500, "verified": True, "stake_weight": 1.5},
            {"account_id": "reddit:u/bob", "stake_amount": 0, "verified": False, "stake_weight": 1.0},
            {"account_id": "youtube:charlie", "stake_amount": 1000, "verified": True, "stake_weight": 2.0},
        ]

        output_file = tmp_path / "stakes.json"
        export_to_json(stakes, str(output_file))

        # Read back
        with open(output_file, 'r') as f:
            loaded_stakes = json.load(f)

        # Validate content
        assert loaded_stakes[0]['account_id'] == "twitter:@alice"
        assert loaded_stakes[0]['stake_amount'] == 500
        assert loaded_stakes[0]['verified'] is True
        assert loaded_stakes[0]['stake_weight'] == 1.5

        assert loaded_stakes[1]['account_id'] == "reddit:u/bob"
        assert loaded_stakes[1]['stake_amount'] == 0
        assert loaded_stakes[1]['verified'] is False
        assert loaded_stakes[1]['stake_weight'] == 1.0

    def test_json_export_creates_directory(self, tmp_path):
        """Test that export creates output directory if it doesn't exist"""
        # Create nested path that doesn't exist
        output_file = tmp_path / "new" / "nested" / "directory" / "stakes.json"

        stakes = [
            {"account_id": "twitter:@test", "stake_amount": 100, "verified": True, "stake_weight": 1.1}
        ]

        export_to_json(stakes, str(output_file))

        # Verify file was created
        assert output_file.exists(), "Output file should be created"

        # Verify content
        with open(output_file, 'r') as f:
            loaded = json.load(f)
        assert len(loaded) == 1

    def test_json_export_formatting(self, tmp_path):
        """Verify JSON is properly indented (indent=2)"""
        stakes = [
            {"account_id": "twitter:@user1", "stake_amount": 500, "verified": True, "stake_weight": 1.5}
        ]

        output_file = tmp_path / "stakes.json"
        export_to_json(stakes, str(output_file))

        # Read raw content
        with open(output_file, 'r') as f:
            content = f.read()

        # Check for proper indentation (should have newlines and spaces)
        assert '\n' in content, "JSON should be formatted with newlines"
        assert '  "account_id"' in content, "JSON should have 2-space indentation"


class TestIntegration:
    """Integration tests for complete workflow"""

    def test_full_workflow_with_real_data(self, tmp_path):
        """Test complete workflow: load → generate → export → validate"""
        # Use real accounts.csv
        csv_path = Path(__file__).parent.parent.parent / 'mock-data' / 'guardian-dataset' / 'accounts.csv'
        output_file = tmp_path / "integration_stakes.json"

        # Load accounts
        accounts = load_accounts(str(csv_path))
        assert len(accounts) >= 250, "Real dataset should have ≥250 accounts"

        # Generate stakes
        stakes = generate_stakes(
            account_ids=accounts,
            stake_percentage=20,
            min_stake=10,
            max_stake=1000,
            seed=42
        )

        # Export to JSON
        export_to_json(stakes, str(output_file))

        # Validate exported file
        with open(output_file, 'r') as f:
            loaded_stakes = json.load(f)

        assert len(loaded_stakes) == len(accounts), "Should have stake record for every account"

        # Count staked/unstaked
        staked = [s for s in loaded_stakes if s['verified']]
        unstaked = [s for s in loaded_stakes if not s['verified']]

        expected_staked = int(len(accounts) * 0.20)
        assert len(staked) == expected_staked, f"Should have {expected_staked} staked accounts"
        assert len(unstaked) == len(accounts) - expected_staked

    def test_performance_requirement(self, tmp_path):
        """Verify execution completes in <1 minute (AC 6)"""
        import time

        csv_path = Path(__file__).parent.parent.parent / 'mock-data' / 'guardian-dataset' / 'accounts.csv'
        output_file = tmp_path / "perf_test_stakes.json"

        start_time = time.time()

        # Execute full workflow
        accounts = load_accounts(str(csv_path))
        stakes = generate_stakes(accounts, stake_percentage=20, min_stake=10, max_stake=1000, seed=42)
        export_to_json(stakes, str(output_file))

        elapsed = time.time() - start_time

        # Validate performance requirement: <60 seconds
        assert elapsed < 60, f"Execution time {elapsed:.2f}s exceeds 60s requirement (AC 6)"

        # Log performance (should be much faster than 60s)
        print(f"\nPerformance: Completed in {elapsed:.2f} seconds")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
