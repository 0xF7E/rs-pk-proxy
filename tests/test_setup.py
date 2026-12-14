"""Portable setup, discovery and font staging. No system font installation."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("proxy_setup", ROOT / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
runtime = setup.runtime


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Pokémon Proxy"
        self.root.mkdir()
        for patch in (mock.patch.object(runtime, "CONFIG", self.root / "settings.json"),
                      mock.patch.dict(os.environ, {"PHOTOCRAFT_CLI": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def exe(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        path.chmod(0o755)
        return str(path)

    def test_windows_installation_and_gui_path_select_sibling(self):
        folder = self.root / "Programs/ArtCraft/PhotoCraft"
        gui = self.exe(folder / "PhotoCraft.exe")
        with self.assertRaises(ValueError):
            runtime.resolve_cli(gui)
        cli = self.exe(folder / "photocraft-cli.exe")
        for value in (gui, f'"{gui}"', folder, cli):
            self.assertEqual(runtime.resolve_cli(value), cli)
        with mock.patch.object(sys, "platform", "win32"), mock.patch("shutil.which", return_value=None), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}):
            self.assertEqual(runtime.photocraft_path(), cli)

    def test_explicit_and_environment_override_pin(self):
        pinned, env, explicit = [self.exe(self.root / f"{n}.exe") for n in ("saved", "env", "flag")]
        runtime.CONFIG.write_text(json.dumps({"photocraft": pinned}), encoding="utf-8")
        self.assertEqual(runtime.photocraft_path(), pinned)
        with mock.patch.dict(os.environ, {"PHOTOCRAFT_CLI": env}):
            self.assertEqual(runtime.photocraft_path(), env)
            self.assertEqual(runtime.photocraft_path(explicit), explicit)
        runtime.CONFIG.write_text('{"photocraft":"missing/path"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "setup.py"):
            runtime.photocraft_path()

    def test_invalid_probe_never_replaces_pin(self):
        runtime.CONFIG.write_text("{}", encoding="utf-8")
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "{}", "")):
            with self.assertRaisesRegex(ValueError, "headless"):
                setup.configure("wrong.exe", None)
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("serve", 30)):
            with self.assertRaisesRegex(ValueError, "30 seconds"):
                setup.configure("unresponsive.exe", None)
        with mock.patch.object(setup, "probe", return_value=["GillSans"]):
            with self.assertRaisesRegex(ValueError, "GillSans"):
                setup.configure("wrong.exe", None)
        self.assertEqual(runtime.CONFIG.read_text(encoding="utf-8"), "{}")

    def test_interactive_default_and_save(self):
        exe = self.exe(self.root / "pin.exe")
        with mock.patch.dict(os.environ, {"PHOTOCRAFT_CLI": exe}), \
                mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch("builtins.input", return_value=""):
            self.assertEqual(setup.choose_cli(None), exe)
        with mock.patch.object(setup, "probe", return_value=[]), \
                mock.patch.object(runtime, "find_fonts", return_value=runtime.METRICS):
            setup.configure(exe, self.root)
        self.assertEqual(runtime.settings(), {"photocraft": exe, "font_dir": str(self.root)})

    def test_font_search_uses_face_names_not_collection_order(self):
        (self.root / "mixed.ttc").touch()
        def font(path, size, index):
            if index == 3:
                raise OSError()
            obj = mock.Mock()
            obj.getname.return_value = [("Futura-Bold", "Regular"), ("Gill Sans", "Italic"),
                                        ("Gill Sans", "Regular")][index]
            return obj
        with mock.patch("PIL.ImageFont.truetype", side_effect=font):
            fonts = runtime.find_fonts([self.root])
        self.assertEqual([fonts[k][1] for k in ("regular", "italic", "holon")], [2, 1, 0])

    def test_local_font_staging_is_scoped_to_child(self):
        for platform, var, tail in (("win32", "LOCALAPPDATA", "Microsoft/Windows/Fonts"),
                                    ("linux", "XDG_DATA_HOME", "fonts"),
                                    ("darwin", "HOME", "Library/Fonts")):
            with self.subTest(platform=platform), mock.patch.object(sys, "platform", platform), \
                    mock.patch.dict(os.environ, {var: str(self.root / "empty")}), \
                    mock.patch.object(Path, "symlink_to", side_effect=PermissionError()):
                work = self.root / platform
                env = runtime.font_environment(work, None)
                self.assertEqual(os.environ[var], str(self.root / "empty"))
                files = list((Path(env[var]) / tail).glob("*.ttf"))
                self.assertTrue({p.read_bytes() for p in (ROOT / "assets/fonts").glob("*.ttf")}
                                <= {p.read_bytes() for p in files})

    def test_font_download_requires_consent(self):
        for interactive, answer, flag in [(True, "n", None), (True, "no", None),
                                          (False, "", None), (True, "yes", False)]:
            with self.subTest(interactive=interactive, answer=answer, flag=flag), \
                    mock.patch.object(sys.stdin, "isatty", return_value=interactive), \
                    mock.patch("builtins.input", return_value=answer) as prompt, \
                    mock.patch.object(setup, "probe", return_value=["GillSans"]), \
                    mock.patch.object(setup, "download_fonts") as fetch:
                with self.assertRaisesRegex(ValueError, "GillSans"):
                    setup.configure("cli", None, flag)
                self.assertEqual(prompt.called, interactive and flag is None)
                fetch.assert_not_called()

    def test_opt_in_only_requests_compatible_missing_faces_and_rechecks(self):
        for flag, answer in ((None, ""), (None, "yes"), (True, "")):
            with mock.patch.object(sys.stdin, "isatty", return_value=True), \
                    mock.patch("builtins.input", return_value=answer), \
                    mock.patch.object(setup, "probe", side_effect=[
                        ["GillSans", "Futura-Bold", "FrutigerLTStd-Black"], ["Futura-Bold"]]), \
                    mock.patch.object(setup, "download_fonts") as fetch:
                with self.assertRaisesRegex(ValueError, "Futura-Bold"):
                    setup.configure("cli", None, flag)
                fetch.assert_called_once_with(["GillSans", "Futura-Bold", "FrutigerLTStd-Black"])
                self.assertFalse(runtime.CONFIG.exists())

    def test_bad_font_download_never_gets_extracted(self):
        from io import BytesIO
        with mock.patch.object(runtime, "ROOT", self.root), \
                mock.patch("shutil.which", return_value="bsdtar"), \
                mock.patch("subprocess.check_output", return_value="bsdtar"), \
                mock.patch.object(setup, "urlopen", return_value=BytesIO(b"wrong")), \
                mock.patch("subprocess.run") as extract:
            with self.assertRaisesRegex(ValueError, "checksum"):
                setup.download_fonts(["GillSans"])
            extract.assert_not_called()
            self.assertEqual(list((self.root / "fonts").iterdir()), [])

    def test_pack_covers_all_required_faces(self):
        from proxy_photocraft import GUIDE_FONT_FACES
        self.assertEqual(set(setup.PACK_FACES), set().union(*GUIDE_FONT_FACES.values()))

    def test_pack_keeps_opentype_extension_and_preserves_existing_files(self):
        from io import BytesIO
        with mock.patch.object(runtime, "ROOT", self.root), \
                mock.patch("shutil.which", return_value="bsdtar"), \
                mock.patch("subprocess.check_output", return_value="bsdtar"), \
                mock.patch.object(setup, "urlopen", return_value=BytesIO(b"archive")), \
                mock.patch.object(setup, "PACK_SHA256", setup.hashlib.sha256(b"archive").hexdigest()), \
                mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"face")):
            folder = self.root / "fonts"
            folder.mkdir()
            (folder / "Futura-Bold.ttf").write_bytes(b"existing")
            setup.download_fonts(["FrutigerLTStd-Black", "Futura-Bold"])
            self.assertEqual((folder / "FrutigerLTStd-Black.otf").read_bytes(), b"face")
            self.assertEqual((folder / "Futura-Bold.ttf").read_bytes(), b"existing")
