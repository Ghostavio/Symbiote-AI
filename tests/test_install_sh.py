"""Testes do install.sh, a instalação de uma linha.

O CI usa um checkout raso e sem tags. Por isso, os testes não dependem do
histórico do próprio clone: montam um kit de mentira, com os arquivos
rastreados do kit num repositório git novo e com tags próprias, e o usam como
SYMBIOTE_AI_REPO. HOME e SYMBIOTE_AI_HOME ficam em pastas temporárias.
"""

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "install.sh"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"
SH = shutil.which("sh")
GIT = shutil.which("git")
PYTHON3 = shutil.which("python3")
RECORD = ".symbiote-ai/instalacao.json"
ERROR_PREFIX = "symbiote-ai: erro: "
# Num gancho do git, estas variáveis apontariam o comando para outro repositório.
GIT_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
# Os repositórios de mentira não leem a configuração global nem a do sistema.
ISOLATED_GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
COMMITTER = ("-c", "user.name=Teste", "-c", "user.email=teste@example.invalid")
COMMITTER += ("-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false")


def load_installer():
    spec = importlib.util.spec_from_file_location("install_kit_for_install_sh_tests", INSTALLER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


installer = load_installer()


def script_text():
    return SCRIPT.read_text(encoding="utf-8")


def default_version():
    found = re.search(r'^DEFAULT_VERSION="(v[0-9]+\.[0-9]+\.[0-9]+)"$', script_text(), re.MULTILINE)
    if found is None:
        raise AssertionError('o install.sh não tem a linha DEFAULT_VERSION="vX.Y.Z"')
    return found.group(1)


def git(root, *args):
    env = {key: value for key, value in os.environ.items() if key not in installer.GIT_REDIRECT_VARS}
    env.update(ISOLATED_GIT)
    result = subprocess.run([GIT, "-C", str(root), *args], check=True, capture_output=True, env=env)
    return result.stdout.decode("utf-8").strip()


def utf8_locale():
    """Um idioma UTF-8 da máquina, de preferência o de um país, como en_US.UTF-8; sem nenhum, None."""
    try:
        names = subprocess.run(["locale", "-a"], capture_output=True, text=True, errors="replace").stdout.split()
    except OSError:
        return None
    found = sorted((name for name in names if re.search(r"(?i)\.utf-?8$", name)), key=lambda name: "_" not in name)
    return found[0] if found else None


class InstallShTextTest(unittest.TestCase):
    """O texto do script: o que dá para conferir sem rodá-lo."""

    def code_lines(self):
        return [line for line in script_text().splitlines() if not line.lstrip().startswith("#")]

    def test_the_whole_script_is_one_block(self):
        # Entre chaves, o shell lê o script inteiro antes de rodar a primeira linha.
        text = script_text()
        self.assertTrue(text.startswith("#!/bin/sh\n"))
        self.assertTrue(text.endswith("\n}\n"))
        code = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        self.assertEqual((code[0], code[-1]), ("{", "}"))
        found = re.fullmatch(r'([a-z_]+) "\$@"', code[-2])
        self.assertIsNotNone(found, code[-2])
        self.assertIn(f"\n{found.group(1)}() {{\n", text)
        self.assertEqual(text.count(code[-2]), 1)

    def test_no_sudo_eval_curl_or_wget_in_the_code(self):
        for line in self.code_lines():
            for word in ("sudo", "eval", "curl", "wget"):
                with self.subTest(word=word, line=line):
                    self.assertNotRegex(line, rf"\b{word}\b")

    def test_no_bashisms(self):
        # A substituição do bash, ${nome/a/b} ou ${nome//a/b}, tem a barra logo depois do nome. O corte
        # de prefixo do sh, como ${nome#*://}, não.
        for line in self.code_lines():
            for pattern in (r"\[\[", r"\bpipefail\b", r"^\s*local\s", r"^\s*function\s", r"\$'", r"\$\{\w+/"):
                with self.subTest(pattern=pattern, line=line):
                    self.assertNotRegex(line, pattern)

    @unittest.skipIf(SH is None, "sh indisponível")
    def test_sh_accepts_the_syntax(self):
        result = subprocess.run([SH, "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipIf(os.name == "nt", "o Windows não tem o bit de execução")
    def test_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_unsets_the_same_git_variables_as_the_installer(self):
        # O script tira do ambiente as variáveis que o scripts/install-kit.py tira antes de chamar o git.
        # No comando de aplicar, o --git-dir e o --work-tree valem acima do GIT_DIR e do GIT_WORK_TREE.
        expected = set(installer.GIT_REDIRECT_VARS)
        self.assertIn("GIT_ALTERNATE_OBJECT_DIRECTORIES", expected)
        text = script_text().replace("\\\n", " ")
        unset = re.findall(r"^\s*unset ((?:GIT_[A-Z_]+ *)+)$", text, re.MULTILINE)
        self.assertEqual(len(unset), 1, unset)
        self.assertEqual(set(unset[0].split()), expected)
        apply_lines = [line for line in text.splitlines() if line.lstrip().startswith("comando=")]
        removed = set(re.findall(r" -u (GIT_[A-Z_]+)", "\n".join(apply_lines)))
        self.assertEqual(removed, expected - {"GIT_DIR", "GIT_WORK_TREE"})

    def test_scripts_readme_lists_the_variables_taken_from_the_environment(self):
        readme = (REPO_ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        lists = re.findall(r"tiram do ambiente estas variáveis do git: ((?:`GIT_[A-Z_]+`(?:, | e )?)+)", readme)
        self.assertEqual(len(lists), 1)
        self.assertEqual(set(re.findall(r"GIT_[A-Z_]+", lists[0])), set(installer.GIT_REDIRECT_VARS))

    def test_default_version_is_the_latest_release_in_the_changelog(self):
        changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        releases = re.findall(r"^## \[([0-9]+\.[0-9]+\.[0-9]+)\]", changelog, re.MULTILINE)
        self.assertTrue(releases, "o CHANGELOG.md não tem versão lançada")
        self.assertEqual(default_version(), "v" + releases[0])

    def test_readmes_point_to_the_same_tag(self):
        # Os READMEs citam o endereço desde a v0.5.0; a cada corte, a tag deles sobe com a versão padrão.
        raw = r"raw\.githubusercontent\.com/Ghostavio/Symbiote-AI/([^/\s]+)/install\.sh"
        for name in ("README.md", "README.en.md"):
            tags = re.findall(raw, (REPO_ROOT / name).read_text(encoding="utf-8"))
            with self.subTest(readme=name):
                self.assertTrue(tags, "o README deve trazer o comando de uma linha do install.sh")
                for tag in tags:
                    self.assertEqual(tag, default_version())


@unittest.skipIf(SH is None or GIT is None or PYTHON3 is None, "precisa de sh, git e python3")
class InstallShRunTest(unittest.TestCase):
    """O script rodado com sh, contra um kit de mentira montado uma vez para a classe."""

    @classmethod
    def setUpClass(cls):
        cls._fake = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._fake.cleanup)
        repo = Path(cls._fake.name) / "kit-de-mentira"
        try:
            tracked = git(REPO_ROOT, "ls-files", "-z").split("\0")
        except subprocess.CalledProcessError as exc:
            raise unittest.SkipTest("o kit não é um checkout git") from exc
        for rel in filter(None, tracked):
            source = REPO_ROOT / rel
            if source.is_file():
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, repo / rel)
        git(repo, "-c", "init.defaultBranch=main", "init", "-q")
        git(repo, "add", "-A")
        git(repo, *COMMITTER, "commit", "-q", "--no-verify", "-m", "primeira")
        git(repo, *COMMITTER, "tag", "-a", "v9.9.9", "-m", "v9.9.9")
        git(repo, *COMMITTER, "tag", default_version())
        with open(repo / "docs" / "aprendizados.md", "a", encoding="utf-8") as handle:
            handle.write("\nSegunda versão do kit de mentira.\n")
        git(repo, *COMMITTER, "commit", "-q", "--no-verify", "-am", "segunda")
        git(repo, *COMMITTER, "tag", "-a", "v9.9.10", "-m", "v9.9.10")
        cls.repo = str(repo)
        cls.commit1 = git(repo, "rev-parse", "v9.9.9^{commit}")
        cls.commit2 = git(repo, "rev-parse", "v9.9.10^{commit}")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.base = self.tmp / "symbiote"
        self.kit = self.base / "kit"
        self.project = self.tmp / "projeto"
        self.project.mkdir()

    def run_sh(self, *args, version="v9.9.9", base=True, extra=None, path=None, piped=None, cwd=None):
        """Roda o script com sh; com piped, o texto entra pela entrada padrão, como no curl | sh."""
        env = {"PATH": path if path is not None else os.environ.get("PATH", ""), "HOME": str(self.home)}
        env.update(ISOLATED_GIT, SYMBIOTE_AI_REPO=self.repo)
        if version is not None:
            env["SYMBIOTE_AI_VERSION"] = version
        if base:
            env["SYMBIOTE_AI_HOME"] = str(self.base)
        env.update(extra or {})
        return subprocess.run(
            [SH, "-s", "--", *args] if piped is not None else [SH, str(SCRIPT), *args],
            input=piped,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env={key: value for key, value in env.items() if value is not None},
            cwd=cwd or self.tmp,
        )

    def paste(self, result, cwd, extra=None):
        """Cola numa pasta, com sh, o comando de aplicar que o script mostrou."""
        self.assertIn("rode:\n  ", result.stderr)
        command = result.stderr.split("rode:\n  ", 1)[1].rstrip("\n")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.home), **ISOLATED_GIT, **(extra or {})}
        return subprocess.run([SH, "-c", command], capture_output=True, text=True, env=env, cwd=cwd)

    def clone_kit(self, target):
        git(self.tmp, "clone", "--quiet", "--", self.repo, str(target))

    def assert_refused(self, result, *words):
        self.assertEqual(result.returncode, 2, result.stderr)
        # O instalador não rodou: ele sempre escreve o plano, ou o próprio erro.
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Erro: ", result.stderr)
        self.assertIn(ERROR_PREFIX, result.stderr)
        for word in words:
            self.assertIn(word, result.stderr)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_first_run_clones_the_tag_and_only_shows_the_plan(self):
        # Sem SYMBIOTE_AI_VERSION nem SYMBIOTE_AI_HOME: a versão padrão, na pasta padrão.
        # Um XDG_DATA_HOME relativo não vale, como manda a especificação XDG. O endereço file://
        # faz o git respeitar um --depth, que ele ignora num caminho local: o teste veria um clone raso.
        extra = {"XDG_DATA_HOME": "relativo", "SYMBIOTE_AI_REPO": Path(self.repo).as_uri()}
        result = self.run_sh(str(self.project), version=None, base=False, extra=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.tmp / "relativo").exists())
        kit = self.home / ".local" / "share" / "symbiote-ai" / "kit"
        self.assertEqual(git(kit, "rev-parse", "HEAD"), self.commit1)
        self.assertEqual(subprocess.run([GIT, "-C", str(kit), "symbolic-ref", "-q", "HEAD"]).returncode, 1)
        self.assertFalse((kit / ".git" / "shallow").exists(), "o clone não pode ser raso")
        self.assertEqual(git(kit, "status", "--porcelain"), "")
        self.assertEqual(sorted(os.listdir(self.home)), [".local"])
        self.assertEqual(sorted(os.listdir(kit.parent)), ["kit"])
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertIn("Resumo:", result.stdout)
        for word in (default_version(), self.commit1, str(kit)):
            self.assertIn(word, result.stderr)
        self.assertIn(f"'{kit / 'scripts' / 'install-kit.py'}' --aplicar '{self.project}'\n", result.stderr)
        self.assertIn("symbiote-ai: para aplicar o plano, rode:\n  cd -- ", result.stderr)
        self.assertNotIn("se o plano pede", result.stderr)

    def test_a_cut_download_runs_nothing(self):
        # Cortes em cada fim de linha e em cada caractere do fim do arquivo.
        text = script_text()
        ends = [index + 1 for index, char in enumerate(text) if char == "\n"][:-1]
        for size in sorted(set(ends) | set(range(len(text) - 40, len(text) - 1))):
            with self.subTest(size=size, tail=text[:size][-20:]):
                result = self.run_sh(str(self.project), "--aplicar", piped=text[:size])
                # O erro de sintaxe do shell pode repetir a linha cortada, mas não começa com o prefixo.
                self.assertNotRegex(result.stderr, r"(?m)^symbiote-ai:")
                self.assertFalse(self.base.exists())

    def test_apply_writes_the_files_and_the_record(self):
        # O argparse aceita a opção abreviada, e o script também: sem o comando de aplicar no fim.
        result = self.run_sh(str(self.project), "--apl")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.project / "AGENTS.md").is_file())
        record = json.loads((self.project / RECORD).read_text(encoding="utf-8"))
        self.assertEqual(record["kit"]["commit"], self.commit1)
        self.assertTrue(record["kit"]["versao"].startswith("v9.9.9"), record["kit"])
        self.assertNotIn("rode:", result.stderr)

    def test_shows_the_apply_command_after_a_conflict_or_a_pending_merge(self):
        # O .gitignore do projeto fica como fusão pendente (código 3), e um arquivo do kit com outro
        # conteúdo, como conflito (código 1). Nos dois, o --aplicar copia os novos e grava o registro.
        cases = ((".gitignore", 3, "para aplicar o plano"), ("ai-tools-matrix.md", 1, "se o plano pede o --aplicar"))
        for name, code, phrase in cases:
            with self.subTest(name=name):
                (self.project / name).write_text("do projeto\n", encoding="utf-8")
                result = self.run_sh(str(self.project))
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(f"symbiote-ai: {phrase}, rode:\n  cd -- ", result.stderr)
        self.assertEqual(self.paste(result, self.home).returncode, 1)
        self.assertTrue((self.project / RECORD).is_file())
        self.assertEqual((self.project / "ai-tools-matrix.md").read_text(encoding="utf-8"), "do projeto\n")

    def test_with_an_older_kit_the_apply_command_depends_on_the_plan(self):
        # O código 1 também vem de um kit mais antigo ou de outro ramo que o do registro, ou de uma falha do Python.
        self.assertEqual(self.run_sh(str(self.project), "--aplicar", version="v9.9.10").returncode, 0)
        result = self.run_sh(str(self.project))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("o --aplicar também não grava nada", result.stdout)
        self.assertIn("symbiote-ai: se o plano pede o --aplicar, rode:\n  ", result.stderr)
        self.assertNotIn("para aplicar o plano", result.stderr)

    def test_an_old_apply_command_applies_the_commit_of_its_plan(self):
        # O roteiro da revisão: o plano com a trava, outro plano com outra versão no mesmo clone e o
        # comando do primeiro colado depois. As variáveis do git do shell de quem cola apontam para
        # outro clone, que fica como estava, e o GIT_COMMON_DIR e o GIT_OBJECT_DIRECTORY, para um
        # repositório vazio, sem o commit do plano: com qualquer um dos dois, o checkout falharia.
        first = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_COMMIT": self.commit1})
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.run_sh(str(self.project), version="v9.9.10").returncode, 0)
        other = self.tmp / "fora"
        self.clone_kit(other)
        empty = self.tmp / "vazio"
        git(self.tmp, "init", "-q", str(empty))
        values = (other / ".git", other, other / ".git" / "index", empty / ".git", empty / ".git" / "objects")
        applied = self.paste(first, self.home, extra=dict(zip(GIT_REDIRECT_VARS, map(str, values))))
        self.assertEqual(applied.returncode, 0, applied.stderr)
        # O checkout, com --quiet, não escreve nada, e o instalador só escreve na saída padrão.
        self.assertEqual(applied.stderr, "")
        record = json.loads((self.project / RECORD).read_text(encoding="utf-8"))
        self.assertEqual(record["kit"]["commit"], self.commit1)
        self.assertNotIn("Segunda versão", (self.project / "docs" / "aprendizados.md").read_text(encoding="utf-8"))
        self.assertEqual(git(other, "symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual(git(other, "status", "--porcelain"), "")

    def test_an_old_apply_command_stops_with_the_cause_when_the_kit_cannot_go_back(self):
        # Uma mudança local que o checkout sobrescreveria, ou o kit apagado: o git diz a causa, e o
        # instalador não roda. O kit apagado e clonado de novo tem o commit do plano e serve.
        first = self.run_sh(str(self.project))
        self.assertEqual(self.run_sh(str(self.project), version="v9.9.10").returncode, 0)
        (self.kit / "docs" / "aprendizados.md").write_text("mexido\n", encoding="utf-8")
        for cause in ("docs/aprendizados.md", str(self.kit / ".git")):
            with self.subTest(cause=cause):
                applied = self.paste(first, self.home)
                self.assertNotEqual(applied.returncode, 0)
                self.assertIn(cause, applied.stderr)
                self.assertEqual(list(self.project.iterdir()), [])
            shutil.rmtree(self.kit, ignore_errors=True)
        self.clone_kit(self.kit)
        self.assertEqual(self.paste(first, self.home).returncode, 0)
        record = json.loads((self.project / RECORD).read_text(encoding="utf-8"))
        self.assertEqual(record["kit"]["commit"], self.commit1)

    def test_an_old_apply_command_blocks_a_kit_file_that_was_deleted(self):
        # O AGENTS.md é igual nas duas versões: apagado do clone depois do plano, o checkout leva a
        # falta junto. O instalador o bloqueia com a causa e sai com 1, em vez de aplicar sem ele.
        first = self.run_sh(str(self.project))
        self.assertEqual(self.run_sh(str(self.project), version="v9.9.10").returncode, 0)
        (self.kit / "AGENTS.md").unlink()
        applied = self.paste(first, self.home)
        self.assertEqual(applied.returncode, 1, applied.stderr)
        self.assertIn("x AGENTS.md (não foi possível ler o arquivo do kit: ", applied.stdout)
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_passes_on_the_exit_code_of_the_installer(self):
        result = self.run_sh(str(self.tmp / "nao-existe"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Erro: ", result.stderr)
        self.assertNotIn("rode:", result.stderr)

    def test_git_stays_in_the_kit_folder(self):
        # Nem um GIT_DIR herdado nem um .git acima da pasta base levam o git para outro clone.
        other = self.tmp / "fora"
        self.clone_kit(other)
        self.clone_kit(self.kit)
        result = self.run_sh(str(self.project), version="v9.9.10", extra={"GIT_DIR": str(other / ".git")})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit2)
        # Base dentro do outro clone, com um kit/.git que o git não reconhece. O limite só vale com um
        # caminho absoluto, e a base relativa vira absoluta. Ele é uma lista separada por dois-pontos,
        # que partiria a base "a:b": ela é recusada.
        bases = ((str(other / "dados"), "origin"), ("fora/relativa", "origin"), (str(other / "a:b"), "dois-pontos"))
        for base, word in bases:
            with self.subTest(base=base):
                (self.tmp / base / "kit" / ".git").mkdir(parents=True)
                result = self.run_sh(str(self.project), base=False, extra={"SYMBIOTE_AI_HOME": base})
                self.assert_refused(result, word)
                self.assertEqual(git(other, "symbolic-ref", "HEAD"), "refs/heads/main")
                self.assertEqual(git(other, "status", "--porcelain"), "")

    def test_the_clone_keeps_its_own_objects(self):
        # Um GIT_ALTERNATE_OBJECT_DIRECTORIES vindo do ambiente não muda o clone: ele guarda todos os
        # próprios objetos. O endereço file:// passa pela busca do git, como um endereço de rede.
        mirror = self.tmp / "espelho.git"
        git(self.tmp, "clone", "--quiet", "--mirror", "--", self.repo, str(mirror))
        extra = {"SYMBIOTE_AI_REPO": Path(self.repo).as_uri(), "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(mirror / "objects")}
        result = self.run_sh(str(self.project), extra=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        check = subprocess.run(
            [GIT, "-C", str(self.kit), "fsck", "--connectivity-only"],
            capture_output=True,
            text=True,
            env={**env, **ISOLATED_GIT},
        )
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit1)

    def test_the_origin_check_reads_only_the_clone(self):
        # A configuração vinda do ambiente não muda a origin conferida: vale a da configuração do clone.
        self.clone_kit(self.kit)
        self.clone_kit(self.tmp / "outro")
        git(self.kit, "remote", "set-url", "origin", str(self.tmp / "outro"))
        config = self.tmp / "config-de-fora"
        config.write_text(f'[remote "origin"]\n\turl = {self.repo}\n', encoding="utf-8")
        cases = {
            "GIT_CONFIG": {"GIT_CONFIG": str(config)},
            "GIT_CONFIG_COUNT": {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "remote.origin.url", "GIT_CONFIG_VALUE_0": self.repo},
            "GIT_CONFIG_PARAMETERS": {"GIT_CONFIG_PARAMETERS": f"'remote.origin.url'='{self.repo}'"},
        }
        for name, extra in cases.items():
            with self.subTest(variavel=name):
                self.assert_refused(self.run_sh(str(self.project), extra=extra), "origin")

    def test_the_origin_check_does_not_read_global_or_system_config(self):
        # Um clone sem origin na própria configuração é recusado, mesmo com a origin esperada na
        # configuração global ou na de sistema.
        self.clone_kit(self.kit)
        git(self.kit, "config", "--unset", "remote.origin.url")
        config = self.tmp / "config-com-origin"
        config.write_text(f'[remote "origin"]\n\turl = {self.repo}\n', encoding="utf-8")
        cases = {
            "GIT_CONFIG_GLOBAL": {"GIT_CONFIG_GLOBAL": str(config)},
            "GIT_CONFIG_SYSTEM": {"GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_SYSTEM": str(config)},
        }
        for name, extra in cases.items():
            with self.subTest(variavel=name):
                self.assert_refused(self.run_sh(str(self.project), extra=extra), "origin")

    def test_git_config_in_the_environment_does_not_stop_a_clone_with_the_right_origin(self):
        # Com o GIT_CONFIG posto, o git config --local para com erro. O script tira a variável do ambiente, e
        # a conferência lê a origin da configuração do clone.
        self.clone_kit(self.kit)
        config = self.tmp / "config-de-fora"
        config.write_text("[symbiote]\n\tmarca = 1\n", encoding="utf-8")
        result = self.run_sh(str(self.project), extra={"GIT_CONFIG": str(config)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit1)

    def test_the_origin_check_reads_the_files_included_by_the_clone_config(self):
        # Um arquivo incluído pelo .git/config do clone faz parte da configuração do clone: com a seção
        # remote.origin movida para ele, a segunda execução confere a origin e troca de versão.
        self.assertEqual(self.run_sh(str(self.project)).returncode, 0)
        git(self.kit, "config", "--remove-section", "remote.origin")
        origin = f'[remote "origin"]\n\turl = {self.repo}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n'
        (self.kit / ".git" / "origin.config").write_text(origin, encoding="utf-8")
        git(self.kit, "config", "include.path", "origin.config")
        result = self.run_sh(str(self.project), version="v9.9.10")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit2)

    def test_the_fetch_uses_the_address_that_the_origin_check_accepted(self):
        # A busca vai ao endereço do SYMBIOTE_AI_REPO, o mesmo da conferência, e não aos outros endereços
        # da origin: um segundo endereço, na configuração global ou na do clone, não traz a tag a mais.
        address = Path(self.repo).as_uri()
        other = self.tmp / "outro.git"
        git(self.tmp, "clone", "--quiet", "--bare", "--", self.repo, str(other))
        git(other, *COMMITTER, "tag", "marca-de-fora", self.commit1)
        config = self.tmp / "config-global"
        config.write_text(f'[remote "origin"]\n\turl = {other.as_uri()}\n', encoding="utf-8")
        cases = {"global": {"GIT_CONFIG_GLOBAL": str(config)}, "do clone": {}}
        for name, extra in cases.items():
            with self.subTest(configuracao=name):
                shutil.rmtree(self.kit, ignore_errors=True)
                git(self.tmp, "clone", "--quiet", "--", address, str(self.kit))
                if not extra:
                    git(self.kit, "config", "remote.origin.url", other.as_uri())
                    git(self.kit, "config", "--add", "remote.origin.url", address)
                result = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_REPO": address, **extra})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(git(self.kit, "tag", "--list", "marca-de-fora"), "")

    def test_a_second_run_works_when_the_head_of_the_repository_points_to_a_missing_branch(self):
        # O HEAD do repositório aponta para um ramo que não existe, e o ramo e as tags do kit estão lá. A
        # primeira execução clona, e a segunda, com o clone que já existe, busca e troca de versão.
        mirror = self.tmp / "espelho.git"
        git(self.tmp, "init", "-q", "--bare", str(mirror))
        git(mirror, "symbolic-ref", "HEAD", "refs/heads/nao-existe")
        git(self.repo, "push", "-q", mirror.as_uri(), "main", "--tags")
        extra = {"SYMBIOTE_AI_REPO": mirror.as_uri()}
        for version, commit in (("v9.9.9", self.commit1), ("v9.9.10", self.commit2)):
            with self.subTest(versao=version):
                result = self.run_sh(str(self.project), version=version, extra=extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(git(self.kit, "rev-parse", "HEAD"), commit)

    def test_a_tag_in_the_clone_survives_the_fetch_prune_of_the_global_config(self):
        # O repositório deixou de ter a tag, e o clone ainda a tem: com o fetch.prune ligado na configuração
        # global do git, a busca não a apaga, e a versão continua valendo. O ramo que sumiu sai, como o prune pede.
        remote = self.tmp / "remoto.git"
        git(self.tmp, "clone", "--quiet", "--bare", "--", self.repo, str(remote))
        git(remote, "branch", "ramo-antigo", self.commit1)
        config = self.tmp / "config-global"
        config.write_text("[fetch]\n\tprune = true\n", encoding="utf-8")
        extra = {"SYMBIOTE_AI_REPO": str(remote), "GIT_CONFIG_GLOBAL": str(config)}
        self.assertEqual(self.run_sh(str(self.project), extra=extra).returncode, 0)
        self.assertNotEqual(git(self.kit, "branch", "--remotes", "--list", "origin/ramo-antigo"), "")
        git(remote, "tag", "-d", "v9.9.9")
        git(remote, "branch", "-D", "ramo-antigo")
        result = self.run_sh(str(self.project), extra=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit1)
        self.assertEqual(git(self.kit, "branch", "--remotes", "--list", "origin/ramo-antigo"), "")

    def config_hint(self, names):
        return (
            f"symbiote-ai: o script não usa a configuração do git passada por {names}. Ponha essa configuração "
            "na global do git, com git config --global.\n"
        )

    def insteadof_case(self):
        """Uma origem que só existe pelo insteadOf: o endereço que o script recebe e o insteadOf, por GIT_CONFIG_COUNT."""
        address = (self.tmp / "so-pelo-insteadof").as_uri()
        extra = {
            "SYMBIOTE_AI_REPO": address,
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": f"url.{Path(self.repo).as_uri()}.insteadOf",
            "GIT_CONFIG_VALUE_0": address,
            "GIT_CONFIG_KEY_1": "symbiote.marca",
            "GIT_CONFIG_VALUE_1": "valor-da-marca",
        }
        return address, extra

    def test_a_failed_clone_or_fetch_names_the_git_config_variables_without_their_values(self):
        # A configuração do git passada por variável de ambiente não vale no clone nem na busca. Quando
        # um dos dois falha, uma linha depois do erro diz os nomes das variáveis postas, nunca os valores.
        address, extra = self.insteadof_case()
        clone_error = f"{ERROR_PREFIX}não foi possível clonar {address}.\n"
        fetch_error = f"{ERROR_PREFIX}não foi possível buscar as versões em {address}. A causa está na mensagem do git, acima.\n"
        cases = {
            "GIT_CONFIG_COUNT": (extra, "GIT_CONFIG_COUNT"),
            "GIT_CONFIG_COUNT e GIT_CONFIG_PARAMETERS": (
                {**extra, "GIT_CONFIG_PARAMETERS": "'symbiote.outra'='valor-da-marca'"},
                "GIT_CONFIG_COUNT e GIT_CONFIG_PARAMETERS",
            ),
            "GIT_CONFIG_PARAMETERS": (
                {"SYMBIOTE_AI_REPO": address, "GIT_CONFIG_PARAMETERS": "'symbiote.outra'='valor-da-marca'"},
                "GIT_CONFIG_PARAMETERS",
            ),
            # O GIT_CONFIG sozinho só vale para o git config e não muda o clone nem a busca: a linha não aparece.
            "GIT_CONFIG": ({"SYMBIOTE_AI_REPO": address, "GIT_CONFIG": str(self.tmp / "valor-da-marca")}, None),
            # Um GIT_CONFIG_COUNT igual a 0 não passa configuração nenhuma: a linha também não aparece.
            "GIT_CONFIG_COUNT igual a 0": ({"SYMBIOTE_AI_REPO": address, "GIT_CONFIG_COUNT": "0"}, None),
        }
        for name, (env, names) in cases.items():
            with self.subTest(variaveis=name):
                result = self.run_sh(str(self.project), extra=env)
                self.assert_refused(result)
                hint = self.config_hint(names) if names else ""
                self.assertTrue(result.stderr.endswith(clone_error + hint), result.stderr)
                self.assertEqual("configuração do git passada por" in result.stderr, names is not None, result.stderr)
                for value in (self.repo, "valor-da-marca", "symbiote.marca", "symbiote.outra", "GIT_CONFIG_KEY", "GIT_CONFIG_VALUE"):
                    self.assertNotIn(value, result.stderr)
                self.assertFalse(self.kit.exists())
        # Na busca, num clone que já existe, com a origin nesse endereço.
        self.clone_kit(self.kit)
        git(self.kit, "remote", "set-url", "origin", address)
        result = self.run_sh(str(self.project), extra=extra)
        self.assert_refused(result)
        self.assertTrue(result.stderr.endswith(fetch_error + self.config_hint("GIT_CONFIG_COUNT")), result.stderr)
        self.assertNotIn("valor-da-marca", result.stderr)

    def test_the_insteadof_in_the_global_config_works(self):
        # A mensagem manda pôr a configuração na global do git: o mesmo insteadOf vale ali.
        address, _ = self.insteadof_case()
        config = self.tmp / "config-global"
        config.write_text(f'[url "{Path(self.repo).as_uri()}"]\n\tinsteadOf = {address}\n', encoding="utf-8")
        result = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_REPO": address, "GIT_CONFIG_GLOBAL": str(config)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit1)

    def test_a_failed_clone_without_git_config_variables_has_no_extra_line(self):
        address, _ = self.insteadof_case()
        result = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_REPO": address})
        self.assert_refused(result)
        self.assertTrue(result.stderr.endswith(f"\n{ERROR_PREFIX}não foi possível clonar {address}.\n"), result.stderr)
        self.assertNotIn("configuração do git passada por", result.stderr)

    def test_git_config_variables_add_no_line_when_the_clone_works(self):
        extra = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "symbiote.marca", "GIT_CONFIG_VALUE_0": "valor-da-marca"}
        extra["GIT_CONFIG_PARAMETERS"] = "'symbiote.outra'='x'"
        result = self.run_sh(str(self.project), extra=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("configuração do git passada por", result.stderr)
        self.assertNotIn("HTTPS_PROXY", result.stderr)

    def test_proxy_and_certificate_variables_reach_git(self):
        # O scripts/README.md cita o HTTPS_PROXY e o GIT_SSL_CAINFO como variáveis que continuam valendo num
        # endereço https://: o script e o instalador as passam ao git como vieram. O endereço local não usa
        # nenhuma das duas.
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        seen = self.tmp / "git-viu"
        script = f"#!/bin/sh\nprintf '%s|%s\\n' \"${{HTTPS_PROXY-}}\" \"${{GIT_SSL_CAINFO-}}\" >> '{seen}'\nexec '{GIT}' \"$@\"\n"
        (bin_dir / "git").write_text(script, encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        path = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        extra = {"HTTPS_PROXY": "http://127.0.0.1:9", "GIT_SSL_CAINFO": str(self.tmp / "ca.pem")}
        result = self.run_sh(str(self.project), path=path, extra=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = seen.read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(lines), 1)
        self.assertEqual(set(lines), {f"http://127.0.0.1:9|{self.tmp / 'ca.pem'}"})

    def test_git_config_from_the_environment_does_not_reach_the_checkout(self):
        # Um core.hooksPath vindo do ambiente não muda os ganchos do checkout do script nem os do
        # checkout do comando de aplicar.
        hooks = self.tmp / "ganchos"
        hooks.mkdir()
        marker = self.tmp / "gancho-rodou"
        (hooks / "post-checkout").write_text(f"#!/bin/sh\n: > '{marker}'\n", encoding="utf-8")
        (hooks / "post-checkout").chmod(0o755)
        cases = {
            "GIT_CONFIG_COUNT": {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": str(hooks)},
            "GIT_CONFIG_PARAMETERS": {"GIT_CONFIG_PARAMETERS": f"'core.hookspath'='{hooks}'"},
        }
        for name, extra in cases.items():
            with self.subTest(variavel=name):
                marker.unlink(missing_ok=True)
                result = self.run_sh(str(self.project), extra=extra)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(marker.exists(), "o checkout do script rodou o gancho")
                applied = self.paste(result, self.home, extra=extra)
                self.assertEqual(applied.returncode, 0, applied.stderr)
                self.assertFalse(marker.exists(), "o checkout do comando de aplicar rodou o gancho")

    def test_second_run_reuses_the_clone_and_switches_version(self):
        # Com o endereço relativo, a origin gravada pelo git ainda casa na segunda vez, mesmo
        # com outro nome padrão para o remoto na configuração global do git.
        config = self.tmp / "gitconfig"
        config.write_text("[clone]\n\tdefaultRemoteName = upstream\n", encoding="utf-8")
        relative = {"SYMBIOTE_AI_REPO": os.path.relpath(self.repo, self.tmp), "GIT_CONFIG_GLOBAL": str(config)}
        self.assertEqual(self.run_sh(str(self.project), extra=relative).returncode, 0)
        marker = self.kit / ".git" / "marca-do-teste"
        marker.write_text("mesmo clone\n", encoding="utf-8")
        git(self.kit, "tag", "-d", "v9.9.10")  # só a busca das tags a traz de volta
        result = self.run_sh(str(self.project), version="v9.9.10", extra=relative)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit2)
        self.assertTrue(marker.is_file())

    def test_refuses_a_version_outside_the_format(self):
        values = ("main", "v1.2.3 x", "v1.2.3;true", "1.2.3", "v1.2", "v1.2.3.4", "v1..2", "v1.2.")
        values += ("vv1.2.3", "v1.2.3-rc1", "HEAD", "v1.2.3\nv1.2.4", self.commit1)
        for value in values:
            with self.subTest(value=value):
                self.assert_refused(self.run_sh(str(self.project), version=value), "SYMBIOTE_AI_VERSION")
                self.assertFalse(self.base.exists(), "nada pode ser clonado")

    def test_refuses_an_empty_home_without_symbiote_ai_home(self):
        # Um XDG_DATA_HOME relativo não vale e não salva a falta do HOME.
        for value in (None, ""):
            for xdg in (None, "relativo"):
                with self.subTest(home=value, xdg=xdg):
                    result = self.run_sh(str(self.project), base=False, extra={"HOME": value, "XDG_DATA_HOME": xdg})
                    self.assert_refused(result, "HOME")

    def test_refuses_a_tag_that_does_not_exist(self):
        self.assert_refused(self.run_sh(str(self.project), version="v9.9.8"), "v9.9.8")

    def test_refuses_a_tag_moved_in_the_repository_and_says_why(self):
        remote = self.tmp / "remoto.git"
        git(self.tmp, "clone", "--quiet", "--bare", "--", self.repo, str(remote))
        moved = {"SYMBIOTE_AI_REPO": str(remote)}
        self.assertEqual(self.run_sh(str(self.project), extra=moved).returncode, 0)
        git(remote, *COMMITTER, "tag", "-f", "-a", "v9.9.9", "-m", "movida", self.commit2)
        # O git não troca a tag que o clone já tem, e a mensagem dele chega à pessoa.
        self.assert_refused(self.run_sh(str(self.project), version="v9.9.10", extra=moved), "clobber")

    def test_refuses_a_user_or_password_in_an_http_or_ftp_address(self):
        # O git receberia a credencial nos argumentos e a gravaria na origin do clone. A recusa vem
        # antes de qualquer chamada ao git, que aqui só deixa uma marca, e não mostra o endereço.
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        marker = self.tmp / "git-rodou"
        (bin_dir / "git").write_text(f"#!/bin/sh\n: > '{marker}'\nexit 1\n", encoding="utf-8")
        (bin_dir / "git").chmod(0o755)
        path = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        addresses = ("https://usuario:SEGREDO@127.0.0.1:9/kit.git", "http://usuario@127.0.0.1:9/kit.git")
        addresses += ("HTTPS://usuario:SEG@REDO@127.0.0.1:9/kit.git", "Ftp://fulano%40empresa:SEGREDO@127.0.0.1/kit.git")
        addresses += ("ftps://:SEGREDO@127.0.0.1:9?x", "hTTp://usuario:SEGREDO@127.0.0.1#x")
        # A forma <transporte>::<endereço> do git, com ou sem o esquema no endereço.
        addresses += ("http::http://usuario:SEGREDO@127.0.0.1:9/kit.git", "HTTPS::https://usuario@127.0.0.1:9/kit.git")
        addresses += ("ftps::usuario:SEGREDO@127.0.0.1:9/kit.git",)
        for address in addresses:
            with self.subTest(address=address):
                result = self.run_sh(str(self.project), path=path, extra={"SYMBIOTE_AI_REPO": address})
                self.assert_refused(result, "SYMBIOTE_AI_REPO", "credential helper")
                self.assertNotRegex(result.stderr, "usuario|fulano|SEG|REDO|127\\.0\\.0\\.1")
                self.assertFalse(marker.exists(), "o git não pode rodar")
                self.assertFalse(self.base.exists())

    def test_an_at_sign_outside_the_authority_or_an_ssh_user_is_not_a_credential(self):
        # A arroba no caminho, na consulta ou no fragmento passa, e o usuário do ssh, nas duas formas,
        # também. A porta local recusa a conexão, e o ssh de mentira só anota com o que foi chamado:
        # nada sai da máquina. Uma senha com ? ou # crus fica fora da autoridade e não é recusada, mas
        # nem as mensagens do script nem a do git a mostram.
        calls = self.tmp / "ssh-chamado"
        fake_ssh = self.tmp / "ssh-de-mentira"
        fake_ssh.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{calls}'\nexit 1\n", encoding="utf-8")
        fake_ssh.chmod(0o755)
        extra = {"GIT_SSH_COMMAND": str(fake_ssh), "GIT_SSH_VARIANT": "ssh", "GIT_TERMINAL_PROMPT": "0"}
        addresses = ("http://127.0.0.1:9/kit@x.git", "https://127.0.0.1:9/kit.git?x@y", "https://127.0.0.1:9/kit.git#x@y")
        addresses += ("http::http://127.0.0.1:9/kit@x.git",)
        addresses += ("https://usuario:SEG?REDO@127.0.0.1:9/kit.git", "https://usuario:SEG#REDO@127.0.0.1:9/kit.git")
        addresses += ("ssh://usuario@127.0.0.1:9/kit.git", "usuario@127.0.0.1:kit.git")
        for address in addresses:
            with self.subTest(address=address):
                result = self.run_sh(str(self.project), extra={**extra, "SYMBIOTE_AI_REPO": address})
                self.assert_refused(result, "não foi possível clonar")
                self.assertNotIn("credential helper", result.stderr)
                self.assertNotRegex(result.stderr, "SEG|REDO")
        called = calls.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len([line for line in called if "usuario@127.0.0.1" in line]), 2, called)

    def test_refuses_a_version_without_the_installer(self):
        # As versões antes da v0.4.0 não têm o scripts/install-kit.py.
        self.clone_kit(self.kit)
        git(self.kit, "rm", "-q", "scripts/install-kit.py")
        git(self.kit, *COMMITTER, "commit", "-q", "--no-verify", "-m", "sem instalador")
        git(self.kit, *COMMITTER, "tag", "v9.9.7")
        self.assert_refused(self.run_sh(str(self.project), version="v9.9.7"), "v0.4.0")

    def test_refuses_a_kit_folder_that_is_not_a_repository(self):
        self.kit.mkdir(parents=True)
        (self.kit / "nota.txt").write_text("minha\n", encoding="utf-8")
        self.assert_refused(self.run_sh(str(self.project)), str(self.kit))
        self.assertEqual(os.listdir(self.kit), ["nota.txt"])

    def test_refuses_a_different_origin(self):
        # A outra origin existe e tem as mesmas tags: só a conferência da origin a recusa.
        self.clone_kit(self.kit)
        self.clone_kit(self.tmp / "outro")
        git(self.kit, "remote", "set-url", "origin", str(self.tmp / "outro"))
        self.assert_refused(self.run_sh(str(self.project)), "origin")

    def test_refuses_a_clone_with_local_changes(self):
        self.clone_kit(self.kit)
        (self.kit / "README.md").write_text("mexido\n", encoding="utf-8")
        # Um clone interrompido antes do checkout também cai aqui: a saída é apagar a pasta.
        self.assert_refused(self.run_sh(str(self.project)), str(self.kit), "apague a pasta do kit")
        git(self.kit, "checkout", "--", "README.md")
        git(self.kit, "config", "status.showUntrackedFiles", "no")  # o arquivo novo aparece mesmo assim
        (self.kit / "rascunho.md").write_text("novo\n", encoding="utf-8")
        self.assert_refused(self.run_sh(str(self.project)), str(self.kit))
        self.assertTrue((self.kit / "rascunho.md").is_file())
        self.assertEqual(git(self.kit, "symbolic-ref", "HEAD"), "refs/heads/main")

    def test_python_ignores_a_module_hidden_in_the_kit_folder(self):
        # Um json.py que o .git/info/exclude esconde do status não toma o lugar do json do Python.
        self.clone_kit(self.kit)
        (self.kit / "scripts" / "json.py").write_text("raise SystemExit('json falso')\n", encoding="utf-8")
        (self.kit / ".git" / "info").mkdir(exist_ok=True)
        with open(self.kit / ".git" / "info" / "exclude", "a", encoding="utf-8") as handle:
            handle.write("scripts/json.py\n")
        result = self.run_sh(str(self.project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("python3 -I -B -- ", result.stderr)

    def test_refuses_a_kit_folder_or_a_kit_git_folder_that_is_a_symbolic_link(self):
        # O clone para onde o link aponta não recebe fetch nem checkout.
        real = self.tmp / "clone-de-verdade"
        self.clone_kit(real)
        self.base.mkdir()
        try:
            os.symlink(real, self.kit, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"links simbólicos indisponíveis: {exc}")
        self.assert_refused(self.run_sh(str(self.project)), "link simbólico")
        # Agora a pasta do kit é de verdade, com os arquivos do clone, e só o .git dela é um link.
        os.unlink(self.kit)
        shutil.copytree(real, self.kit, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        os.symlink(real / ".git", self.kit / ".git", target_is_directory=True)
        self.assert_refused(self.run_sh(str(self.project)), "não é um clone do kit")
        self.assertEqual(git(real, "symbolic-ref", "HEAD"), "refs/heads/main")

    def test_an_absolute_xdg_data_home_holds_the_kit(self):
        # Com ele, o HOME não é usado e pode estar vazio ou faltar.
        xdg = self.tmp / "xdg"
        for home in (str(self.home), "", None):
            with self.subTest(home=home):
                result = self.run_sh(str(self.project), base=False, extra={"XDG_DATA_HOME": str(xdg), "HOME": home})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(git(xdg / "symbiote-ai" / "kit", "rev-parse", "HEAD"), self.commit1)
        self.assertEqual(os.listdir(self.home), [])

    def test_refuses_a_commit_lock_that_does_not_match(self):
        # Um valor fora do formato é recusado antes de clonar; o commit errado, depois.
        for value in ("abc123", self.commit1.upper(), self.commit1 + "0", self.commit2):
            with self.subTest(value=value):
                result = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_COMMIT": value})
                self.assert_refused(result, "SYMBIOTE_AI_COMMIT")
                self.assertEqual(self.base.exists(), value == self.commit2)
        # O clone ficou como veio: nada do kit na tag foi posto no lugar.
        self.assertEqual(git(self.kit, "symbolic-ref", "HEAD"), "refs/heads/main")

    def test_refuses_letters_in_the_commit_lock_in_a_utf8_locale(self):
        # No sh do macOS, o bash 3.2, a faixa a-f de um idioma UTF-8 aceita B e é; a lista explícita, não.
        name = utf8_locale()
        if name is None:
            self.skipTest("a máquina não tem idioma UTF-8")
        for value in ("B" * 40, "é" * 40):
            extra = {"LC_ALL": name, "LANG": name, "SYMBIOTE_AI_COMMIT": value}
            self.assert_refused(self.run_sh(str(self.project), extra=extra), "SYMBIOTE_AI_COMMIT")
            self.assertFalse(self.base.exists(), f"nada pode ser clonado, com o idioma {name}")

    def test_a_commit_lock_that_matches_passes(self):
        result = self.run_sh(str(self.project), extra={"SYMBIOTE_AI_COMMIT": self.commit1})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(git(self.kit, "rev-parse", "HEAD"), self.commit1)

    def test_the_apply_command_works_for_odd_names_from_another_folder(self):
        # O comando colado em outra pasta vale para o projeto do plano, mesmo com o caminho relativo
        # ou com o "." de quando o script roda sem argumento, de dentro do projeto.
        self.base = self.tmp / "casa do kit"
        (self.tmp / "p2").mkdir()
        elsewhere = self.home / "outra"
        elsewhere.mkdir()
        # Espaço, aspas simples com um $( ) que o shell não pode rodar, nome com hífen depois de --,
        # e quebra de linha no fim, que um $(...) cortaria. Os dois primeiros rodam de dentro do projeto.
        odd = "a'$(touch colado)'b"
        cases = (("meu projeto", ()), (odd, (str(self.tmp / odd),)))
        cases += (("-proj", ("--", "-proj")), ("p2\n", (str(self.tmp / "p2\n"),)))
        for index, (name, args) in enumerate(cases):
            with self.subTest(name=name):
                project = self.tmp / name
                project.mkdir()
                result = self.run_sh(*args, cwd=project if index < 2 else self.tmp)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(list(project.iterdir()), [])
                applied = self.paste(result, elsewhere)
                self.assertEqual(applied.returncode, 0, applied.stderr)
                self.assertTrue((project / RECORD).is_file())
        self.assertFalse((self.tmp / "p2" / RECORD).exists())
        self.assertEqual(os.listdir(elsewhere), [])
        self.assertEqual(list(self.tmp.glob("**/colado")), [])

    def test_says_what_is_missing_without_git_or_python3(self):
        for missing, present in (("git", ("python3", PYTHON3)), ("python3", ("git", GIT))):
            with self.subTest(missing=missing):
                bin_dir = self.tmp / f"sem-{missing}"
                bin_dir.mkdir()
                os.symlink(present[1], bin_dir / present[0])
                result = self.run_sh(str(self.project), path=str(bin_dir))
                self.assert_refused(result, f"falta o {missing}")
                self.assertFalse(self.base.exists())


if __name__ == "__main__":
    unittest.main()
