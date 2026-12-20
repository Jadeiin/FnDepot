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
    def test_bundled_fnpack_supports_linux_arm64(self):
        self.assertEqual(fpk.FNPACK_DOWNLOADS[("Linux", "aarch64")], (
            "linux-arm", "443a8020576e415f753f1e9ef672ab168b00c9de8530f50d25fd8707797190ce",
        ))

    def test_load_apps_rejects_invalid_v2_categories(self):
        config = json.loads((fpk.ROOT / "apps/beszel-agent/app.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "beszel-agent" / "app.json"
            path.parent.mkdir()
            for categories in ("系统工具", [], ["devtools"]):
                with self.subTest(categories=categories):
                    path.write_text(json.dumps({**config, "categories": categories}), encoding="utf-8")
                    with self.assertRaises(ValueError):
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

    def test_kavita_maps_four_part_version_and_per_version_revisions_reset_on_upgrade(self):
        plan = fpk.resolve("kavita", release_for("kavita", "v0.9.1.4"))
        self.assertEqual(plan["release_tag"], "kavita-v0.9.1.4")
        self.assertEqual(plan["version"], "0.9.1004")
        self.assertEqual(plan["upstream_version"], "0.9.1.4")
        self.assertEqual(plan["assets"]["arm"]["name"], "kavita-linux-arm64.tar.gz")

        with_rev = replace(fpk.APPS["kavita"], revisions={"0.9.1.4": 2})
        with patch.dict(fpk.APPS, {"kavita": with_rev}):
            fixed = fpk.resolve("kavita", release_for("kavita", "v0.9.1.4"))
            upgraded = fpk.resolve("kavita", release_for("kavita", "v0.9.1.5"))
        self.assertEqual((fixed["release_tag"], fixed["version"]), ("kavita-v0.9.1.4-2", "0.9.1004-2"))
        self.assertEqual((upgraded["release_tag"], upgraded["version"]), ("kavita-v0.9.1.5", "0.9.1005"))

    def test_stump_per_version_revision_uses_native_hyphen_and_auto_resets(self):
        with_rev = replace(fpk.APPS["stump"], revisions={"0.1.16": 1})
        with patch.dict(fpk.APPS, {"stump": with_rev}):
            fixed = fpk.resolve("stump", release_for("stump", "v0.1.16"))
            upgraded = fpk.resolve("stump", release_for("stump", "v0.1.17"))
        self.assertEqual((fixed["release_tag"], fixed["version"]), ("stump-v0.1.16-1", "0.1.16-1"))
        self.assertEqual((upgraded["release_tag"], upgraded["version"]), ("stump-v0.1.17", "0.1.17"))

    def test_slskd_and_pt_tools_resolve_clean_versions(self):
        slskd = fpk.resolve("slskd", release_for("slskd", "0.26.2"))
        self.assertEqual((slskd["version"], slskd["release_tag"]), ("0.26.2-1", "slskd-v0.26.2-1"))
        self.assertEqual(slskd["assets"]["x86"]["name"], "slskd-0.26.2-linux-x64.zip")

        slskd_next = fpk.resolve("slskd", release_for("slskd", "0.26.3"))
        self.assertEqual((slskd_next["version"], slskd_next["release_tag"]), ("0.26.3", "slskd-v0.26.3"))

        pt = fpk.resolve("pt-tools", release_for("pt-tools", "v1.4.0"))
        self.assertEqual((pt["version"], pt["release_tag"]), ("1.4.0", "pt-tools-v1.4.0"))
        self.assertEqual(pt["assets"]["x86"]["name"], "pt-tools-linux-amd64.tar.gz")
        self.assertEqual(pt["assets"]["arm"]["name"], "pt-tools-linux-arm64.tar.gz")

    def test_release_without_verified_assets_is_rejected(self):
        release = release_for("slskd", "0.26.2")
        release["assets"][0]["digest"] = None
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            fpk.resolve("slskd", release)


class PackageTests(unittest.TestCase):
    def test_stump_build_verifies_and_bundles_pdfium(self):
        app = fpk.APPS["stump"]
        release = release_for("stump", "v0.1.16")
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
            plan_file = directory / "plan.json"
            args = Namespace(
                target=str(plan_file), tag=None, arch="arm", out=directory / "out",
                asset_dir=directory, fnpack=None, key=None, cert=None,
            )
            with patch.dict(fpk.APPS, {"stump": config}), redirect_stdout(io.StringIO()):
                plan_file.write_text(json.dumps(fpk.resolve("stump", release)), encoding="utf-8")
                fpk.build(args)
                runtime.write_bytes(bytes(pinned["size"]))
                with self.assertRaisesRegex(ValueError, r"SHA-256 mismatch: pdfium-linux-arm64\.tgz"):
                    fpk.build(args)

            with tarfile.open(args.out / "stump_0.1.16_arm.fpk", "r:gz") as archive:
                with tarfile.open(fileobj=archive.extractfile("app.tgz"), mode="r:gz") as payload:
                    names = payload.getnames()
                    self.assertIn("payload/client/index.html", names)
                    self.assertIn("payload/runtime/lib/libpdfium.so", names)
                    self.assertIn("payload/runtime/LICENSE", names)
                    self.assertIn("LICENSE", names)
                    self.assertIn(pinned["sha256"], payload.extractfile("UPSTREAM.txt").read().decode())

    def test_build_accepts_app_name_directly(self):
        release = release_for("beszel-agent", "v0.21.2")
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            elf = b"\x7fELF\x02\x01" + bytes(12) + (62).to_bytes(2, "little")
            upstream = directory / "beszel-agent_linux_amd64.tar.gz"
            with tarfile.open(upstream, "w:gz") as archive:
                binary = tarfile.TarInfo("beszel-agent")
                binary.size = len(elf)
                archive.addfile(binary, io.BytesIO(elf))
            next(asset for asset in release["assets"] if asset["name"] == upstream.name).update(
                size=upstream.stat().st_size, digest=f"sha256:{fpk.sha256(upstream)}",
            )
            args = Namespace(
                target="beszel-agent", tag="v0.21.2", arch="x86", out=directory / "out",
                asset_dir=directory, fnpack=None, key=None, cert=None,
            )
            with patch.object(fpk, "release_metadata", return_value=release), redirect_stdout(io.StringIO()):
                fpk.build(args)
            self.assertTrue((args.out / "beszel-agent_0.21.2-1_x86.fpk").is_file())
            self.assertTrue((args.out / "SHA256SUMS").is_file())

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
            with self.assertRaisesRegex(ValueError, r"Missing META-INF/signature\.json"):
                fpk.verify_package(package, plan, "x86", signed=True)
            with tarfile.open(package, "r:gz") as archive:
                manifest = archive.extractfile("manifest").read().decode()
                self.assertIn("checkport=false\n", manifest)
                self.assertIn("distributor=Jadeiin\n", manifest)
                self.assertIn("os_min_version=1.1.3100\n", manifest)
                self.assertIn("changelog=同步上游 v0.21.2，打包修订 1\n", manifest)
                for field in ("desktop_uidir", "desktop_applaunchname", "service_port"):
                    self.assertNotIn(f"{field}=", manifest)
                install_wizard = json.load(archive.extractfile("wizard/install"))
                self.assertEqual(install_wizard, json.load(archive.extractfile("wizard/config")))
                ssh_net = next(item for item in install_wizard[0]["items"] if item["field"] == "beszel_ssh_network")
                self.assertEqual(ssh_net["initValue"], "ipv4")
                self.assertEqual([option["value"] for option in ssh_net["options"]], ["ipv4", "dual"])
                uninstall = json.load(archive.extractfile("wizard/uninstall"))[0]["items"][0]
                self.assertEqual(uninstall["field"], "wizard_data_action")
                self.assertEqual(uninstall["initValue"], "keep")
                self.assertEqual([option["value"] for option in uninstall["options"]], ["keep", "delete"])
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
            self.assertEqual((runtime / "kavita-runtime" / "config").resolve(), data / "config")

    def test_kavita_v092_fresh_install_initializes_ipv4_config_and_skips_template_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = root / "target"
            payload = target / "payload"
            data, runtime = root / "data", root / "tmp"
            for directory in (payload, data, runtime):
                directory.mkdir(parents=True)
            (payload / "Kavita").touch(mode=0o755)
            (payload / "kepubify").touch(mode=0o755)
            (payload / "appsettings-init.json").write_text(json.dumps({
                "TokenKey": "super secret unguessable key",
                "Port": 5000,
                "IpAddresses": "",
                "KepubifyPath": "",
            }, indent=2) + "\n", encoding="utf-8")
            shutil.copyfile(fpk.ROOT / "apps/kavita/service.sh", target / "service.sh")
            harness = root / "start.sh"
            harness.write_text(
                '#!/bin/sh\n'
                'set -eu\n'
                'payload="$TRIM_APPDEST/payload"\n'
                'binary="$payload/Kavita"\n'
                '. "$TRIM_APPDEST/service.sh"\n'
                'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
                'launch() { printf "%s\\n" "$PWD" "${DOTNET_RUNNING_IN_CONTAINER:-}" '
                '"${LSIO_FIRST_PARTY:-}" "${DOTNET_EnableDiagnostics:-}" > "$TRIM_PKGTMP/launch"; }\n'
                'start_service\n'
            )

            env = {
                **os.environ,
                "TRIM_APPDEST": str(target),
                "TRIM_PKGVAR": str(data),
                "TRIM_PKGTMP": str(runtime),
                "DOTNET_RUNNING_IN_CONTAINER": "true",
                "LSIO_FIRST_PARTY": "true",
            }
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

            cfg_file = data / "config" / "appsettings.json"
            self.assertTrue(cfg_file.is_file() and not cfg_file.is_symlink())
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertEqual(cfg["IpAddresses"], "0.0.0.0")
            self.assertEqual(cfg["Port"], 5000)

            rt = runtime / "kavita-runtime"
            self.assertFalse((rt / "appsettings-init.json").exists())
            self.assertTrue((rt / "kepubify").is_symlink())
            self.assertEqual((rt / "config").resolve(), data / "config")
            self.assertEqual((runtime / "launch").read_text().splitlines(), [str(rt), "", "", "0"])

            # Existing custom IpAddresses must be preserved, while default dual-stack is normalized.
            cfg_file.write_text('{"Port": 5000, "IpAddresses": "127.0.0.1"}\n', encoding="utf-8")
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(cfg_file.read_text(encoding="utf-8"))["IpAddresses"], "127.0.0.1")

            cfg_file.write_text('{"Port": 5000, "IpAddresses": "0.0.0.0,::"}\n', encoding="utf-8")
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(cfg_file.read_text(encoding="utf-8"))["IpAddresses"], "0.0.0.0")


