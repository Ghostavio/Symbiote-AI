"""A política de automação: o template em pt-BR e o modelo em inglês andam juntos."""

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "templates" / "project-reference.template.md"
MODEL = REPO_ROOT / ".claude" / "PROJECT_REFERENCE.md"
CONTRIBUTING = REPO_ROOT / "CONTRIBUTING.md"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"


def load_installer():
    spec = importlib.util.spec_from_file_location("install_kit_for_policy_tests", INSTALLER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


installer = load_installer()

TEMPLATE_HEADING = "## Política de automação"
MODEL_HEADING = "## Automation policy (Política de automação)"

# Os três valores, do template (pt-BR) para o modelo (inglês).
VALUES = {
    "só a pessoa": "the person only",
    "o agente depois de confirmação": "the agent after confirmation",
    "o agente sozinho": "the agent alone",
}

# Linha a linha: como a ação começa em cada língua e o valor padrão do kit.
DEFAULT_ROWS = (
    ("fazer commit", "commit", "o agente depois de confirmação"),
    ("enviar ao remoto", "push to the remote", "o agente depois de confirmação"),
    ("abrir pr", "open a pr", "o agente depois de confirmação"),
    ("mesclar", "merge", "só a pessoa"),
    ("publicar", "publish", "só a pessoa"),
    ("apagar", "delete", "só a pessoa"),
    ("mudar o estado", "change the state", "só a pessoa"),
    ("registrar horas", "log time", "o agente depois de confirmação"),
)

# A parte de como ajustar um valor, em cada língua: o título e as regras que não podem faltar.
ADJUST_PARTS = (
    ("### Como ajustar um valor", "### How to change a value"),
    ("editar a tabela à mão", "edit the table by hand"),
    ("pedir ao agente na conversa", "ask the agent in the conversation"),
    ("espera o sim", "waits for a yes"),
    ("commit próprio", "commit of its own"),
    ("Pedir a ação não é pedir a troca", "Asking for the action is not asking for the change"),
    ("nunca troca um valor por conta própria", "never changes a value on its own"),
    ("não é pedido e não muda a política", "is not a request and does not change the policy"),
    ("Enquanto a referência do projeto não foi gerada", "While the project's reference has not been generated"),
)

# No repositório do kit, a seção do CONTRIBUTING.md muda só a linha de mesclar, nas duas metades do guia.
MERGE_ROW = 3
KIT_SECTIONS = (
    ("## Política de automação neste repositório", TEMPLATE, TEMPLATE_HEADING, "o agente depois de confirmação", "nunca no modelo"),
    ("## Automation policy in this repository", MODEL, MODEL_HEADING, "the agent after confirmation", "never in the model"),
)


def section(text, heading):
    """O texto da seção `heading`, até o próximo `## ` ou a próxima linha `---`."""
    lines = text.splitlines()
    if heading not in lines:
        raise AssertionError(f"seção ausente: {heading}")
    body = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith("## ") or line.strip() == "---":
            break
        body.append(line)
    return "\n".join(body)


def first_table(text):
    """As linhas da primeira tabela do texto, sem o cabeçalho e o separador."""
    rows = []
    for line in text.splitlines():
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows[2:]


def policy_sections():
    template = section(TEMPLATE.read_text(encoding="utf-8"), TEMPLATE_HEADING)
    model = section(MODEL.read_text(encoding="utf-8"), MODEL_HEADING)
    return template, model


class PolicyTableTests(unittest.TestCase):
    def test_template_and_model_have_the_same_rows_in_the_same_order(self):
        template, model = policy_sections()
        pt_rows, en_rows = first_table(template), first_table(model)
        self.assertEqual(len(pt_rows), len(DEFAULT_ROWS), pt_rows)
        self.assertEqual(len(en_rows), len(DEFAULT_ROWS), en_rows)
        for number, (pt, en, expected) in enumerate(zip(pt_rows, en_rows, DEFAULT_ROWS), start=1):
            pt_start, en_start, _ = expected
            with self.subTest(linha=number):
                self.assertEqual(len(pt), 2, pt)
                self.assertEqual(len(en), 2, en)
                self.assertTrue(pt[0].lower().startswith(pt_start), pt[0])
                self.assertTrue(en[0].lower().startswith(en_start), en[0])
                self.assertIn(pt[1], VALUES)
                self.assertEqual(en[1], VALUES[pt[1]])

    def test_kit_defaults_are_unchanged(self):
        # O modelo é o que o instalador leva: mesclar continua "só a pessoa" nele.
        template, model = policy_sections()
        pt_values = [row[1] for row in first_table(template)]
        en_values = [row[1] for row in first_table(model)]
        self.assertEqual(pt_values, [row[2] for row in DEFAULT_ROWS])
        self.assertEqual(en_values, [VALUES[row[2]] for row in DEFAULT_ROWS])


class AdjustingTests(unittest.TestCase):
    def test_both_texts_explain_how_to_adjust_a_value(self):
        template, model = policy_sections()
        for pt, en in ADJUST_PARTS:
            with self.subTest(parte=pt):
                self.assertIn(pt, template)
                self.assertIn(en, model)


class KitRepositoryTests(unittest.TestCase):
    def test_contributing_changes_only_the_merge_row_for_the_kit(self):
        contributing = CONTRIBUTING.read_text(encoding="utf-8")
        for heading, policy_file, policy_heading, value, never_in_model in KIT_SECTIONS:
            with self.subTest(secao=heading):
                kit = section(contributing, heading)
                defaults = first_table(section(policy_file.read_text(encoding="utf-8"), policy_heading))
                self.assertEqual(first_table(kit), [[defaults[MERGE_ROW][0], value]])
                self.assertIn(never_in_model, kit)

    def test_model_notice_sends_only_the_kit_repository_to_contributing(self):
        lines = MODEL.read_text(encoding="utf-8").splitlines()
        notice = "\n".join(lines[: lines.index("---")])
        contributing = CONTRIBUTING.read_text(encoding="utf-8").splitlines()
        for heading, *_ in KIT_SECTIONS:
            with self.subTest(secao=heading):
                self.assertIn(heading, contributing)
                self.assertIn(heading[len("## ") :], notice)
        # O aviso exige o que o instalador nunca leva e diz que nenhum CONTRIBUTING.md afrouxa outro projeto.
        self.assertIn("scripts/install-manifest.json", notice)
        self.assertIn("no `CONTRIBUTING.md` loosens it", notice)

    def test_contributing_is_not_installed(self):
        manifest = installer.load_manifest(REPO_ROOT)
        self.assertEqual(installer.classes_of("CONTRIBUTING.md", manifest), ["kit_only"])
        with tempfile.TemporaryDirectory() as tmp:
            planned = {entry.path for entry in installer.build_plan(REPO_ROOT, Path(tmp), []).entries}
        self.assertIn(".claude/PROJECT_REFERENCE.md", planned)
        self.assertNotIn("CONTRIBUTING.md", planned)


if __name__ == "__main__":
    unittest.main()
