"""Synthetic examples only. Nothing in these strings is executed."""
import unittest

from prism_actions import classify_changes, classify_command, classify_patch


class TestCommands(unittest.TestCase):
    def check(self, label, *examples):
        for cmd in examples:
            with self.subTest(cmd=cmd):
                self.assertEqual(classify_command(cmd), label)

    def test_tests(self):
        self.check("testing", "node --check prism_live.js", "node --test",
                   "python3 -B -m unittest -v", "/usr/bin/python3.9 -m pytest",
                   "cd 'a b' && env DEBUG=1 pytest -q | tail -20", "npm run test",
                   "pnpm test", "npm run test:unit", "npx playwright test",
                   "go test ./...", "cargo test --quiet", "pytest > result.log",
                   ["/bin/zsh", "-lc", "cd ./foo && env A=b go test ./..."],
                   ["env", "-i", "TEST=1", "cargo", "test"])

    def test_search(self):
        self.check("search", "env X=1 rg pytest", "ls -lah | head", "cat README.md",
                   "sed -n '2,50p' file.py", "git diff", "find . -name '*.md'",
                   "grep 'cd a && pytest' app.py", "rg 'npm run test' tests",
                   "grep '>' docs.md", "grep '&&' pytest", ["grep", "node --check", "docs.md"])

    def test_test_log_tee_is_scoped_to_one_pipeline(self):
        self.check("testing", "pytest -q 2>&1 | tee results.log",
                   "node --test tests/live.js | tee /tmp/tests.log",
                   "npm test | tail -50 | /usr/bin/tee -a results.txt",
                   ["zsh", "-lc", "python3 -B -m unittest |& tee report.txt"])
        self.check("coding", "pytest && cat source | tee main.rs",
                   "node --test || tee main.rs", "pytest | tee tests.log; echo ok > main.rs")
        self.check("docs", "pytest; tee NOTES.md")

    def test_writes(self):
        self.check("coding", "echo foo > src/app.py", "cat code | tee main.rs",
                   "apply_patch", "sed -i '' s/a/b/ app.py", "cat > main.py <<'EOF'\npytest\nEOF",
                   ["apply_patch", "*** Update File: a.md\n*** Add File: b.js\n"])
        self.check("docs", "echo pytest >> README.md", "tee docs/demo.rst",
                   "sed -i 's/a/b/' CHANGELOG.md", "apply_patch <<'EOF'\n*** Begin Patch\n*** Update File: docs/notes.md\n*** End Patch\nEOF",
                   ["apply_patch", "*** Add File: README.md\n+pytest\n"])

    def test_changes(self):
        self.assertEqual(classify_changes(["docs/manual.md", "README"]), "docs")
        self.assertEqual(classify_changes(["README.md", "index.js"]), "coding")
        self.assertEqual(classify_changes([]), "coding")
        self.assertEqual(classify_patch("*** Update File: demo.md\n+x.py\n"), "docs")
        self.assertEqual(classify_patch("*** Delete File: a.md\n*** Add File: b.py\n"), "coding")

    def test_untrusted_text(self):
        self.check("tool", "echo pytest", "echo 'cargo test; node --check a.js'",
                   "echo '&&' pytest", r"echo \; pytest", "echo '>' docs.md",
                   "python -c 'print(\"pytest\")'", "npm run build", "echo hi 2>&1",
                   ["echo", "&&", "pytest"], ["echo", ">", "README.md"],
                   "echo 'broken", "", [], {}, None)


if __name__ == "__main__":
    unittest.main()
