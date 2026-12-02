import sys
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path


BINARY = Path("./merkle_demo").resolve()


class FolderEdgeCases(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source = Path(self.temp_dir.name) / "source"
        self.destination = Path(self.temp_dir.name) / "destination"
        self.source.mkdir()
        self.destination.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_cli(self, *args, expected_code=0):
        cmd = [str(BINARY), str(self.source), str(self.destination)] + list(args)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, expected_code, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def test_empty_folders(self):
        output = self.run_cli()
        self.assertIn("The files match", output)

    def test_mismatched_filenames(self):
        (self.source / "one.txt").write_bytes(b"same")
        (self.destination / "two.txt").write_bytes(b"same")

        output = self.run_cli("--copy", expected_code=1)
        self.assertTrue(any("same filenames" in line for line in output))

        dest_files = [p.name for p in self.destination.iterdir()]
        self.assertEqual(dest_files, ["two.txt"])

    def test_odd_file_count_and_selective_copy(self):
        original = {
            "a.txt": b"",
            "b.txt": b"unchanged",
            "z.bin": b"original",
        }
        for name, data in original.items():
            (self.source / name).write_bytes(data)
            (self.destination / name).write_bytes(data)

        updates = {
            "a.txt": b"no longer empty",
            "z.bin": b"\x61\x00\x80\xff",
        }
        for name, data in updates.items():
            (self.source / name).write_bytes(data)

        output = self.run_cli()
        header_idx = output.index("Files with different contents:")
        self.assertEqual(output[header_idx + 1:], ["a.txt", "z.bin"])

        for name, data in original.items():
            self.assertEqual((self.destination / name).read_bytes(), data)

        copy_output = self.run_cli("--copy")
        copied_lines = [line for line in copy_output if line.startswith("Copied: ")]
        self.assertEqual(copied_lines, ["Copied: a.txt", "Copied: z.bin"])

        for name in original:
            src_bytes = (self.source / name).read_bytes()
            dst_bytes = (self.destination / name).read_bytes()
            self.assertEqual(dst_bytes, src_bytes)

        self.assertIn("The files match", self.run_cli())

    def test_single_file_reference_digests(self):
        test_inputs = [
            b"",
            b"abc",
            b"a" * 64,
            b"a" * 65,
            b"\x61\x00\x80\xff",
        ]
        algorithms = [
            (hashlib.sha256, []),
            (hashlib.blake2s, ["--blake2s"]),
        ]

        for hash_fn, flags in algorithms:
            for data in test_inputs:
                (self.source / "test.bin").write_bytes(data)
                (self.destination / "test.bin").write_bytes(data)

                output = self.run_cli(*flags)
                expected_digest = hash_fn(data).hexdigest()

                source_root = ""
                dest_root = ""
                for line in output:
                    if line.startswith("Source root:"):
                        source_root = line.split(":", 1)[1].strip()
                    elif line.startswith("Destination root:"):
                        dest_root = line.split(":", 1)[1].strip()

                self.assertEqual(source_root, expected_digest)
                self.assertEqual(dest_root, expected_digest)
                self.assertIn("The files match", output)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        BINARY = Path(sys.argv.pop(1)).resolve()
    unittest.main(verbosity=2)