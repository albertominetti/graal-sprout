#!/usr/bin/env python3
"""Generate a new Java + Spring Boot + GraalVM native-image project from template/.

Copies the template tree, substitutes __TOKENS__, applies conditional blocks
(lines between @@WITH_DB:START@@ / @@WITH_DB:END@@ and @@WITH_RENDER:START@@ /
@@WITH_RENDER:END@@), selects the Docker/CI/Render variants, and renames the
dummy Java package / META-INF native-image directories to the requested
coordinates. Fails if any token is left unsubstituted.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOKEN_RE = re.compile(r"__[A-Z][A-Z0-9_]*__")
# Markers may be prefixed by comment syntax (e.g. " *@@WITH_DB:START@@" inside
# a javadoc); any line containing a marker is treated as a marker line.
BLOCK_START_RE = re.compile(r"@@([A-Z_]+):START@@")
BLOCK_END_RE = re.compile(r"@@([A-Z_]+):END@@")

DUMMY_PACKAGE_DIR = Path("com/example/graalsprout")
DUMMY_META_DIR = Path("com.example/graal-sprout-app")

# Native heap (MiB), Tomcat connections, JDBC connections.
MEMORY_PROFILES = {
    "micro": (96, 64, 3),
    "balanced": (128, 256, 5),
    "performance": (512, 1024, 15),
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Scaffold a Spring Boot project that builds JVM and GraalVM native images."
    )
    p.add_argument("--name", "--artifact-id", dest="artifact_id", required=True,
                   help="Artifact id / project directory name, kebab-case (e.g. shop-api)")
    p.add_argument("--group-id", default="com.example",
                   help="Maven groupId (default: com.example)")
    p.add_argument("--class-prefix",
                   help="PascalCase class prefix derived from --name by default (e.g. ShopApi)")
    p.add_argument("--port", type=int, default=8080, help="Default server port (default: 8080)")
    p.add_argument("--spring-boot-version", default="4.2.0",
                   help="Spring Boot parent version (default: 4.2.0)")
    p.add_argument("--java-version", default="25",
                   help="Java / GraalVM Community version (default: 25)")
    p.add_argument("--output", help="Output directory (default: ./<artifact-id>)")
    p.add_argument("--memory-profile", choices=MEMORY_PROFILES, default="balanced",
                   help="Native heap and connection limits (default: balanced)")
    p.add_argument("--with-db", action="store_true",
                   help="Add PostgreSQL JDBC + Liquibase and a sample changelog")
    p.add_argument("--render", choices=["docker", "image", "none"], default="docker",
                   help="Render blueprint: build Dockerfile.native on Render (docker), "
                        "pull a prebuilt GHCR image (image), or none (default: docker)")
    p.add_argument("--native-ci", choices=["docker", "ghcr", "none"], default="docker",
                   help="Native CI: build Dockerfile.native and smoke-test it (docker), "
                        "compile with setup-graalvm and push to GHCR (ghcr), or none (default: docker)")
    p.add_argument("--github-owner",
                   help="GitHub owner used in GHCR image paths (default: `gh api user`, "
                        "falling back to albertominetti)")
    p.add_argument("--region", default="frankfurt", help="Render region (default: frankfurt)")
    p.add_argument("--service-name", help="Render service name (default: artifact id)")
    p.add_argument("--force", action="store_true", help="Overwrite a non-empty output directory")
    return p.parse_args(argv)


def default_owner() -> str:
    try:
        out = subprocess.run(
            ["gh", "api", "user", "--jq", ".login"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        login = out.stdout.strip()
        if login:
            return login
    except Exception:
        pass
    return "albertominetti"


def class_prefix_for(artifact_id: str) -> str:
    parts = [seg for seg in re.split(r"[^A-Za-z0-9]+", artifact_id) if seg]
    return "".join(seg[:1].upper() + seg[1:] for seg in parts)


def move_tree(src: Path, dst: Path) -> None:
    """Move a directory tree onto dst, merging if dst exists.

    Staging through a temp dir handles overlapping paths (dst inside src,
    src inside dst, or src == dst) that a plain shutil.move cannot.
    """
    if src.resolve() == dst.resolve():
        return
    with tempfile.TemporaryDirectory() as td:
        staged = Path(td) / "tree"
        shutil.copytree(src, staged)
        shutil.rmtree(src)
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copytree(staged, dst, dirs_exist_ok=True)


def apply_blocks(text: str, flags: dict[str, bool]) -> str:
    out: list[str] = []
    active: str | None = None
    for line in text.splitlines():
        m_start = BLOCK_START_RE.search(line)
        m_end = BLOCK_END_RE.search(line)
        if m_start:
            active = m_start.group(1)
            continue
        if m_end:
            active = None
            continue
        if active and not flags.get(active, False):
            continue
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def main(argv: list[str]) -> int:
    args = parse_args(argv)

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", args.artifact_id):
        print(f"error: --name must be kebab-case [a-z0-9-], got: {args.artifact_id}", file=sys.stderr)
        return 2
    if not (1 <= args.port <= 65535):
        print(f"error: --port out of range: {args.port}", file=sys.stderr)
        return 2
    if args.render == "image" and args.native_ci != "ghcr":
        print("error: --render image requires --native-ci ghcr "
              "(Render pulls the prebuilt GHCR native image)", file=sys.stderr)
        return 2

    class_prefix = args.class_prefix or class_prefix_for(args.artifact_id)
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", class_prefix):
        print(f"error: class prefix must be PascalCase, got: {class_prefix}", file=sys.stderr)
        return 2

    package = args.group_id.lower().replace("-", "")
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*", package):
        print(f"error: --group-id does not form a valid Java package: {args.group_id}", file=sys.stderr)
        return 2

    owner = args.github_owner or default_owner()

    template_dir = Path(__file__).resolve().parent.parent / "template"
    out = Path(args.output or args.artifact_id).resolve()
    if out.exists() and any(out.iterdir()) and not args.force:
        print(f"error: output directory is not empty: {out} (use --force)", file=sys.stderr)
        return 2
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(template_dir, out)

    flags = {
        "MICRO": args.memory_profile == "micro",
        "WITH_DB": args.with_db,
        "WITH_RENDER": args.render != "none",
        "WITH_NATIVE_DOCKER": args.native_ci != "ghcr",
        "WITH_NATIVE_GHCR": args.native_ci == "ghcr",
    }

    # --- Variant selection -------------------------------------------------
    ghcr_dockerfile = out / "Dockerfile.native.ghcr"
    workflows = out / ".github/workflows"
    if args.native_ci == "ghcr":
        ghcr_dockerfile.replace(out / "Dockerfile.native")  # runtime-only variant
        (workflows / "native-image.ghcr.yml").replace(workflows / "native-image.yml")
        (workflows / "native.yml").unlink()
    else:
        ghcr_dockerfile.unlink()
        (workflows / "native-image.ghcr.yml").unlink()
        if args.native_ci == "none":
            (workflows / "native.yml").unlink()

    if args.render == "docker":
        (out / "render.docker.yaml").replace(out / "render.yaml")
        (out / "render.image.yaml").unlink()
    elif args.render == "image":
        (out / "render.image.yaml").replace(out / "render.yaml")
        (out / "render.docker.yaml").unlink()
    else:
        (out / "render.docker.yaml").unlink()
        (out / "render.image.yaml").unlink()

    if not args.with_db:
        db_dir = out / "src/main/resources/db"
        if db_dir.exists():
            shutil.rmtree(db_dir)

    # --- Rename dummy package and META-INF/native-image directories ----------
    package_path = Path(*package.split("."))
    for base in (out / "src/main/java", out / "src/test/java"):
        dummy = base / DUMMY_PACKAGE_DIR
        if dummy.exists():
            move_tree(dummy, base / package_path)
            # Prune now-empty dummy parents (com/example) when the new package differs.
            for parent in (base / "com/example", base / "com"):
                if parent != base and parent.exists() and not any(parent.iterdir()):
                    parent.rmdir()

    meta_dummy = out / "src/main/resources/META-INF/native-image" / DUMMY_META_DIR
    if meta_dummy.exists():
        meta_target = (out / "src/main/resources/META-INF/native-image"
                       / args.group_id / args.artifact_id)
        move_tree(meta_dummy, meta_target)

    # --- Token substitution + conditional blocks -----------------------------
    heap, connections, pool = MEMORY_PROFILES[args.memory_profile]
    tokens = {
        "__MEMORY_PROFILE__": args.memory_profile,
        "__HEAP_MB__": str(heap),
        "__MAX_CONNECTIONS__": str(connections),
        "__POOL_SIZE__": str(pool),
        "__GROUP_ID__": args.group_id,
        "__ARTIFACT_ID__": args.artifact_id,
        "__CLASS_PREFIX__": class_prefix,
        "__PACKAGE__": package,
        "__PORT__": str(args.port),
        "__SPRING_BOOT_VERSION__": args.spring_boot_version,
        "__JAVA_VERSION__": args.java_version,
        "__GRAALVM_TAG__": args.java_version,
        "__GITHUB_OWNER__": owner,
        "__RENDER_REGION__": args.region,
        "__RENDER_SERVICE_NAME__": args.service_name or args.artifact_id,
    }
    # Rename files whose names contain tokens (e.g. __CLASS_PREFIX__Application.java).
    for path in sorted(out.rglob("*"), reverse=True):
        if path.is_file() and TOKEN_RE.search(path.name):
            new_name = path.name
            for token, value in tokens.items():
                new_name = new_name.replace(token, value)
            path.rename(path.with_name(new_name))

    leftovers: list[str] = []
    for path in sorted(out.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new = apply_blocks(text, flags)
        for token, value in tokens.items():
            new = new.replace(token, value)
        if new != text:
            path.write_text(new, encoding="utf-8")
        for match in TOKEN_RE.findall(new):
            leftovers.append(f"{path.relative_to(out)}: {match}")
        for match in re.findall(r"@@[A-Z_]+:(?:START|END)@@", new):
            leftovers.append(f"{path.relative_to(out)}: leftover block marker {match}")

    mvnw = out / "mvnw"
    if mvnw.exists():
        mvnw.chmod(0o755)

    if leftovers:
        print("error: unsubstituted tokens remain:", file=sys.stderr)
        for line in leftovers:
            print(f"  {line}", file=sys.stderr)
        return 2

    print(f"Created {out}")
    print(f"  artifact      : {args.group_id}:{args.artifact_id} (package {package})")
    print(f"  port          : {args.port}   database: {'postgresql+liquibase' if args.with_db else 'none'}")
    print(f"  native CI     : {args.native_ci}   Render blueprint: {args.render}")
    print("Next steps:")
    print(f"  cd {out}")
    print("  ./mvnw -B test")
    print("  ./mvnw -B -Pnative native:compile   # requires GraalVM JDK on JAVA_HOME/PATH")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
