import unittest
import sys
import json
import copy
import hashlib
import math
import random
import struct
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory, NamedTemporaryFile

# Ensure repository root is on sys.path
repo_root = Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from scripts import build_unified_dataset as bud
from drhouse.data import unified


class TestUnifiedBuilderUnit(unittest.TestCase):
    def _write_npy(self, path: Path, shape, dtype_descr, fortran, data):
        """Write a minimal .npy file supporting the subset used by load_npy_2d."""
        # Header dict
        header_dict = {
            "descr": dtype_descr,
            "fortran_order": fortran,
            "shape": shape,
        }
        import ast

        header_str = str(header_dict)
        header_bytes = header_str.encode("latin1")
        header_len = len(header_bytes)
        # Use version 1.0 (major=1, minor=0) -> header_len stored as uint16
        with path.open("wb") as f:
            f.write(b"\x93NUMPY")  # magic
            f.write(bytes([1, 0]))  # version
            f.write(struct.pack("<H", header_len))
            f.write(header_bytes)
            fmt_char = {
                ("i", 1): "b",
                ("i", 2): "h",
                ("i", 4): "i",
                ("i", 8): "q",
                ("u", 1): "B",
                ("u", 2): "H",
                ("u", 4): "I",
                ("u", 8): "Q",
                ("f", 4): "f",
                ("f", 8): "d",
                ("b", 1): "?",
            }[(dtype_descr[1], int(dtype_descr[2:]))]
            endian = "" if dtype_descr[0] == "|" else dtype_descr[0]
            fmt = f"{endian}{len(data)}{fmt_char}"
            f.write(struct.pack(fmt, *data))

    def test_load_npy_2d_various(self):
        with TemporaryDirectory() as td:
            td_path = Path(td)

            # C-order int64
            path_c_i8 = td_path / "c_i8.npy"
            shape = (2, 3)
            data = [1, 2, 3, 4, 5, 6]
            self._write_npy(path_c_i8, shape, "<i8", False, data)
            arr = bud.load_npy_2d(path_c_i8)
            self.assertEqual(arr, [[1, 2, 3], [4, 5, 6]])

            # Fortran-order int32
            path_f_i4 = td_path / "f_i4.npy"
            shape = (2, 2)
            data = [7, 8, 9, 10]  # column-major
            self._write_npy(path_f_i4, shape, "<i4", True, data)
            arr = bud.load_npy_2d(path_f_i4)
            # Fortran order should produce [[7,9],[8,10]]
            self.assertEqual(arr, [[7, 9], [8, 10]])

            # Float64 C-order
            path_f8 = td_path / "c_f8.npy"
            shape = (1, 3)
            data = [1.5, -2.25, 3.75]
            self._write_npy(path_f8, shape, "<f8", False, data)
            arr = bud.load_npy_2d(path_f8)
            self.assertEqual(arr, [[1, -2, 3]])

            # Invalid magic
            bad_path = td_path / "bad.npy"
            bad_path.write_bytes(b"BADMAGIC")
            with self.assertRaises(ValueError):
                bud.load_npy_2d(bad_path)

    def test_truncate_behavior(self):
        # Short text unchanged
        short = "Hello world."
        self.assertEqual(bud._truncate(short, limit=50), short)

        # Sentence boundary cut
        long_sent = "First sentence. Second sentence is longer and should be cut. Third."
        truncated = bud._truncate(long_sent, limit=30)
        self.assertTrue(truncated.endswith("."))  # ends at sentence boundary
        self.assertIn("First sentence.", truncated)

        # Word boundary fallback
        long_word = "Word " * 100  # long string without punctuation
        truncated = bud._truncate(long_word, limit=45)
        self.assertFalse(truncated[-1].isalnum())  # ends with ellipsis
        self.assertTrue(truncated.endswith("..."))
        # Ensure no mid-word cut
        self.assertNotIn("  ", truncated)  # no double spaces implying split

    def test_validate_records_catches_errors(self):
        # Base valid record (minimal fields)
        base = {
            "incident_id": "id-0001",
            "source_dataset": "test",
            "domain": "optical",
            "subdomain": "sub",
            "network_or_segment": "net",
            "timestamp_start": 100,
            "timestamp_end": 200,
            "duration_sec": 100,
            "time_unit": "epoch_s",
            "symptom_summary": "summary",
            "affected_entities": ["e1"],
            "kpi_summary": {"row_count": 1},
            "evidence": {"sample_points": [{"Timestamp": 100}]},
            "ground_truth": {
                "is_fault": True,
                "fault_category": "cat",
                "root_cause": "rc",
                "obvious_explanation": "obv",
                "is_hidden_cause": False,
                "severity": "critical",
                "details": {},
            },
            "provenance": {"source_file": "a/b", "license": "MIT"},
            "split": "train",
        }

        records = []

        # Missing top-level key
        rec_missing = copy.deepcopy(base)
        del rec_missing["domain"]
        records.append(rec_missing)

        # Duplicate incident_id
        rec_dup1 = copy.deepcopy(base)
        rec_dup2 = copy.deepcopy(base)
        records.extend([rec_dup1, rec_dup2])

        # Non-finite float
        rec_nan = copy.deepcopy(base)
        rec_nan["timestamp_start"] = float("nan")
        records.append(rec_nan)

        # End before start
        rec_bad_time = copy.deepcopy(base)
        rec_bad_time["timestamp_end"] = 50
        records.append(rec_bad_time)

        # KPI leakage
        rec_leak = copy.deepcopy(base)
        rec_leak["kpi_summary"]["root_cause"] = "leak"
        records.append(rec_leak)

        # Evidence leakage key
        rec_ev_leak = copy.deepcopy(base)
        rec_ev_leak["evidence"]["root_features"] = {}
        records.append(rec_ev_leak)

        # Unsorted sample_points
        rec_unsorted = copy.deepcopy(base)
        rec_unsorted["evidence"]["sample_points"] = [
            {"Timestamp": 200},
            {"Timestamp": 100},
        ]
        records.append(rec_unsorted)

        # Invalid split
        rec_bad_split = copy.deepcopy(base)
        rec_bad_split["split"] = "unknown"
        records.append(rec_bad_split)

        errors = bud.validate_records(records)
        # Check that each expected error substring appears
        substrings = [
            "missing keys",          # missing domain
            "Duplicate incident_id", # duplicate
            "non-finite timestamp_start",
            "has end before start",
            "leaks ground truth in kpi_summary.root_cause",
            "leaks ground truth in evidence",
            "unsorted evidence.sample_points",
            "invalid split",
        ]
        for sub in substrings:
            self.assertTrue(any(sub in e for e in errors), f"Expected error containing '{sub}'")

    def test_process_optical_file(self):
        with TemporaryDirectory() as td:
            td_path = Path(td)
            csv_path = td_path / "optical.csv"
            # Build rows: timestamps 1-3 fault, 4-15 normal, 16-18 fault
            rows = []
            # Fault run 1
            for ts in range(1, 4):
                rows.append(
                    {
                        "Timestamp": str(ts),
                        "Type": "TX",
                        "ID": "devA",
                        "BER": "0.0",
                        "OSNR": "0.0",
                        "InputPower": "1.0",
                        "OutputPower": "2.0",
                        "Failure": "1",
                    }
                )
            # Normal run (out of order timestamps)
            for ts in range(15, 3, -1):
                rows.append(
                    {
                        "Timestamp": str(ts),
                        "Type": "RX",
                        "ID": "devB",
                        "BER": "",
                        "OSNR": "0.0" if ts % 5 == 0 else "10.0",
                        "InputPower": "0.5",
                        "OutputPower": "1.5",
                        "Failure": "0",
                    }
                )
            # Fault run 2
            for ts in range(16, 19):
                rows.append(
                    {
                        "Timestamp": str(ts),
                        "Type": "TX",
                        "ID": "devC",
                        "BER": "1e-5",
                        "OSNR": "5.0",
                        "InputPower": "1.2",
                        "OutputPower": "2.2",
                        "Failure": "1",
                    }
                )
            # Write CSV
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "Timestamp",
                        "Type",
                        "ID",
                        "BER",
                        "OSNR",
                        "InputPower",
                        "OutputPower",
                        "Failure",
                    ],
                )
                writer.writeheader()
                for r in rows:
                    writer.writerow(r)

            incident_counter = {}
            rng = random.Random(0)
            data_dir = td_path  # dummy, source_file will be relative
            records = bud._process_optical_file(
                csv_path,
                subdomain="hard_failure",
                max_window=5,
                incident_counter=incident_counter,
                rng=rng,
                data_dir=data_dir,
            )
            # Should have 2 fault records and up to 2 normal windows (limited to fault count)
            self.assertEqual(len(records), 4)

            for rec in records:
                self.assertGreaterEqual(rec["timestamp_end"], rec["timestamp_start"])
                # sample_points timestamps monotonic
                pts = rec["evidence"]["sample_points"]
                ts_seq = [p["Timestamp"] for p in pts]
                self.assertEqual(ts_seq, sorted(ts_seq))
                # osnr_zero_count matches count of OSNR == 0.0
                osnr_vals = [p["OSNR"] for p in rec["evidence"]["sample_points"] if p["OSNR"] is not None]
                zero_cnt = sum(1 for v in osnr_vals if v == 0.0)
                self.assertEqual(rec["kpi_summary"]["osnr_zero_count"], zero_cnt)
                # symptom_summary must not contain forbidden words
                lowered = rec["symptom_summary"].lower()
                for word in ("fault", "normal"):
                    self.assertNotIn(word, lowered)

            # Verify 1:1 fault:normal balance (2 fault, 2 normal)
            fault_cnt = sum(1 for r in records if r["ground_truth"]["is_fault"])
            normal_cnt = len(records) - fault_cnt
            self.assertEqual(fault_cnt, normal_cnt)

    def test_compute_network_stats_and_alarm_features(self):
        # Simple alarm rows: (alarm_id, device_id, start_ts, end_ts)
        alarm_rows = [
            (0, 0, 10, 20),
            (1, 0, 15, 25),
            (2, 1, 12, 22),
        ]
        # causal_prior: 3x3 matrix with some links
        causal_prior = [
            [0, 1, 0],
            [1, 0, 1],
            [0, 1, 0],
        ]
        # topology: fully connected (including self)
        topology = [
            [1, 1, 0],
            [1, 1, 1],
            [0, 1, 1],
        ]
        stats = bud._compute_network_stats(alarm_rows, causal_prior, topology, window=10, min_types=0)

        # Verify that 'first' matrix has non-zero entries where expected
        self.assertTrue(any(v > 0 for row in stats["first"] for v in row))

        # Types list for features
        types = [0, 1, 2]
        feats = bud._alarm_features(types, stats)

        # Loud rank should be 1,2,3 based on counts
        counts = [stats["counts"].get(t, 0) for t in types]
        sorted_by_cnt = sorted(zip(types, counts), key=lambda x: -x[1])
        expected_rank = {t: i + 1 for i, (t, _) in enumerate(sorted_by_cnt)}
        for t in types:
            self.assertEqual(feats[t]["loud_rank"], expected_rank[t])

        # Precedence should be between 0 and 1
        for t in types:
            self.assertGreaterEqual(feats[t]["precedence"], 0.0)
            self.assertLessEqual(feats[t]["precedence"], 1.0)

        # Reachability set size should be <= number of other types
        for t in types:
            self.assertLessEqual(feats[t]["n_explained"], len(types) - 1)