class BeszelAgentTests(unittest.TestCase):
    def run_service(self, **fields):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        target = root / "target"
        (target / "payload").mkdir(parents=True)
        (target / "payload/beszel-agent").touch(mode=0o755)
        data, tmp = root / "data", root / "tmp"
        data.mkdir()
        tmp.mkdir()
        shutil.copyfile(fpk.ROOT / "apps/beszel-agent/service.sh", target / "service.sh")
        harness = root / "start.sh"
        harness.write_text(
            '#!/bin/sh\n'
            'set -eu\n'
            'payload="$TRIM_APPDEST/payload"\n'
            'binary="$payload/beszel-agent"\n'
            '. "$TRIM_APPDEST/service.sh"\n'
            'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
            'launch() {\n'
            '    printf "DISABLE_SSH=%s\\nLISTEN=%s\\nNETWORK=%s\\nDATA_DIR=%s\\n" \\\n'
            '        "${BESZEL_AGENT_DISABLE_SSH:-}" "${BESZEL_AGENT_LISTEN:-}" \\\n'
            '        "${BESZEL_AGENT_NETWORK:-}" "${BESZEL_AGENT_DATA_DIR:-}" > "$TRIM_PKGTMP/launch"\n'
            '}\n'
            'start_service\n'
        )
        env = {
            **os.environ,
            "TRIM_APPDEST": str(target),
            "TRIM_PKGVAR": str(data),
            "TRIM_PKGTMP": str(tmp),
            "beszel_public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAItest",
            **fields,
        }
        result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
        launched = {}
        if (tmp / "launch").is_file():
            launched = dict(line.split("=", 1) for line in (tmp / "launch").read_text().splitlines())
        return result, launched

    def test_websocket_only_disables_ssh_and_clears_listener_vars(self):
        result, launched = self.run_service(
            beszel_hub_url="https://hub.example.com",
            beszel_token="tok-123",
            BESZEL_AGENT_LISTEN="45876",
            BESZEL_AGENT_NETWORK="tcp",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(launched["DISABLE_SSH"], "true")
        self.assertEqual(launched["LISTEN"], "")
        self.assertEqual(launched["NETWORK"], "")

    def test_ssh_defaults_to_ipv4_only_and_supports_explicit_ipv6_opt_in(self):
        result, launched = self.run_service(beszel_listen_port="45876")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(launched["DISABLE_SSH"], "false")
        self.assertEqual(launched["LISTEN"], "0.0.0.0:45876")
        self.assertEqual(launched["NETWORK"], "tcp4")

        result, launched = self.run_service(beszel_listen_port="45876", beszel_ssh_network="dual")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(launched["DISABLE_SSH"], "false")
        self.assertEqual(launched["LISTEN"], ":45876")
        self.assertEqual(launched["NETWORK"], "tcp")

        result, _ = self.run_service(beszel_listen_port="45876", beszel_ssh_network="bogus")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SSH 监听协议选项无效", result.stderr)


class PtToolsTests(unittest.TestCase):
    def run_callback(self, script, **fields):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        env = {
            **os.environ,
            "TRIM_PKGETC": str(root / "etc"),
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
            ({"wizard_admin_password": "longenough ", "wizard_admin_password_confirm": "longenough "}, "首尾"),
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

    def test_service_sets_home_and_admin_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload = root / "payload"
            (payload / "payload").mkdir(parents=True)
            (payload / "payload/pt-tools").touch(mode=0o755)
            data, etc, tmp = root / "data", root / "etc", root / "tmp"
            for directory in (data, etc, tmp):
                directory.mkdir()
            (etc / "credentials").write_text("s3cret-pass\n")
            shutil.copyfile(fpk.ROOT / "apps/pt-tools/service.sh", payload / "service.sh")
            harness = root / "start.sh"
            harness.write_text(
                '#!/bin/sh\n'
                'set -eu\n'
                'payload="$TRIM_APPDEST/payload"\n'
                'binary="$payload/pt-tools"\n'
                '. "$TRIM_APPDEST/service.sh"\n'
                'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
                'launch() { printf "%s\\n" "$HOME" "$PT_ADMIN_USER" "$PT_ADMIN_PASS" "$@" > "$TRIM_PKGTMP/launch"; }\n'
                'start_service\n'
            )

            env = {**os.environ, "TRIM_APPDEST": str(payload), "TRIM_PKGVAR": str(data),
                   "TRIM_PKGETC": str(etc), "TRIM_PKGTMP": str(tmp), "TRIM_SERVICE_PORT": "18080"}
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((tmp / "launch").read_text().splitlines(), [
                str(data / "home"), "admin", "s3cret-pass",
                "web", "--host", "0.0.0.0", "--port", "18080",
            ])
            link = data / "home/.pt-tools"
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.resolve(), (data / "data").resolve())


class SlskdTests(unittest.TestCase):
    def test_install_validates_and_saves_credentials(self):
        fields = {
            "slskd_web_user": "web-user",
            "slskd_web_password": "web-password",
            "slskd_soulseek_user": "soulseek-user",
            "slskd_soulseek_password": "external password",
        }
        callback = fpk.ROOT / "apps/slskd/cmd/install_callback"
        with tempfile.TemporaryDirectory() as temporary:
            env = {**os.environ, "TRIM_PKGETC": temporary, **fields}
            credentials = Path(temporary) / "credentials"
            for field, value, message in (
                ("slskd_web_user", " \t ", "空白字符"),
                ("slskd_web_password", "a" * 256, "255"),
                ("slskd_soulseek_user", "bad\nline", "换行"),
            ):
                with self.subTest(field=field):
                    result = subprocess.run(
                        ["/bin/sh", callback], env={**env, field: value}, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)
                    self.assertFalse(credentials.exists())

            result = subprocess.run(["/bin/sh", callback], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(credentials.read_text().splitlines(), list(fields.values()))

    def test_service_configures_writable_dotnet_bundle_and_ipv4_http_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = root / "target"
            (target / "payload").mkdir(parents=True)
            (target / "payload/slskd").touch(mode=0o755)
            data, etc, tmp = root / "data", root / "etc", root / "tmp"
            for directory in (data, etc, tmp):
                directory.mkdir()
            (etc / "credentials").write_text("web-user\nweb-pass\nslsk-user\nslsk-pass\n")
            shutil.copyfile(fpk.ROOT / "apps/slskd/service.sh", target / "service.sh")
            harness = root / "start.sh"
            harness.write_text(
                '#!/bin/sh\n'
                'set -eu\n'
                'payload="$TRIM_APPDEST/payload"\n'
                'binary="$payload/slskd"\n'
                '. "$TRIM_APPDEST/service.sh"\n'
                'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
                'launch() {\n'
                '    printf "%s\\n" "$DOTNET_BUNDLE_EXTRACT_BASE_DIR" "$HOME" "$TMPDIR" '
                '"$DOTNET_EnableDiagnostics" "$SLSKD_USERNAME" "$SLSKD_SLSK_USERNAME" "$@" > "$TRIM_PKGTMP/launch"\n'
                '}\n'
                'start_service\n'
            )
            env = {
                **os.environ,
                "TRIM_APPDEST": str(target),
                "TRIM_PKGVAR": str(data),
                "TRIM_PKGETC": str(etc),
                "TRIM_PKGTMP": str(tmp),
                "TRIM_SERVICE_PORT": "5030",
            }
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            bundle_dir = data / ".dotnet-bundle"
            self.assertTrue(bundle_dir.is_dir())
            self.assertEqual(bundle_dir.stat().st_mode & 0o777, 0o700)
            self.assertEqual((tmp / "launch").read_text().splitlines(), [
                str(bundle_dir), str(data / "home"), str(data / "tmp"), "0",
                "web-user", "slsk-user",
                "--app-dir", str(data),
                "--http-port", "5030",
                "--http-ip-address", "0.0.0.0",
                "--no-https",
            ])


class NutWebGuiTests(unittest.TestCase):
    def run_callback(self, script, **fields):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        values = {
            "nutwebgui_upsd_address": "127.0.0.1",
            "nutwebgui_upsd_port": "3493",
            "nutwebgui_admin_user": "admin",
            "nutwebgui_admin_password": "s3cret-pass",
            "nutwebgui_admin_password_confirm": "s3cret-pass",
            **fields,
        }
        env = {**os.environ, "TRIM_PKGETC": str(root / "etc"), **values}
        result = subprocess.run(
            ["/bin/sh", fpk.ROOT / f"apps/nut-webgui/cmd/{script}"],
            env=env, capture_output=True, text=True,
        )
        return root, result

    def test_install_callback_validates_and_saves_credentials_and_users(self):
        for fields, message in (
            ({"nutwebgui_upsd_address": "127.0.0.1 "}, "NUT 服务器地址"),
            ({"nutwebgui_upsd_port": "70000"}, "1 到 65535"),
            ({"nutwebgui_upsd_user": "monuser"}, "同时填写 NUT 密码"),
            ({"nutwebgui_upsd_password": "secret"}, "同时填写 NUT 用户名"),
            ({"nutwebgui_admin_user": "bad user"}, "管理员用户名"),
            ({"nutwebgui_admin_password": "short", "nutwebgui_admin_password_confirm": "short"}, "至少需要 8 个字符"),
            ({"nutwebgui_admin_password": "s3cret-pass", "nutwebgui_admin_password_confirm": "other-pass"}, "不一致"),
            ({"nutwebgui_admin_password": 's3cret"pass', "nutwebgui_admin_password_confirm": 's3cret"pass'}, "双引号"),
        ):
            with self.subTest(fields=fields):
                root, result = self.run_callback("install_callback", **fields)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertFalse((root / "etc/credentials").exists())

        root, result = self.run_callback("install_callback")
        self.assertEqual(result.returncode, 0, result.stderr)
        credentials = root / "etc/credentials"
        users = root / "etc/users.toml"
        self.assertEqual(credentials.read_text().splitlines(), ["127.0.0.1", "3493", "", ""])
        self.assertEqual(users.read_text(), '["admin"]\npassword = "s3cret-pass"\n')
        self.assertEqual(credentials.stat().st_mode & 0o777, 0o600)
        self.assertEqual(users.stat().st_mode & 0o777, 0o600)

    def test_config_callback_preserves_nut_control_permissions(self):
        root, result = self.run_callback(
            "config_callback", nutwebgui_upsd_user="monuser", nutwebgui_upsd_password="secret",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (root / "etc/credentials").read_text().splitlines(),
            ["127.0.0.1", "3493", "monuser", "secret"],
        )
        self.assertEqual(
            (root / "etc/users.toml").read_text(),
            '["admin"]\npassword = "s3cret-pass"\npermissions = ["setvar", "instcmd", "fsd"]\n',
        )

    def test_resolve_and_package_static_musl_binaries(self):
        plan = fpk.resolve("nut-webgui", release_for("nut-webgui", "v0.11.0"))
        self.assertEqual((plan["version"], plan["release_tag"]), ("0.11.0", "nut-webgui-v0.11.0"))
        self.assertEqual(plan["assets"]["x86"]["name"], "nut_webgui_0.11.0_x86-64-musl.tar.gz")
        self.assertEqual(plan["assets"]["arm"]["name"], "nut_webgui_0.11.0_aarch64-musl.tar.gz")

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            upstream = directory / plan["assets"]["x86"]["name"]
            elf = b"\x7fELF\x02\x01" + bytes(12) + (62).to_bytes(2, "little")
            with tarfile.open(upstream, "w:gz") as archive:
                root = tarfile.TarInfo("nut_webgui_0.11.0_x86-64-musl/")
                root.type = tarfile.DIRTYPE
                root.mode = 0o755
                archive.addfile(root)
                for name, data in (
                    ("nut_webgui_0.11.0_x86-64-musl/nut_webgui", elf),
                    ("nut_webgui_0.11.0_x86-64-musl/LICENSE", b"Apache-2.0\n"),
                    ("nut_webgui_0.11.0_x86-64-musl/service/openrc/nut_webgui", b"#!/bin/sh\n"),
                ):
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    member.mode = 0o755
                    archive.addfile(member, io.BytesIO(data))

            output = directory / "package"
            fpk.create_package(plan, "x86", output, upstream)
            self.assertEqual((output / "app/payload/nut_webgui").read_bytes(), elf)
            self.assertTrue((output / "app/payload/LICENSE").is_file())
            manifest = (output / "manifest").read_text()
            self.assertIn("appname=nut-webgui\n", manifest)
            self.assertIn("service_port=9000\n", manifest)
            self.assertIn("checkport=true\n", manifest)
            package = directory / "nut-webgui.fpk"
            fpk.build_community_package(output, package)
            fpk.verify_package(package, plan, "x86")
            with tarfile.open(package, "r:gz") as archive:
                self.assertEqual(
                    json.load(archive.extractfile("wizard/install")),
                    json.load(archive.extractfile("wizard/config")),
                )

    def test_service_uses_ipv4_auth_and_persistent_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = root / "target"
            (target / "payload").mkdir(parents=True)
            (target / "payload/nut_webgui").touch(mode=0o755)
            data, etc, tmp = root / "data", root / "etc", root / "tmp"
            for directory in (data, etc, tmp):
                directory.mkdir()
            (etc / "credentials").write_text("127.0.0.1\n3493\nmonuser\nsecret\n")
            (etc / "users.toml").write_text('["admin"]\npassword = "s3cret-pass"\n')
            shutil.copyfile(fpk.ROOT / "apps/nut-webgui/service.sh", target / "service.sh")
            harness = root / "start.sh"
            harness.write_text(
                '#!/bin/sh\n'
                'set -eu\n'
                'payload="$TRIM_APPDEST/payload"\n'
                'binary="$payload/nut_webgui"\n'
                '. "$TRIM_APPDEST/service.sh"\n'
                'fail() { printf "%s\\n" "$1" >&2; exit 1; }\n'
                'launch() {\n'
                '    printf "%s\\n" "$NUTWG__UPSD__ADDRESS" "$NUTWG__UPSD__PORT" \\\n'
                '        "${NUTWG__UPSD__USERNAME:-}" "${NUTWG__UPSD__PASSWORD:-}" "$@" > "$TRIM_PKGTMP/launch"\n'
                '}\n'
                'start_service\n'
            )
            env = {
                **os.environ,
                "TRIM_APPDEST": str(target),
                "TRIM_PKGVAR": str(data),
                "TRIM_PKGETC": str(etc),
                "TRIM_PKGTMP": str(tmp),
                "TRIM_SERVICE_PORT": "9000",
            }
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            key_file = data / "server.key"
            self.assertTrue(key_file.is_file())
            self.assertEqual(key_file.stat().st_mode & 0o777, 0o600)
            self.assertRegex(key_file.read_text(), r"^[0-9a-f]{64}$")
            self.assertEqual((tmp / "launch").read_text().splitlines(), [
                "127.0.0.1", "3493", "monuser", "secret",
                "--listen", "0.0.0.0", "--port", "9000",
                "--with-auth", str(etc / "users.toml"),
                "--allow-env",
                "--server-key-file", str(key_file),
            ])

            key = key_file.read_text()
            (etc / "credentials").write_text("127.0.0.1\n3493\n\n\n")
            result = subprocess.run(["/bin/sh", harness], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(key_file.read_text(), key)
            self.assertEqual((tmp / "launch").read_text().splitlines()[:4], ["127.0.0.1", "3493", "", ""])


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
