"""Regressões nos links e nas regras de medição de tokens do workflow."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / "docs/workflow.md"
MATRIX = ROOT / "ai-tools-matrix.md"
REFERENCE = ROOT / "templates/project-reference.template.md"


def headings(path):
    titles = re.findall(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
    return {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles}


class TokenUsageDocsTests(unittest.TestCase):
    def test_links_to_token_usage_sections_resolve(self):
        targets = {
            WORKFLOW: "registro-de-tokens",
            MATRIX: "fontes-de-consumo-de-tokens",
        }
        sources = (WORKFLOW, MATRIX, REFERENCE) + tuple(
            ROOT / source for source in (
                "README.md",
                "README.en.md",
                "GUIA-DE-EXPANSAO.md",
                "i18n/en/expansion-guide.md",
                "processes/phase-code-review.md",
                "templates/spec-template.md",
                "processes/integrar.md",
                "processes/start-workflow.md",
                "processes/spec-builder.md",
            )
        )
        for source in sources:
            links = re.findall(r"\]\(([^#()\s]*)#([^()\s]+)\)", source.read_text(encoding="utf-8"))
            checked = 0
            for path, anchor in links:
                target = (source.parent / path).resolve() if path else source
                if target in targets and anchor.endswith(targets[target]):
                    with self.subTest(source=source.relative_to(ROOT), anchor=anchor):
                        self.assertIn(anchor, headings(target))
                    checked += 1
            self.assertGreater(checked, 0, source.relative_to(ROOT))

    def test_measurement_is_opt_in_and_partial_values_are_explicit(self):
        reference = REFERENCE.read_text(encoding="utf-8")
        workflow = WORKFLOW.read_text(encoding="utf-8").split("### 7.4 Registro de tokens", 1)[1].split("\n---", 1)[0]
        self.assertIn("Registro de tokens por tarefa:** desativado", reference)
        self.assertIn("A ausência desta seção equivale a desativado", reference)
        self.assertIn("Não estime.", workflow)
        self.assertIn("`não medido (subtotal conhecido: N)`", workflow)
        self.assertIn("Se o acumulado diminuir, trate o intervalo como `não medido`.", workflow)
        self.assertIn("\n**Solicitação de consumo.** Em toda delegação", workflow)

    def test_codex_baseline_covers_resumed_and_forked_threads(self):
        matrix = MATRIX.read_text(encoding="utf-8")
        row = next(line for line in matrix.splitlines() if line.startswith("| Codex | No `codex exec --json`"))
        for concept in ("`resume`", "`fork`", "acumulado", "base", "`não medido`"):
            with self.subTest(concept=concept):
                self.assertIn(concept, row)

    def test_claude_code_baseline_covers_derived_sessions_and_rounded_values(self):
        matrix = MATRIX.read_text(encoding="utf-8")
        row = next(line for line in matrix.splitlines() if line.startswith("| Claude Code | Com OpenTelemetry"))
        for concept in ("`resume`", "`fork`", "acumulado", "`/clear`", "Valores abreviados, como `1.2k`, ficam como `não medido`."):
            with self.subTest(concept=concept):
                self.assertIn(concept, row)

    def test_report_example_counts_the_known_delta_once(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        rows = [line for line in workflow.splitlines() if line.startswith("| ABC-12 |")]
        self.assertTrue(rows)
        deltas = []
        for row in rows:
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            source, tokens = cells[3], cells[5]
            first, last = re.search(r"([0-9.]+) → ([0-9.]+)", source).groups()
            delta = int(last.replace(".", "")) - int(first.replace(".", ""))
            recorded = re.fullmatch(r"([0-9.]+)|não medido \(subtotal conhecido: ([0-9.]+)\)", tokens)
            with self.subTest(row=row):
                self.assertIsNotNone(recorded, tokens)
                self.assertEqual(delta, int((recorded[1] or recorded[2]).replace(".", "")))
            deltas.append(delta)
        subtotal = sum(deltas)
        self.assertIn(f"subtotal conhecido: {subtotal:,}".replace(",", "."), workflow.split("Nesse exemplo,", 1)[1])


if __name__ == "__main__":
    unittest.main()