class TestUnifiedLoaderUnit(unittest.TestCase):
    def test_strip_labels_immutability(self):
        original = {
            "a": 1,
            "ground_truth": {"is_fault": True},
            "provenance": {"source_file": "x"},
        }
        stripped = unified.strip_labels(original)
        self.assertNotIn("ground_truth", stripped)
        self.assertNotIn("provenance", stripped)
        # Original unchanged
        self.assertIn("ground_truth", original)
        self.assertIn("provenance", original)

    def test_load_and_iter_unified_filters(self):
        # Use real dataset paths
        dataset_path = unified.DEFAULT_DATASET_PATH
        # Ensure at least one optical test record exists
        records = unified.load_unified(dataset_path, include_labels=False, domain="optical", split="test")
        self.assertIsInstance(records, list)
        for rec in records:
            self.assertNotIn("ground_truth", rec)
            self.assertNotIn("provenance", rec)
            self.assertEqual(rec["domain"], "optical")
            self.assertEqual(rec["split"], "test")

        # Compare iterator vs list
        iterated = list(
            unified.iter_unified(
                dataset_path, include_labels=False, domain="optical", split="test"
            )
        )
        self.assertEqual(records, iterated)

    def test_verify_integrity(self):
        # Copy real dataset to a temp location
        with TemporaryDirectory() as td:
            td_path = Path(td)
            src_jsonl = unified.DEFAULT_DATASET_PATH
            src_manifest = unified.DEFAULT_MANIFEST_PATH
            tmp_jsonl = td_path / "copy.jsonl"
            tmp_manifest = td_path / "copy_manifest.json"
            # Copy files
            tmp_jsonl.write_bytes(src_jsonl.read_bytes())
            tmp_manifest.write_bytes(src_manifest.read_bytes())

            # Should be valid
            self.assertTrue(unified.verify_integrity(tmp_jsonl, tmp_manifest))

            # Tamper the JSONL (modify first line)
            with tmp_jsonl.open("r+", encoding="utf-8") as f:
                lines = f.readlines()
                if lines:
                    first = json.loads(lines[0])
                    first["incident_id"] = "tampered"
                    f.seek(0)
                    f.truncate()
                    f.write(json.dumps(first) + "\n")
                    f.writelines(lines[1:])

            # Now integrity should fail
            self.assertFalse(unified.verify_integrity(tmp_jsonl, tmp_manifest))


