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

    def test_windows_launchers_and_powershell_test_pipelines(self):
        self.check("testing",
                   [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                    "-NoProfile", "-Command", r"Set-Location .\src; .\.venv\Scripts\python.exe -B -m unittest"],
                   ["pwsh.exe", "-NoLogo", "-c", "dotnet test"],
                   ["cmd.exe", "/D", "/S", "/C", "npm.cmd run test:unit"],
                   ["cmd", "/c", "py.exe", "-3.12", "-X", "utf8", "-m", "pytest"],
                   r"""powershell.exe -Command "& 'C:\Program Files\Python312\python.exe' -m pytest" """,
                   r".\.venv\Scripts\pytest.exe -q", "py -3.12 -m unittest",
                   "py -3 -Xutf8 -B -m pytest", "npm.cmd test", "gradlew.bat test",
                   "cmd /c npm test", 'pwsh -Command "& { Invoke-Pester -CI }"',
                   "Invoke-Pester | Tee-Object -FilePath report.log",
                   "dotnet.exe test | Out-File -FilePath report.txt")

    def test_windows_reads_and_writes(self):
        self.check("search", ["pwsh", "-Command", "Get-ChildItem | Select-String pytest"],
                   r"Get-Content .\app.py", "Get-Item notes.txt", "Test-Path README",
                   'cmd.exe /C "findstr pytest app.py"', "dir > NUL", "Get-Content README > $null")
        self.check("coding", r"Set-Content -Path .\src\app.py -Value 'pytest'",
                   ["powershell", "-Command", "Add-Content", "app.js", "npm test"],
                   "Clear-Content app.js", "New-Item -ItemType File -Path test.ps1")
        self.check("docs", r"""pwsh -c "Set-Content -Value 'pytest' -LiteralPath .\docs\README" """,
                   "Get-Content notes.txt | Out-File -FilePath README.md")
        self.assertEqual(classify_changes([r"docs\README", r"other\LICENSE"]), "docs")

    def test_windows_script_arguments_and_quoted_data_are_inert(self):
        self.check("tool", ["pwsh", "-File", "task.ps1", "-Command", "pytest"],
                   ["powershell.exe", "-EncodedCommand", "pytest"],
                   ["cmd.exe", "/C", "echo", "npm test"],
                   ["pwsh", "-Command", "Write-Host 'Invoke-Pester; npm test'"],
                   'Write-Output "dotnet test"', "py -3.12 -c 'print(123)'",
                   "cmd /c echo pytest", "npm.cmd run build")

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
