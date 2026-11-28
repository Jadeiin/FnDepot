import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from argparse import Namespace
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from scripts import fpk


def release_for(app_name, tag):
    app = fpk.APPS[app_name]
    assets = []
    for template in app.assets.values():
        name = template.format(tag=tag, version=tag.removeprefix("v"))
        assets.append({
            "name": name,
            "state": "uploaded",
            "size": 10,
            "digest": "sha256:" + "a" * 64,
            "browser_download_url": f"https://github.com/{app.repo}/releases/download/{tag}/{quote(name, safe='')}",
        })
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": assets}


class UpstreamTests(unittest.TestCase):
    def test_load_apps_rejects_invalid_v2_categories(self):
        config = json.loads((fpk.ROOT / "apps/beszel-agent/app.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "beszel-agent" / "app.json"
            path.parent.mkdir()
            for categories in ("系统工具", [], ["devtools"], [["系统工具"]]):
                with self.subTest(categories=categories):
                    path.write_text(json.dumps({**config, "categories": categories}), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, r"FnDepot categor.*app\.json"):
                        fpk.load_apps(root)

    def test_added_application_supplies_its_own_architecture_and_asset_name(self):
        config = {
            "repo": "example/service",
            "package_id": "example",
            "display_name": "Example",
            "maintainer": "Example",
            "description": "Example native service",
            "port": 8000,
            "executable": "server",
            "assets": {"arm": "server-{tag}-aarch64.tar.gz"},
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "example"
            directory.mkdir()
            (directory / "app.json").write_text(json.dumps(config))
            apps = fpk.load_apps(root)

        with patch.dict(fpk.APPS, apps, clear=True):
            plan = fpk.resolve("example", release_for("example", "v1.2.3"))

        self.assertEqual(list(apps), ["example"])
        self.assertEqual(list(plan["assets"]), ["arm"])
        self.assertEqual(plan["assets"]["arm"]["name"], "server-v1.2.3-aarch64.tar.gz")
        self.assertEqual(plan["version"], "1.2.3")

    def test_kavita_revision_is_kept_in_release_and_ordered_in_manifest(self):
        plan = fpk.resolve("kavita", release_for("kavita", "v0.9.1.4"))
        self.assertEqual(plan["release_tag"], "kavita-v0.9.1.4-r3")
        self.assertEqual(plan["version"], "0.9.100403")
        self.assertEqual(plan["upstream_version"], "0.9.1.4")
        self.assertEqual(plan["assets"]["arm"]["name"], "kavita-linux-arm64.tar.gz")
        tags = ("v0.9.1", "v0.9.1.3", "v0.9.1.4", "v0.9.2", "v0.10.0")
        mapped = [tuple(map(int, fpk.versions("kavita", tag)[1].split("."))) for tag in tags]
        self.assertEqual(mapped, sorted(set(mapped)))
        builds = [("v0.9.1.4", revision) for revision in range(4)] + [("v0.9.1.5", 1)]
        mapped = [tuple(map(int, fpk.versions("kavita", tag, revision)[1].split("."))) for tag, revision in builds]
        self.assertEqual(mapped, sorted(set(mapped)))

    def test_slskd_version_and_asset_name(self):
        plan = fpk.resolve("slskd", release_for("slskd", "0.26.2"))
        self.assertEqual(plan["version"], "0.26.202")
        self.assertEqual(plan["release_tag"], "slskd-v0.26.2-r2")
        self.assertEqual(plan["assets"]["x86"]["name"], "slskd-0.26.2-linux-x64.zip")

    def test_pt_tools_uses_architecture_specific_linux_archives(self):
        plan = fpk.resolve("pt-tools", release_for("pt-tools", "v1.1.2"))
        self.assertEqual(plan["version"], "1.1.2")
        self.assertEqual(plan["release_tag"], "pt-tools-v1.1.2")
        self.assertEqual(plan["assets"]["x86"]["name"], "pt-tools-linux-amd64.tar.gz")
        self.assertEqual(plan["assets"]["arm"]["name"], "pt-tools-linux-arm64.tar.gz")

    def test_release_without_verified_assets_is_rejected(self):
        release = release_for("slskd", "0.26.2")
        release["assets"][0]["digest"] = None
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            fpk.resolve("slskd", release)


class PackageTests(unittest.TestCase):
    def test_stump_build_verifies_and_bundles_pdfium(self):
        app = fpk.APPS["stump"]
        release = release_for("stump", "v0.1.14")
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            upstream = directory / app.assets["arm"]
            elf = b"\x7fELF\x02\x01" + bytes(12) + (183).to_bytes(2, "little")
            with zipfile.ZipFile(upstream, "w") as archive:
                archive.writestr("stump_server", elf)
                archive.writestr("client/index.html", "<title>Stump</title>")
            next(asset for asset in release["assets"] if asset["name"] == upstream.name).update(
                size=upstream.stat().st_size, digest=f"sha256:{fpk.sha256(upstream)}",
            )

            runtime = directory / app.runtime_assets["arm"]["name"]
            with tarfile.open(runtime, "w:gz") as archive:
                for name in ("lib/libpdfium.so", "LICENSE"):
                    item = tarfile.TarInfo(name)
                    item.size = len(elf)
                    archive.addfile(item, io.BytesIO(elf))
            pinned = {**app.runtime_assets["arm"], "size": runtime.stat().st_size, "sha256": fpk.sha256(runtime)}
            config = replace(app, runtime_assets={**app.runtime_assets, "arm": pinned})
            args = Namespace(plan=directory / "plan.json", arch="arm", out=directory / "out",
                             asset_dir=directory, community=True, key=None, cert=None)
            with patch.dict(fpk.APPS, {"stump": config}), redirect_stdout(io.StringIO()):
                args.plan.write_text(json.dumps(fpk.resolve("stump", release)), encoding="utf-8")
                fpk.build(args)
                runtime.write_bytes(bytes(pinned["size"]))
                with self.assertRaisesRegex(ValueError, r"SHA-256 mismatch: pdfium-linux-arm64\.tgz"):
                    fpk.build(args)

            with tarfile.open(args.out / "stump_0.1.14-r1_arm.fpk", "r:gz") as archive:
                with tarfile.open(fileobj=archive.extractfile("app.tgz"), mode="r:gz") as payload:
                    names = payload.getnames()
                    self.assertIn("payload/client/index.html", names)
                    self.assertIn("payload/runtime/lib/libpdfium.so", names)
                    self.assertIn("payload/runtime/LICENSE", names)
                    self.assertIn("LICENSE", names)
                    self.assertIn(pinned["sha256"], payload.extractfile("UPSTREAM.txt").read().decode())

    def test_slskd_payload_is_accessible_to_the_package_user(self):
        plan = fpk.resolve("slskd", release_for("slskd", "0.26.2"))
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            upstream = directory / "slskd-0.26.2-linux-arm64.zip"
            elf = b"\x7fELF\x02\x01" + bytes(12) + (183).to_bytes(2, "little")
            with zipfile.ZipFile(upstream, "w") as archive:
                archive.writestr("slskd", elf)

            output = directory / "package"
            fpk.create_package(plan, "arm", output, upstream)
            self.assertEqual((output / "app/payload").stat().st_mode & 0o777, 0o755)

    def test_headless_agent_package_keeps_wizards_without_a_desktop_url(self):
        plan = fpk.resolve("beszel-agent", release_for("beszel-agent", "v0.21.2"))
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            upstream = directory / plan["assets"]["x86"]["name"]
            elf = b"\x7fELF\x02\x01" + bytes(12) + (62).to_bytes(2, "little")
            with tarfile.open(upstream, "w:gz") as archive:
                binary = tarfile.TarInfo("beszel-agent")
                binary.size = len(elf)
                archive.addfile(binary, io.BytesIO(elf))

            output = directory / "package"
            fpk.create_package(plan, "x86", output, upstream)
            package = directory / "beszel-agent.fpk"
            fpk.build_community_package(output, package)
            fpk.verify_package(package, plan, "x86")
            with tarfile.open(package, "r:gz") as archive:
                manifest = archive.extractfile("manifest").read().decode()
                self.assertIn("checkport=false\n", manifest)
                for field in ("desktop_uidir", "desktop_applaunchname", "service_port"):
                    self.assertNotIn(f"{field}=", manifest)
                self.assertEqual(json.load(archive.extractfile("wizard/install")),
                                 json.load(archive.extractfile("wizard/config")))
                uninstall = json.load(archive.extractfile("wizard/uninstall"))[0]["items"][0]
                self.assertEqual(uninstall["field"], "wizard_data_action")
                self.assertEqual(uninstall["initValue"], "keep")
                self.assertEqual([option["value"] for option in uninstall["options"]], ["keep", "delete"])
                self.assertEqual(archive.extractfile("cmd/uninstall_callback").read(),
                                 (fpk.ROOT / "packaging/uninstall_callback").read_bytes())
                with tarfile.open(fileobj=archive.extractfile("app.tgz"), mode="r|gz") as payload:
                    self.assertNotIn("ui/config", payload.getnames())

    def test_kavita_archive_contains_a_directory_and_executable_with_same_name(self):
        plan = fpk.resolve("kavita", release_for("kavita", "v0.9.1.4"))
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            upstream = directory / "kavita-linux-arm64.tar.gz"
            elf = b"\x7fELF\x02\x01" + bytes(12) + (183).to_bytes(2, "little")
            with tarfile.open(upstream, "w:gz") as archive:
                root = tarfile.TarInfo("Kavita/")
                root.type = tarfile.DIRTYPE
                root.mode = 0o755
                archive.addfile(root)
                binary = tarfile.TarInfo("Kavita/Kavita")
                binary.size = len(elf)
                archive.addfile(binary, io.BytesIO(elf))

            output = directory / "package"
            fpk.create_package(plan, "arm", output, upstream)
            self.assertEqual((output / "app/payload/Kavita").read_bytes(), elf)
            self.assertIn("appname=Kavita\n", (output / "manifest").read_text())
            self.assertEqual(json.loads((output / "config/privilege").read_text()), {
                "defaults": {"run-as": "package"},
                "username": "Kavita",
                "groupname": "Kavita",
            })
            package = directory / "Kavita.fpk"
            fpk.build_community_package(output, package)
            fpk.verify_package(package, plan, "arm")
            with tarfile.open(package, "r:gz") as archive:
                with tarfile.open(fileobj=archive.extractfile("app.tgz"), mode="r|gz") as payload:
                    self.assertIn("payload/Kavita", payload.getnames())

    def test_kavita_launch_secures_pid_file_and_handles_a_restricted_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary).resolve()
            target = fixture / "target"
            payload = target / "payload"
            data = fixture / "data"
            runtime = fixture / "tmp"
            tools = fixture / "bin"
            for directory in (payload / "config", data / "config", tools):
                directory.mkdir(parents=True)
            (payload / "Kavita").touch(mode=0o755)
            config = data / "config" / "appsettings.json"
            config.write_text('{"Port":5000}\n')
            shutil.copyfile(fpk.ROOT / "apps/kavita/service.sh", target / "service.sh")

            (tools / "start-stop-daemon").write_text(
                '#!/bin/sh\n'
                'pid_file="$TRIM_PKGTMP/service.pid"\n'
                'case "$1" in\n'
                '    --status)\n'
                '        test -f "$TRIM_PKGTMP/started" || exit 3\n'
                '        if [ -n "$(find "$pid_file" -perm -0002)" ]; then\n'
                '            echo "start-stop-daemon: matching on world-writable pidfile is insecure" >&2\n'
                '            exit 2\n'
                '        fi ;;\n'
                '    --start)\n'
                '        uname -s > "$TRIM_PKGTMP/uname" || exit 127\n'
                '        if [ ! -f "$pid_file" ]; then\n'
                '            touch "$pid_file" && chmod 666 "$pid_file" || exit 1\n'
                '        fi\n'
                '        printf "1234\\n" > "$pid_file"\n'
                '        printf "%s\\n" "$@" > "$TRIM_PKGTMP/started" ;;\n'
                'esac\n'
            )
            for name in ("flock", "sleep"):
                (tools / name).write_text("#!/bin/sh\nexit 0\n")
            for executable in tools.iterdir():
                executable.chmod(0o755)
            for name in ("mkdir", "rm", "ln", "find", "touch", "chmod"):
                (tools / name).symlink_to(shutil.which(name))

            env = {**os.environ, "PATH": str(tools),
                   "TRIM_APPDEST": str(target), "TRIM_PKGVAR": str(data), "TRIM_PKGTMP": str(runtime)}
            result = subprocess.run(
                ["/bin/sh", fpk.ROOT / "packaging/main", "start"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((runtime / "service.pid").stat().st_mode & 0o777, 0o600)
            self.assertEqual((runtime / "uname").read_text().strip(), os.uname().sysname)
            launch = (runtime / "started").read_text().splitlines()
            self.assertEqual(launch[launch.index("--chdir") + 1], str(runtime / "kavita-runtime"))
            link = runtime / "kavita-runtime" / "config"
            self.assertEqual(link.resolve(), data / "config")
            self.assertEqual(config.read_text(), '{"Port":5000}\n')


class PtToolsTests(unittest.TestCase):
    def run_callback(self, script, **fields):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        tools = root / "bin"
        tools.mkdir()
        flock = tools / "flock"
        flock.write_text("#!/bin/sh\nexit 0\n")
        flock.chmod(0o755)
        env = {
            **os.environ,
            "PATH": os.pathsep.join((str(tools), os.environ.get("PATH", os.defpath))),
            "TRIM_PKGETC": str(root / "etc"),
            "TRIM_PKGTMP": str(root / "tmp"),
            "TRIM_PKGVAR": str(root / "var"),
            **fields,
        }
        result = subprocess.run(
            ["/bin/sh", fpk.ROOT / f"apps/pt-tools/cmd/{script}"],
            env=env, capture_output=True, text=True,
        )
        return root, result

    def test_install_callback_validates_and_saves_the_admin_password(self):
        for fields, message in (
            ({"wizard_admin_password": "short"}, "至少需要 8 个字符"),
            ({"wizard_admin_password": "longenough", "wizard_admin_password_confirm": "different"}, "不一致"),
            ({"wizard_admin_password": " leading-space", "wizard_admin_password_confirm": " leading-space"}, "首尾"),
        ):
            with self.subTest(fields=fields):
                root, result = self.run_callback("install_callback", **fields)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertFalse((root / "etc/credentials").exists())

        root, result = self.run_callback(
            "install_callback", wizard_admin_password="s3cret-pass", wizard_admin_password_confirm="s3cret-pass",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        credentials = root / "etc/credentials"
        self.assertEqual(credentials.read_text(), "s3cret-pass\n")
        self.assertEqual(credentials.stat().st_mode & 0o777, 0o600)

    def test_both_password_callbacks_reject_whitespace_pt_tools_would_trim(self):
        for callback in ("install_callback", "config_callback"):
            for password in ("\t" * 8, "\u00a0" * 8, "longenough\u3000"):
                with self.subTest(callback=callback, password=repr(password)):
                    root, result = self.run_callback(
                        callback, wizard_reset_admin="true",
                        wizard_admin_password=password, wizard_admin_password_confirm=password,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("首尾不能包含空白字符", result.stderr)
                    self.assertFalse((root / "etc/credentials").exists())
                    self.assertFalse((root / "etc/reset_admin").exists())

    def test_config_callback_resets_the_password_only_when_enabled(self):
        root, result = self.run_callback("config_callback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((root / "etc/credentials").exists())
        self.assertFalse((root / "etc/reset_admin").exists())

        root, result = self.run_callback(
            "config_callback", wizard_reset_admin="true",
            wizard_admin_password="short", wizard_admin_password_confirm="short",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("至少需要 8 个字符", result.stderr)
        self.assertFalse((root / "etc/credentials").exists())

        root, result = self.run_callback(
            "config_callback", wizard_reset_admin="true",
            wizard_admin_password="new-secret", wizard_admin_password_confirm="new-secret",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((root / "etc/credentials").read_text(), "new-secret\n")
        self.assertTrue((root / "etc/reset_admin").is_file())

    def test_service_points_home_at_the_reusable_data_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload = root / "payload"
            (payload / "payload").mkdir(parents=True)
            (payload / "payload/pt-tools").touch(mode=0o755)
            data = root / "data"
            etc = root / "etc"
            tmp = root / "tmp"
            for directory in (data, etc, tmp):
                directory.mkdir()
            (etc / "credentials").write_text("s3cret-pass\n")
            marker = etc / "reset_admin"
            marker.touch()
            service_log = data / "service.log"
            confirmation = '2026-11-29T10:00:00.000+08:00\tINFO\tadmin_reset\t{"user": "admin"}\n'
            service_log.write_text(confirmation)
            shutil.copyfile(fpk.ROOT / "apps/pt-tools/service.sh", payload / "service.sh")
            harness = root / "start.sh"
            harness.write_text(
                '#!/bin/sh\n'
                'set -eu\n'
                'payload="$TRIM_APPDEST/payload"\n'
                'log_file="$TRIM_PKGVAR/service.log"\n'
                '. "$TRIM_APPDEST/service.sh"\n'
                'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
                'sleep() { :; }\n'
                'running() { [ "$TEST_RUNNING" = "true" ]; }\n'
                'launch() {\n'
                '    printf "%s\\n" "$HOME" "$PT_ADMIN_USER" "$PT_ADMIN_PASS" "${PT_ADMIN_RESET:-}" "$@" > "$TRIM_PKGTMP/launch"\n'
                '    if [ -n "$TEST_RESET_EVENT" ]; then\n'
                '        printf "%s\\t%s\\t%s\\t%s\\n" "2026-11-29T10:01:00.000+08:00" INFO "$TEST_RESET_EVENT" \'{"user": "admin"}\' >> "$log_file"\n'
                '    fi\n'
                '}\n'
                'start_service\n'
            )

            env = {**os.environ, "TRIM_APPDEST": str(payload), "TRIM_PKGVAR": str(data),
                   "TRIM_PKGETC": str(etc), "TRIM_PKGTMP": str(tmp), "TRIM_SERVICE_PORT": "18080"}

            def start(reset_event="", running=True):
                result = subprocess.run(
                    ["/bin/sh", harness], capture_output=True, text=True,
                    env={**env, "TEST_RESET_EVENT": reset_event, "TEST_RUNNING": str(running).lower()},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return (tmp / "launch").read_text().splitlines()

            self.assertEqual(start(running=False), [
                str(data / "home"), "admin", "s3cret-pass", "1",
                "web", "--host", "0.0.0.0", "--port", "18080",
            ])
            self.assertTrue(marker.exists())
            self.assertEqual(start("admin_reset_failed")[3], "1")
            self.assertTrue(marker.exists())
            self.assertEqual(start("admin_reset")[3], "1")
            self.assertFalse(marker.exists())

            marker.touch()
            self.assertEqual(start()[3], "1")
            self.assertTrue(marker.exists())
            with service_log.open("a") as log:
                log.write(confirmation)
            self.assertEqual(start()[3], "")
            self.assertFalse(marker.exists())

            link = data / "home/.pt-tools"
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.resolve(), (data / "data").resolve())


class SlskdTests(unittest.TestCase):
    def test_install_validates_web_credentials_against_upstream_rules(self):
        fields = {
            "slskd_web_user": "web-user",
            "slskd_web_password": " " + "💡" * 126 + "a ",
            "slskd_soulseek_user": "soulseek-user",
            "slskd_soulseek_password": " external password ",
        }
        callback = fpk.ROOT / "apps/slskd/cmd/install_callback"
        with tempfile.TemporaryDirectory() as temporary:
            env = {**os.environ, "TRIM_PKGETC": temporary, **fields}
            credentials = Path(temporary) / "credentials"
            for field, value in (("slskd_web_user", "\u00a0\t"), ("slskd_web_password", "💡" * 128)):
                with self.subTest(field=field):
                    result = subprocess.run(
                        ["/bin/sh", callback], env={**env, field: value}, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Web 用户名和密码须包含非空白字符", result.stderr)
                    self.assertFalse(credentials.exists())
            result = subprocess.run(["/bin/sh", callback], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(credentials.read_text().splitlines(), list(fields.values()))


class UninstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "vol1" / "@appdata" / "Kavita"
        self.data.mkdir(parents=True)
        self.data_link = self.root / "var"
        self.data_link.symlink_to(self.data, target_is_directory=True)
        self.database = self.data / ".database"
        self.database.write_text("saved state")

    def uninstall(self, **fields):
        env = {"PATH": os.defpath, "TRIM_APPNAME": "Kavita", "TRIM_APP_STATUS": "UNINSTALL",
               "TRIM_PKGVAR": str(self.data_link), **fields}
        return subprocess.run(
            ["/bin/sh", fpk.ROOT / "packaging/uninstall_callback"],
            cwd=self.root, env=env, capture_output=True, text=True,
        )

    def test_missing_or_non_delete_choice_preserves_data(self):
        for fields in ({}, {"wizard_data_action": "keep"}, {"wizard_data_action": "unexpected"},
                       {"wizard_data_action": "delete", "TRIM_APP_STATUS": "UPGRADE"}):
            with self.subTest(fields=fields):
                result = self.uninstall(**fields)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.database.read_text(), "saved state")

    def test_delete_clears_data_without_following_links_to_shared_files(self):
        library = self.root / "books"
        library.mkdir()
        book = library / "book.epub"
        book.touch()
        (self.data / "library").symlink_to(library, target_is_directory=True)
        (self.data / "cache").mkdir()
        (self.data / "cache" / "cover").touch()

        for _ in range(2):
            result = self.uninstall(wizard_data_action="delete")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(self.data.iterdir()), [])
            self.assertTrue(book.is_file())

    def test_delete_rejects_a_symlink_to_another_apps_data(self):
        other = self.data.with_name("stump")
        other.mkdir()
        protected = other / "stump.db"
        protected.touch()
        self.data_link.unlink()
        self.data_link.symlink_to(other, target_is_directory=True)
        log = self.root / "uninstall.log"

        result = self.uninstall(wizard_data_action="delete", TRIM_TEMP_LOGFILE=str(log))

        self.assertEqual(result.returncode, 1)
        self.assertTrue(protected.is_file())
        self.assertIn("应用数据目录与当前应用不匹配", log.read_text())


if __name__ == "__main__":
    unittest.main()