class TestUnifiedDatasetArtifact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset_path = unified.DEFAULT_DATASET_PATH
        cls.manifest_path = unified.DEFAULT_MANIFEST_PATH
        cls.records = unified.load_unified(cls.dataset_path, include_labels=True)

    def test_verify_integrity_true(self):
        self.assertTrue(unified.verify_integrity(self.dataset_path, self.manifest_path))

    def test_validate_records_clean(self):
        errors = bud.validate_records(self.records)
        self.assertEqual(errors, [])

    def test_counts_match_manifest(self):
        manifest = unified.load_manifest(self.manifest_path)
        self.assertEqual(manifest["total_records"], len(self.records))
        # Domain counts
        domain_counts = {}
        for r in self.records:
            domain_counts[r["domain"]] = domain_counts.get(r["domain"], 0) + 1
        self.assertEqual(domain_counts, manifest["counts_by_domain"])

        # Fault category counts
        fault_counts = {}
        for r in self.records:
            cat = r["ground_truth"]["fault_category"]
            fault_counts[cat] = fault_counts.get(cat, 0) + 1
        self.assertEqual(fault_counts, manifest["counts_by_fault_category"])

    def test_splits_cover_all_domains(self):
        splits = {"train", "val", "test"}
        present_domains = sorted({r["domain"] for r in self.records})
        for required in ("optical", "telecomts", "huawei"):
            self.assertIn(required, present_domains)
        for domain in present_domains:
            domain_recs = [r for r in self.records if r["domain"] == domain]
            self.assertTrue(domain_recs, f"No records for domain {domain}")
            rec_splits = {r["split"] for r in domain_recs} - {"embargo"}
            self.assertEqual(rec_splits, splits, f"Domain {domain} missing splits")

    def test_incident_id_prefixes_and_no_leak_words(self):
        prefixes = {
            "telco-opt-",
            "telco-opts-",
            "telco-5g-",
            "telco-5gkb-",
            "telco-hw-",
            "telco-cisco-",
            "telco-tlog-",
        }
        forbidden = {"fault", "normal", "jamming"}
        for r in self.records:
            inc = r["incident_id"]
            self.assertTrue(any(inc.startswith(p) for p in prefixes))
            lowered = inc.lower()
            for word in forbidden:
                self.assertNotIn(word, lowered)

    def test_no_ground_truth_leakage_in_kpi_or_evidence(self):
        for r in self.records:
            kpi = r["kpi_summary"]
            for key in kpi:
                self.assertFalse(key.startswith("root_"), f"Leak in kpi_summary {key}")
            ev = r["evidence"]
            forbidden = {"root_features", "troubleshooting_ticket", "labels"}
            self.assertTrue(forbidden.isdisjoint(ev.keys()), f"Leak in evidence keys {ev.keys()}")

    def test_huawei_records_rich_features(self):
        huawei_recs = [r for r in self.records if r["domain"] == "huawei"]
        # Collect unique precedence values
        precedence_vals = set()
        root_features_present = 0
        for r in huawei_recs:
            gt_details = r["ground_truth"]["details"]
            if "root_features" in gt_details:
                root_features_present += 1
            kpi = r["kpi_summary"]
            precedence_vals.add(kpi.get("loudest_precedence"))
            precedence_vals.add(kpi.get("top_candidate_precedence"))
        self.assertGreater(len(precedence_vals), 50, "Not enough unique precedence values")
        self.assertGreater(root_features_present, 0, "No root_features found in Huawei records")

    def test_telecomts_no_empty_affected_kpis(self):
        telecom_recs = [r for r in self.records if r["domain"] == "telecomts"]
        for r in telecom_recs:
            affected = r["evidence"].get("affected_kpis", [])
            for k in affected:
                self.assertTrue(isinstance(k, str) and k.strip(), "Empty KPI string found")

    def test_provenance_source_files_exist_and_use_posix(self):
        data_root = unified.DEFAULT_DATASET_PATH.parent
        if not (data_root / "external").is_dir():
            self.skipTest("raw source data (data/external/, git-ignored) is not downloaded")
        for r in self.records:
            src = r["provenance"]["source_file"]
            self.assertIn("/", src)  # POSIX separator
            full_path = data_root / src
            self.assertTrue(full_path.is_file(), f"Source file missing: {full_path}")

    def test_dataset_file_size_limit(self):
        size = self.dataset_path.stat().st_size
        self.assertLess(size, 25 * 1024 * 1024, "Dataset file exceeds 25 MB")


if __name__ == "__main__":
    unittest.main()